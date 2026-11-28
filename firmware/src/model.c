/*
 * Athena — the model from the microSD: the dense part into PSRAM, a
 * mixture of experts' experts into PSRAM as far as they fit and the rest
 * into the flash (installed once).
 *
 * Copyright (c) 2026 Mikhail Matveev <xtreme@rh1.tech>
 * https://github.com/rh1tech/athena
 * SPDX-License-Identifier: GPL-3.0-or-later
 *
 * Memory: the dense file is copied whole to the start of PSRAM (the weights
 * are read in place: ath_load points into it). The engine's small buffers
 * read every token come from an SRAM pool; the big or cold ones (KV cache,
 * RoPE tables, tokenizer, routers) follow in PSRAM. Then, for a mixture of
 * experts, as many whole experts as fit (256 KB of PSRAM left free), in
 * EXPERTS.BIN's order; the others are read from the flash at 1 MB, where
 * they are installed from the card once: a marker in the sector below says
 * which part of which EXPERTS.BIN is there, with its CRC, checked at every
 * boot (13 MB at 53 MB/s: a quarter of a second).
 *
 * The microSD's DMA writes to an SRAM bounce buffer, never PSRAM: a DMA on
 * PSRAM stalls the bus the HDMI scan-out's DMA needs.
 */
#include "model.h"
#include "matvec.h"

#include <stdio.h>
#include <string.h>

#include "ff.h"
#include "frank/platform.h"
#include "frank/storage.h"
#include "hardware/flash.h"
#include "hardware/structs/qmi.h"
#include "hardware/sync.h"
#include "hardware/xip_cache.h"
#include "pico/stdlib.h"

#define PSRAM_KEEP (256u << 10)  /* left free after the experts */
#define SRAM_POOL (48u << 10)
#define MARKER_OFFSET (EXPERTS_FLASH_OFFSET - FLASH_SECTOR_SIZE)
#define MARKER_MAGIC 0x31505841u /* "AXP1" */

athena_t athena;
int model_psram_experts_max = -1;

static uint8_t sram_pool[SRAM_POOL] __attribute__((aligned(8)));
static uint32_t sram_top, psram_top;
/* the PSRAM: one block from frank-sdk's heap, as large as it gives */
static uint8_t *psram_base;
static uint32_t psram_size;

static bool psram_grab(void) {
    for (uint32_t n = 8u << 20; !psram_base && n >= (4u << 20); n -= 64u << 10)
        if ((psram_base = frank_psram_malloc(n))) psram_size = n;
    return psram_base != NULL;
}
static uint8_t bounce[16 << 10] __attribute__((aligned(4)));

static void *alloc(size_t n, int hot, void *ctx) {
    (void)ctx;
    n = (n + 7) & ~(size_t)7;
    if (hot && sram_top + n <= SRAM_POOL) {
        void *p = sram_pool + sram_top;
        sram_top += n;
        memset(p, 0, n);
        return p;
    }
    if (psram_top + n > psram_size) return NULL;
    void *p = psram_base + psram_top;
    psram_top += n;
    memset(p, 0, n);
    return p;
}

bool model_sd_mount(void) { return frank_sd_mount() == FR_OK; }

static uint32_t crc32_update(uint32_t crc, const uint8_t *p, size_t n) {
    static uint32_t table[256];
    if (!table[1])
        for (uint32_t i = 0; i < 256; i++) {
            uint32_t c = i;
            for (int k = 0; k < 8; k++) c = (c >> 1) ^ (0xEDB88320u & -(c & 1u));
            table[i] = c;
        }
    crc = ~crc;
    while (n--) crc = table[(crc ^ *p++) & 0xff] ^ (crc >> 8);
    return ~crc;
}

/* The flash's real size: a smaller chip ignores the high address bits, so
 * past its end the XIP window shows its start again (frank-quake2). Read
 * only. 16 MB when no mirror is found. */
uint32_t model_flash_size(void) {
    const uint8_t *start = (const uint8_t *)XIP_NOCACHE_NOALLOC_BASE;
    for (uint32_t size = 2u << 20; size < 16u << 20; size <<= 1)
        if (!memcmp(start, start + size, 4096)) return size;
    return 16u << 20;
}

/* ---- flash writes (frank-quake2's q2_assets_flash.c) ----------------------
 * Core 1 keeps scanning out meanwhile: everything it runs is in RAM (the
 * HDMI interrupts, the matvec loop). Before each operation the XIP cache is
 * cleaned (the ROM's flush would drop dirty PSRAM lines); the operation and
 * the restore of our flash timing (the SDK puts back the boot clock's, far
 * too short a read delay at 504 MHz) run from RAM with interrupts off. */
static void __no_inline_not_in_flash_func(flash_op)(uint32_t offs, const uint8_t *data, uint32_t size) {
    uint32_t timing = qmi_hw->m[0].timing, rcmd = qmi_hw->m[0].rcmd, rfmt = qmi_hw->m[0].rfmt;
    uint32_t s = save_and_disable_interrupts();
    if (data)
        flash_range_program(offs, data, size);
    else
        flash_range_erase(offs, size);
    qmi_hw->m[0].timing = timing;
    qmi_hw->m[0].rcmd = rcmd;
    qmi_hw->m[0].rfmt = rfmt;
    __dsb();
    __isb();
    restore_interrupts(s);
}

static void flash_erase(uint32_t offs, uint32_t size) { xip_cache_clean_all(); flash_op(offs, NULL, size); }
static void flash_program(uint32_t offs, const uint8_t *d, uint32_t n) { xip_cache_clean_all(); flash_op(offs, d, n); }

typedef struct {
    uint32_t magic, file_crc, file_size, offset, length, region_crc;
} marker_t;

/* ---- loading ------------------------------------------------------------------ */

static const char *read_into(FIL *f, uint8_t *dst, uint32_t n, int stage, uint32_t total,
                             void (*progress)(int, int), uint32_t *crc) {
    UINT got;
    for (uint32_t done = 0; done < n;) {
        uint32_t k = n - done > sizeof bounce ? sizeof bounce : n - done;
        if (f_read(f, bounce, k, &got) != FR_OK || got != k) return "READ ERROR ON THE MICROSD";
        if (crc) *crc = crc32_update(*crc, bounce, k);
        memcpy(dst + done, bounce, k);
        done += k;
        if (progress) progress(stage, (int)((uint64_t)done * 100 / total));
    }
    return NULL;
}

static uint32_t region_crc(const uint8_t *region, uint32_t length, int stage, void (*progress)(int, int)) {
    uint32_t crc = 0;
    for (uint32_t i = 0; i < length; i += 65536) {
        crc = crc32_update(crc, region + i, length - i < 65536 ? length - i : 65536);
        if (progress) progress(stage, (int)((uint64_t)i * 100 / length));
    }
    return crc;
}

/* the experts that do not fit in PSRAM: checked in the flash, installed from the card if not there.
 * crc: the file's CRC so far (its first offset bytes, read into PSRAM) */
static const char *experts_to_flash(FIL *f, uint32_t offset, uint32_t length, uint32_t crc_so_far,
                                    void (*progress)(int, int)) {
    const AthModel *m = &athena.m;
    uint32_t flen = (length + FLASH_SECTOR_SIZE - 1) & ~(FLASH_SECTOR_SIZE - 1);
    if (EXPERTS_FLASH_OFFSET + flen > model_flash_size()) return "THE EXPERTS DO NOT FIT IN THE FLASH";
    const uint8_t *region = (const uint8_t *)(XIP_NOCACHE_NOALLOC_BASE + EXPERTS_FLASH_OFFSET);
    const marker_t *mk = (const marker_t *)(XIP_NOCACHE_NOALLOC_BASE + MARKER_OFFSET);
    athena.flash_bytes = length;
    if (mk->magic == MARKER_MAGIC && mk->file_crc == m->experts_crc && mk->file_size == m->experts_bytes &&
        mk->offset == offset && mk->length == length &&
        region_crc(region, length, LOAD_CHECK, progress) == mk->region_crc) {
        athena.flash_region_crc = mk->region_crc;
        return NULL;
    }
    /* before the flash is touched: the card's EXPERTS.BIN must be the one ATHENA2.BIN was
     * exported with. A file of the right size from another export used to be written to the
     * flash (98 s, a full erase) and then rejected, on every boot retry */
    UINT got;
    if (f_lseek(f, offset) != FR_OK) return "READ ERROR ON THE MICROSD";
    for (uint32_t done = 0; done < length; done += sizeof bounce) {
        uint32_t want = length - done < sizeof bounce ? length - done : sizeof bounce;
        if (f_read(f, bounce, want, &got) != FR_OK || got != want) return "READ ERROR ON THE MICROSD";
        crc_so_far = crc32_update(crc_so_far, bounce, want);
        if (progress) progress(LOAD_CHECK, (int)((uint64_t)(done + want) * 100 / length));
    }
    if (crc_so_far != m->experts_crc) return "EXPERTS.BIN DOES NOT MATCH ATHENA2.BIN";
    /* install: the old marker away first, so a half-written region is never trusted */
    uint64_t t0 = time_us_64();
    flash_erase(MARKER_OFFSET, FLASH_SECTOR_SIZE);
    if (f_lseek(f, offset) != FR_OK) return "READ ERROR ON THE MICROSD";
    uint32_t crc = 0;
    for (uint32_t done = 0; done < flen; done += sizeof bounce) {
        uint32_t n = flen - done < sizeof bounce ? flen - done : sizeof bounce;
        uint32_t want = done >= length ? 0 : length - done < n ? length - done : n;
        memset(bounce, 0xff, sizeof bounce);
        if (want && (f_read(f, bounce, want, &got) != FR_OK || got != want)) return "READ ERROR ON THE MICROSD";
        crc = crc32_update(crc, bounce, want);
        flash_erase(EXPERTS_FLASH_OFFSET + done, n);
        flash_program(EXPERTS_FLASH_OFFSET + done, bounce, n);
        if (progress) progress(LOAD_INSTALL, (int)((uint64_t)(done + n) * 100 / flen));
    }
    if (region_crc(region, length, LOAD_VERIFY, progress) != crc) return "THE FLASH DID NOT TAKE THE EXPERTS";
    static uint8_t page[FLASH_PAGE_SIZE] __attribute__((aligned(4)));
    marker_t nm = {MARKER_MAGIC, m->experts_crc, m->experts_bytes, offset, length, crc};
    memset(page, 0xff, sizeof page);
    memcpy(page, &nm, sizeof nm);
    flash_program(MARKER_OFFSET, page, sizeof page);
    athena.flash_region_crc = crc;
    athena.installed_now = true;
    athena.install_ms = (uint32_t)((time_us_64() - t0) / 1000);
    return NULL;
}

static const char *load_experts(void (*progress)(int, int)) {
    AthModel *m = &athena.m;
    const int total = m->c.n_layers * m->c.n_experts;
    const uint32_t stride = m->expert_stride, all = (uint32_t)total * stride;
    FIL f;
    if (f_open(&f, EXPERTS_PATH, FA_READ) != FR_OK) return "EXPERTS.BIN NOT FOUND";
    if ((uint32_t)f_size(&f) < all || (uint32_t)f_size(&f) != m->experts_bytes) {
        f_close(&f);
        return "EXPERTS.BIN DOES NOT MATCH ATHENA2.BIN";
    }
    psram_top = (psram_top + 15) & ~15u;
    uint32_t room = psram_size - PSRAM_KEEP > psram_top ? psram_size - PSRAM_KEEP - psram_top : 0;
    int n_ps = (int)(room / stride);
    if (n_ps > total) n_ps = total;
    if (model_psram_experts_max >= 0 && n_ps > model_psram_experts_max) n_ps = model_psram_experts_max;
    uint8_t *ps = psram_base + psram_top;
    uint32_t crc = 0;
    const char *err = n_ps ? read_into(&f, ps, (uint32_t)n_ps * stride, LOAD_EXPERTS, (uint32_t)n_ps * stride, progress,
                                       &crc) : NULL;
    if (!err && n_ps < total)
        err = experts_to_flash(&f, (uint32_t)n_ps * stride, all - (uint32_t)n_ps * stride, crc, progress);
    else if (!err && all == m->experts_bytes && crc != m->experts_crc)
        err = "EXPERTS.BIN DOES NOT MATCH ATHENA2.BIN";       /* all in PSRAM: the whole file was read */
    f_close(&f);
    if (err) return err;
    psram_top += (uint32_t)n_ps * stride;
    xip_cache_clean_all();
    for (int i = 0; i < total; i++) {
        const uint8_t *p = i < n_ps ? ps + (size_t)i * stride
                                    : (const uint8_t *)(XIP_BASE + EXPERTS_FLASH_OFFSET) + (size_t)(i - n_ps) * stride;
        m->layers[i / m->c.n_experts].experts[i % m->c.n_experts] = p;
    }
    athena.experts_total = total;
    athena.experts_in_psram = n_ps;
    return NULL;
}

static const char *load_file(const char *path, void (*progress)(int stage, int pct));

/* v2 if it is on the card and loads, else v1: a bad or half-copied v2 never
 * leaves the board at an error screen while ATHENA.BIN would work */
const char *model_load(void (*progress)(int stage, int pct)) {
    FIL f;
    if (f_open(&f, MODEL2_PATH, FA_READ) == FR_OK) {
        f_close(&f);
        const char *err = load_file(MODEL2_PATH, progress);
        if (!err) return NULL;
        printf("model: ATHENA2.BIN: %s; trying ATHENA.BIN\n", err);
        if (f_open(&f, MODEL_PATH, FA_READ) != FR_OK) return err;
        f_close(&f);
    }
    return load_file(MODEL_PATH, progress);
}

static const char *load_file(const char *path, void (*progress)(int stage, int pct)) {
    FIL f;
    memset(&athena, 0, sizeof athena);
    if (!psram_base && !psram_grab()) return "NO PSRAM";
    if (f_open(&f, path, FA_READ) != FR_OK) return "ATHENA.BIN NOT FOUND";
    uint32_t size = (uint32_t)f_size(&f);
    if (size < 64 || size > psram_size - (2u << 20)) {
        f_close(&f);
        return "ATHENA.BIN HAS A WRONG SIZE";
    }
    uint8_t *dst = psram_base;
    const char *err = read_into(&f, dst, size, LOAD_DENSE, size, progress, NULL);
    f_close(&f);
    if (err) return err;
    xip_cache_clean_all();      /* the file reaches PSRAM, for uncached reads too */

    sram_top = 0;
    psram_top = (size + 15) & ~15u;
    err = ath_load(&athena.m, &athena.t, dst, size, alloc, NULL);
    if (!err) err = ath_chat_init(&athena.chat, &athena.m, &athena.t, alloc, NULL);
    athena.version = athena.m.c.n_experts ? 2 : 1;
    if (!err && athena.version == 2) err = load_experts(progress);
    athena.m.matvec = matvec_dual;    /* both cores, the M33's SMLAD (matvec.c) */
    athena.file_bytes = size;
    athena.psram_used = psram_top;
    athena.sram_used = sram_top;
    return err;
}

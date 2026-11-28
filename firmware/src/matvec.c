/*
 * Athena — the int4 x int8 matrix-vector product on two Cortex-M33s.
 *
 * Copyright (c) 2026 Mikhail Matveev <xtreme@rh1.tech>
 * https://github.com/rh1tech/athena
 * SPDX-License-Identifier: GPL-3.0-or-later
 *
 * Same result, bit for bit, as ath_matvec_rows (ref/athena_core.c): only
 * the integer dot product of each 32-column group is computed differently.
 *
 *  - Each nibble of a weight word goes to the top of its byte, w << 4 and w
 *    each masked with 0xF0F0F0F0: every byte is then 16 x the signed weight,
 *    with no sign-extension step. The group's sum is shifted back by 4
 *    (exact: every term is a multiple of 16).
 *  - SXTB16 takes bytes 0 and 2 (or, rotated, 1 and 3) as two int16s, so a
 *    word of 8 columns c0..c7 gives the pairs (c0,c4) (c2,c6) from the low
 *    nibbles and (c1,c5) (c3,c7) from the high ones. The int8 input is laid
 *    out once per matvec in that same pair order (qx16), and SMLAD does two
 *    multiply-adds at a time: 8 columns in 4.
 *  - The float part (scale per group, accumulation order) is the
 *    reference's, unchanged.
 *
 * The rows are split between the cores: core 1 also runs the HDMI line
 * interrupt (about a fifth of its time), so it takes a little less.
 */
#include "matvec.h"

#include <string.h>

#include "hardware/dma.h"
#include "hardware/irq.h"
#include "hardware/structs/xip_ctrl.h"
#include "hardware/structs/xip_aux.h"
#include "hardware/structs/sio.h"
#include "hardware/structs/timer.h"
#include "hardware/sync.h"
#include "hardware/xip_cache.h"
#include "pico/multicore.h"
#include "pico/stdlib.h"

#define MAX_COLS 1024

/* The inter-core FIFO by its registers: the SDK's multicore_fifo_*_blocking
 * live in flash, and core 1 waits in them while core 0 erases and programs
 * the flash (the expert install): a fetch from flash then faults core 1 and
 * the HDMI with it. */
static inline uint32_t fifo_pop(void) {
    while (!(sio_hw->fifo_st & SIO_FIFO_ST_VLD_BITS)) __wfe();
    return sio_hw->fifo_rd;
}

static inline void fifo_push(uint32_t v) {
    while (!(sio_hw->fifo_st & SIO_FIFO_ST_RDY_BITS)) tight_loop_contents();
    sio_hw->fifo_wr = v;
    __sev();
}

static uint32_t qx16[MAX_COLS / 2];        /* the input as int16 pairs, SMLAD order */

/* f16 -> f32, as the reference's half_to_float (normal numbers: every scale) */
static inline float __attribute__((always_inline)) h2f(uint16_t h, float (*slow)(uint16_t)) {
    uint32_t e = (h >> 10) & 0x1F;
    if (e == 0 || e == 31) return slow(h);
    union { uint32_t u; float f; } v;
    v.u = (uint32_t)(h & 0x8000) << 16 | (e + 112) << 23 | (uint32_t)(h & 0x3FF) << 13;
    return v.f;
}

static float slow_h2f(uint16_t h);

static inline uint32_t sxtb16(uint32_t x) {
    uint32_t r;
    __asm__("sxtb16 %0, %1" : "=r"(r) : "r"(x));
    return r;
}
static inline uint32_t sxtb16_ror8(uint32_t x) {
    uint32_t r;
    __asm__("sxtb16 %0, %1, ror #8" : "=r"(r) : "r"(x));
    return r;
}
static inline int32_t smlad(uint32_t a, uint32_t b, int32_t acc) {
    int32_t r;
    __asm__("smlad %0, %1, %2, %3" : "=r"(r) : "r"(a), "r"(b), "r"(acc));
    return r;
}
static inline uint32_t pack16(int a, int b) { return (uint16_t)(int16_t)a | (uint32_t)(uint16_t)(int16_t)b << 16; }

/* qx (int8, column order) -> qx16: per 8 columns (q0,q4) (q2,q6) (q1,q5) (q3,q7) */
static void __not_in_flash_func(prepare_input)(const int8_t *qx, int cols) {
    for (int c = 0; c < cols; c += 8) {
        const int8_t *q = qx + c;
        uint32_t *o = qx16 + c / 2;
        o[0] = pack16(q[0], q[4]);
        o[1] = pack16(q[2], q[6]);
        o[2] = pack16(q[1], q[5]);
        o[3] = pack16(q[3], q[7]);
    }
}

/* rows r0..r1 whose bytes start at `first` (in PSRAM, or a streamed SRAM slot) */
static void __not_in_flash_func(rows_at)(const AthModel *m, float *y, const AthQ4 *w, int r0, int r1,
                                         const uint8_t *first) {
    const int gs = m->c.group, ng = w->cols / gs, wpg = gs / 8;   /* weight words per group */
    const float *sx = m->sx;
    for (int r = r0; r < r1; r++) {
        const uint8_t *row = first + (size_t)(r - r0) * w->rowbytes;
        const uint32_t *pk = (const uint32_t *)(row + 2 * ng);       /* 4-aligned: ng is even */
        const uint32_t *q = qx16;
        float acc = 0.0f;
        for (int g = 0; g < ng; g++) {
            int32_t isum = 0;
            for (int k = 0; k < wpg; k++) {
                uint32_t wd = pk[k];
                uint32_t lo = (wd << 4) & 0xF0F0F0F0u, hi = wd & 0xF0F0F0F0u;
                isum = smlad(sxtb16(lo), q[0], isum);
                isum = smlad(sxtb16_ror8(lo), q[1], isum);
                isum = smlad(sxtb16(hi), q[2], isum);
                isum = smlad(sxtb16_ror8(hi), q[3], isum);
                q += 4;
            }
            isum >>= 4;
            uint16_t hs = (uint16_t)(row[2 * g] | row[2 * g + 1] << 8);
            acc += (float)isum * (sx[g] * h2f(hs, slow_h2f));
            pk += wpg;
        }
        y[r] = acc;
    }
}

static inline void rows(const AthModel *m, float *y, const AthQ4 *w, int r0, int r1) {
    rows_at(m, y, w, r0, r1, w->p + (size_t)r0 * w->rowbytes);
}

/* the reference's conversion, for zero, subnormal, inf and NaN scales */
static float __not_in_flash_func(slow_h2f)(uint16_t h) {
    uint32_t s = (uint32_t)(h & 0x8000) << 16, e = (h >> 10) & 0x1F, mm = h & 0x3FF;
    union { uint32_t u; float f; } v;
    if (e == 0) {
        float f = (float)mm * (1.0f / 16777216.0f);   /* m * 2^-24, exact */
        return s ? -f : f;
    }
    v.u = s | 0x7F800000 | mm << 13;
    return v.f;
}

/* ---- streaming the weights ---------------------------------------------------
 * Through the cache every 8-byte line is one QSPI transaction the core waits
 * for: ~28 MB/s while computing, of the 66 the PSRAM gives. The XIP stream
 * engine reads the matrix in long bursts into its FIFO instead, a DMA channel
 * paced by DREQ_XIP_STREAM drains it into SRAM slots of whole rows (frank-war2's
 * scan-out does the same), and both cores multiply the slots as they land. The
 * DMA's end-of-chunk interrupt (core 0) starts the next chunk into a free slot;
 * when the cores fall behind, the stream waits with its FIFO full: nothing is
 * lost. A plain DMA from PSRAM would stall the HSTX DMA; the FIFO never does. */

#define NSLOT 4
#define SLOT_BYTES 4096
static uint8_t slots[NSLOT][SLOT_BYTES] __attribute__((aligned(4)));
enum { S_FREE, S_FILLING, S_FULL, S_TAKEN };
static volatile uint8_t slot_state[NSLOT];
static volatile int s_issued, s_take, s_nchunks, s_rpc;
static const AthModel *volatile s_m;
static float *volatile s_y;
static const AthQ4 *volatile s_w;
static int dma_ch = -1;
static spin_lock_t *lock;
/* off by default: under frank-sdk the stream aborts often (its clocks and the
 * HDMI's DMA), and the logits drift from the Mac's; the cached two-core path
 * is exact and as fast. `mv 3` turns it on for testing. */
static bool streaming = false;
static bool stream_solo;            /* test: core 0 consumes the stream alone */
volatile uint32_t matvec_streamed, matvec_stalls, matvec_aborts;
/* the state when a stream last timed out: take, issued, chunks, slot states,
 * DMA count left, DMA busy, XIP status, stream counter left, source address */
volatile uint32_t matvec_diag[11];
static volatile int s_abort;

/* the next chunk into its slot, if the DMA is idle and the slot free; lock held */
static void __not_in_flash_func(kick_locked)(void) {
    int c = s_issued;
    if (c >= s_nchunks || dma_channel_is_busy(dma_ch)) return;
    int s = c % NSLOT;
    if (slot_state[s] != S_FREE) return;
    int r0 = c * s_rpc, n = s_w->rows - r0 < s_rpc ? s_w->rows - r0 : s_rpc;
    slot_state[s] = S_FILLING;
    s_issued = c + 1;
    dma_channel_set_write_addr(dma_ch, slots[s], false);
    dma_channel_set_trans_count(dma_ch, (uint32_t)(n * s_w->rowbytes) / 4, true);
}

static void __not_in_flash_func(dma_done_irq)(void) {
    dma_channel_acknowledge_irq1(dma_ch);
    uint32_t save = spin_lock_blocking(lock);
    slot_state[(s_issued - 1) % NSLOT] = S_FULL;
    kick_locked();
    spin_unlock(lock, save);
}

/* take chunks in order and multiply them, until none is left (both cores) */
static void __not_in_flash_func(consume)(void) {
    uint32_t waited = 0;
    for (;;) {
        uint32_t save = spin_lock_blocking(lock);
        int c = s_take;
        if (c >= s_nchunks || s_abort) {
            spin_unlock(lock, save);
            return;
        }
        int s = c % NSLOT;
        if (slot_state[s] != S_FULL) {
            spin_unlock(lock, save);
            matvec_stalls++;
            /* a chunk 100 ms late: the stream has stopped. Record why, and let the
             * caller finish the rest from memory directly, rather than hang. */
            uint32_t now = timer_hw->timerawl;
            if (!waited) waited = now | 1;
            else if (now - waited > 100000 && !s_abort && matvec_aborts) {
                s_abort = 1;                    /* not the first: diag kept from the first */
            } else if (now - waited > 100000 && !s_abort) {
                matvec_diag[0] = (uint32_t)s_take, matvec_diag[1] = (uint32_t)s_issued;
                matvec_diag[2] = (uint32_t)s_nchunks;
                matvec_diag[3] = slot_state[0] | slot_state[1] << 8 | slot_state[2] << 16 | (uint32_t)slot_state[3] << 24;
                matvec_diag[4] = dma_hw->ch[dma_ch].transfer_count;
                matvec_diag[5] = dma_channel_is_busy(dma_ch);
                matvec_diag[6] = xip_ctrl_hw->stat, matvec_diag[7] = xip_ctrl_hw->stream_ctr;
                matvec_diag[8] = (uint32_t)(uintptr_t)s_w->p;
                matvec_diag[9] = (uint32_t)s_w->rows << 16 | (uint32_t)s_w->rowbytes;
                matvec_diag[10] = matvec_streamed;
                s_abort = 1;
            }
            continue;
        }
        waited = 0;
        slot_state[s] = S_TAKEN;
        s_take = c + 1;
        spin_unlock(lock, save);
        int r0 = c * s_rpc, r1 = r0 + s_rpc < s_w->rows ? r0 + s_rpc : s_w->rows;
        rows_at(s_m, s_y, s_w, r0, r1, slots[s]);
        save = spin_lock_blocking(lock);
        slot_state[s] = S_FREE;
        kick_locked();
        spin_unlock(lock, save);
    }
}

static void __not_in_flash_func(stream_matvec)(const AthModel *m, float *y, const AthQ4 *w) {
    uint32_t bytes = (uint32_t)w->rows * (uint32_t)w->rowbytes;
    s_m = m, s_y = y, s_w = w;
    s_rpc = SLOT_BYTES / w->rowbytes;
    s_nchunks = (w->rows + s_rpc - 1) / s_rpc;
    s_issued = 0, s_take = 0;
    for (int i = 0; i < NSLOT; i++) slot_state[i] = S_FREE;
    /* No dirty lines left to be written back mid-stream (test: a write-back of
     * the KV cache to PSRAM while the stream reads the flash stops it). */
    xip_cache_clean_all();
    /* a clean start, as matvec_stream_test does: no count left, the FIFO empty */
    xip_ctrl_hw->stream_ctr = 0;
    while (!(xip_ctrl_hw->stat & XIP_STAT_FIFO_EMPTY_BITS)) (void)xip_aux_hw->stream;
    xip_ctrl_hw->stream_addr = (uint32_t)(uintptr_t)w->p;
    xip_ctrl_hw->stream_ctr = bytes / 4;
    uint32_t save = spin_lock_blocking(lock);
    kick_locked();
    spin_unlock(lock, save);
    __dmb();
    if (!stream_solo) fifo_push(1);   /* core 1: consume too */
    consume();
    if (!stream_solo) (void)fifo_pop();
    __dmb();
    if (s_abort) {                      /* stopped: drop it, read the rest directly */
        dma_channel_abort(dma_ch);
        xip_ctrl_hw->stream_ctr = 0;
        while (!(xip_ctrl_hw->stat & XIP_STAT_FIFO_EMPTY_BITS)) (void)xip_aux_hw->stream;
        rows(m, y, w, s_take * s_rpc, w->rows);
        s_abort = 0;
        matvec_aborts++;
        return;
    }
    matvec_streamed++;
}

/* ---- core 1 ------------------------------------------------------------------- */



static struct {
    const AthModel *m;
    float *y;
    const AthQ4 *w;
    int r0, r1;
} job;
static volatile int core1_split = 45;      /* % of the rows core 1 takes (no streaming) */

void __not_in_flash_func(matvec_core1_loop)(void) {
    for (;;) {
        uint32_t cmd = fifo_pop();
        __dmb();
        if (cmd == 1) consume();
        else rows(job.m, job.y, job.w, job.r0, job.r1);
        __dmb();
        fifo_push(1);
    }
}

static bool dual = true;

void matvec_init(void) {
    dma_ch = dma_claim_unused_channel(true);
    dma_channel_config c = dma_channel_get_default_config(dma_ch);
    channel_config_set_transfer_data_size(&c, DMA_SIZE_32);
    channel_config_set_read_increment(&c, false);
    channel_config_set_write_increment(&c, true);
    channel_config_set_dreq(&c, DREQ_XIP_STREAM);
    dma_channel_configure(dma_ch, &c, slots[0], &xip_aux_hw->stream, 0, false);
    lock = spin_lock_init(spin_lock_claim_unused(true));
    /* DMA_IRQ_1 on this core: 0 is the HDMI scan-out's (core 1, frank-sdk). The
     * DMA's interrupt status is shared by both cores, so each line has one owner. */
    irq_set_exclusive_handler(DMA_IRQ_1, dma_done_irq);
    dma_channel_set_irq1_enabled(dma_ch, true);
    irq_set_enabled(DMA_IRQ_1, true);
}

void __not_in_flash_func(matvec_dual)(const AthModel *m, float *y, const AthQ4 *w, int r0, int r1) {
    if (w->cols > MAX_COLS || (w->cols & 7) || (m->c.group & 7) || w->rowbytes > SLOT_BYTES) {
        ath_matvec_rows(m, y, w, r0, r1);
        return;
    }
    prepare_input(m->qx, w->cols);
    int n = r1 - r0;
    if (streaming && dual && r0 == 0 && r1 == w->rows && dma_ch >= 0) {
        stream_matvec(m, y, w);
        return;
    }
    if (!dual || n < 16) {
        rows(m, y, w, r0, r1);
        return;
    }
    int mid = r1 - n * core1_split / 100;
    job.m = m, job.y = y, job.w = w, job.r0 = mid, job.r1 = r1;
    __dmb();
    fifo_push(0);
    rows(m, y, w, r0, mid);
    (void)fifo_pop();
    __dmb();
}

void matvec_set(bool two_cores, int core1_pct) {
    dual = two_cores;
    if (core1_pct > 0 && core1_pct < 100) core1_split = core1_pct;
}

/* `xs ADDR BYTES` (console): stream a range alone, as stream_matvec does, into
 * slot 0 over and over; returns microseconds, or -1 if it stopped (words left
 * in *left). For telling a flash stream from a PSRAM one. */
long matvec_stream_test(uint32_t addr, uint32_t bytes, uint32_t *left) {
    irq_set_enabled(DMA_IRQ_1, false);
    xip_ctrl_hw->stream_ctr = 0;
    while (!(xip_ctrl_hw->stat & XIP_STAT_FIFO_EMPTY_BITS)) (void)xip_aux_hw->stream;
    xip_ctrl_hw->stream_addr = addr;
    xip_ctrl_hw->stream_ctr = bytes / 4;
    uint64_t t0 = time_us_64();
    long res = 0;
    for (uint32_t done = 0; done < bytes / 4;) {
        uint32_t n = bytes / 4 - done < SLOT_BYTES / 4 ? bytes / 4 - done : SLOT_BYTES / 4;
        dma_channel_set_write_addr(dma_ch, slots[0], false);
        dma_channel_set_trans_count(dma_ch, n, true);
        uint64_t tw = time_us_64();
        while (dma_channel_is_busy(dma_ch))
            if (time_us_64() - tw > 100000) { res = -1; break; }
        if (res) break;
        done += n;
    }
    *left = xip_ctrl_hw->stream_ctr;
    if (res) {
        dma_channel_abort(dma_ch);
        xip_ctrl_hw->stream_ctr = 0;
        while (!(xip_ctrl_hw->stat & XIP_STAT_FIFO_EMPTY_BITS)) (void)xip_aux_hw->stream;
    } else res = (long)(time_us_64() - t0);
    dma_channel_acknowledge_irq1(dma_ch);
    irq_set_enabled(DMA_IRQ_1, true);
    return res;
}

void matvec_set_stream(bool on) { streaming = on; }
void matvec_set_solo(bool on) { stream_solo = on; }
bool matvec_streaming(void) { return streaming; }

int matvec_split(void) { return dual ? core1_split : 0; }

/*
 * Athena — the ATHENA language model on an RP2350, chatting on a
 * green-phosphor terminal (HDMI 640 x 480, 256 colours).
 *
 * Copyright (c) 2026 Mikhail Matveev <xtreme@rh1.tech>
 * https://github.com/rh1tech/athena
 * SPDX-License-Identifier: GPL-3.0-or-later
 *
 * Core 0: the terminal, USB, the microSD, the console, and the engine.
 * Core 1: the HDMI scan-out (its line interrupt expands the 8-bit frame), and
 * half of every matrix-vector product (matvec.c).
 * The board comes from frank-sdk: clocks, PSRAM, the console, the keyboard
 * (USB host or PS/2), the microSD, the video, reboots and the watchdog. Then
 * video, core 1, the keyboard, the microSD, the model.
 *
 * The console (USB CDC in the development build, the UART in the release
 * one) takes "~C name args~" commands (`~C help~` lists them); each answer
 * ends with "OK name", an error line before it starts "ERR". "~BOOT~"
 * anywhere reboots into BOOTSEL, "~RST~" restarts (tools/flash.sh).
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "hardware/clocks.h"
#include "hardware/xip_cache.h"
#include "pico/stdlib.h"
#include "ff.h"

#include "frank/input.h"
#include "frank/platform.h"
#include "frank/video.h"
#include "matvec.h"
#include "model.h"
#include "term.h"
#include "video8.h"

/* the console's bytes (the protocol: "~BOOT~", "~C ...~") and the watchdog,
 * wherever the firmware waits */
static void service(void) {
    frank_watchdog_feed();
    frank_console_poll(NULL, NULL);
}

/* ---- core 1 ---------------------------------------------------------------- */

static void core1_main(void) {
    v8_start();                     /* the scan-out's interrupts, on this core */
    matvec_core1_loop();            /* then its half of every matrix-vector product */
}

/* ---- input: a queue fed by the keyboard and the console's `type` -------- */

enum { K_ENTER = '\r', K_BS = '\b', K_ESC = 0x1b, K_UP = 0x100, K_F1, K_F2, K_F3, K_F4, K_F5 };
/* keys above K_CHAR are Unicode letters (the Russian layout's) */
#define K_CHAR 0x400

/* the interface speaks the model's language: Russian when its tokenizer is (ATHENA-RU) */
#ifndef ATHENA_RU
#define ATHENA_RU 0
#endif
static bool ui_ru = ATHENA_RU, layout_ru = ATHENA_RU;   /* the build's language until a model is loaded */
#define TR(en, ru) (ui_ru ? (ru) : (en))

/* the Russian (ЙЦУКЕН) layout on a US keyboard: the character the US layout gives -> the Russian one */
static const char LAYOUT_US[] = "qwertyuiop[]asdfghjkl;'zxcvbnm,./`QWERTYUIOP{}ASDFGHJKL:\"ZXCVBNM<>?~@$^&";
static const char LAYOUT_RU[] = "йцукенгшщзхъфывапролджэячсмитьбю.ёЙЦУКЕНГШЩЗХЪФЫВАПРОЛДЖЭЯЧСМИТЬБЮ,Ё\";:?";

static unsigned utf8_next(const char **s) {
    const unsigned char *p = (const unsigned char *)*s;
    unsigned cp = p[0];
    int n = cp < 0x80 ? 0 : cp >= 0xE0 ? 2 : 1;
    if (n) cp &= 0x3F >> n;
    for (int i = 1; i <= n; i++) cp = cp << 6 | (p[i] & 0x3F);
    *s += n + 1;
    return cp;
}

static int russian_key(int ch) {
    const char *r = LAYOUT_RU;
    for (const char *u = LAYOUT_US; *u; u++) {
        unsigned cp = utf8_next(&r);
        if (*u == ch) return (int)cp;
    }
    return ch;
}

static int keyq[256];
static volatile unsigned kq_head, kq_tail;

static void key_push(int k) {
    if (kq_head - kq_tail < 256) keyq[kq_head++ % 256] = k;
}

static int key_pop(void) {
    return kq_head == kq_tail ? -1 : keyq[kq_tail++ % 256];
}

/* HID usage codes 0x04..0x38 as US-layout characters, without and with Shift */
static const char HID_PLAIN[] = "abcdefghijklmnopqrstuvwxyz1234567890\r\x1b\b\t -=[]\\#;'`,./";
static const char HID_SHIFT[] = "ABCDEFGHIJKLMNOPQRSTUVWXYZ!@#$%^&*()\r\x1b\b\t _+{}|~:\"~<>?";

static void poll_keyboard(void) {
    frank_input_poll();
    frank_key_t ev;
    while (frank_input_key(&ev)) {
        if (!ev.down) continue;
        uint8_t code = ev.key;
        switch (code) {
        case 0x29: key_push(K_ESC); continue;
        case 0x52: key_push(K_UP); continue;
        case 0x58: key_push(K_ENTER); continue;          /* the keypad's Enter */
        case 0x3A: key_push(K_F1); continue;
        case 0x3B: key_push(K_F2); continue;
        case 0x3C: key_push(K_F3); continue;
        case 0x3D: key_push(K_F4); continue;
        case 0x3E: key_push(K_F5); continue;
        }
        if (code < 0x04 || code > 0x38 || (ev.modifiers & 0x11)) continue;   /* Ctrl held: no text */
        int ch = (unsigned char)((ev.modifiers & 0x22) ? HID_SHIFT : HID_PLAIN)[code - 0x04];
        if (ch == '\r' || ch == '\b' || (ch >= 32 && ch < 127)) key_push(layout_ru ? russian_key(ch) : ch);
    }
}

/* ---- the chat ---------------------------------------------------------------- */

static char input[200], last_question[200];
static int input_n, creativity = 4;   /* 87% right on the eval, the best of 0-5 (temperature 0.68) */
static bool generating, model_ready;
static int gen_prev;
static uint64_t gen_t0, gen_t1;
static int gen_tokens;
static float last_tps;
static char board_name[24] = ATHENA_BOARD_NAME;

static float temp_of(int c) { return c <= 0 ? 0.0f : 0.2f + 0.12f * c; }

static void draw_status(void) {
    char left[96], right[64];   /* UTF-8: a Russian letter is two bytes */
    const AthChat *ch = &athena.chat;
    int mem = model_ready ? ch->n_hist * 100 / athena.m.c.ctx : 0;
    char tps[16] = "--";
    if (last_tps > 0) snprintf(tps, sizeof tps, "%.1f", (double)last_tps);
    snprintf(left, sizeof left, TR("TOK/S %s   MEM %d%%   CREATIVITY %d", "ТОК/С %s   ПАМЯТЬ %d%%   ФАНТАЗИЯ %d"),
             tps, mem, creativity);
    if (ui_ru)
        snprintf(right, sizeof right, "F5 %s   F1 СПРАВКА   %s", layout_ru ? "РУС" : "LAT", board_name);
    else
        snprintf(right, sizeof right, "F1 HELP   %s", board_name);
    term_status(left, right);
}

static void show_help(void) {
    static const char *en[] = {
        "ATHENA HELP",
        "  ENTER  ask           UP   repeat the last question",
        "  ESC    stop answer   F2   clear the screen",
        "  F3     creativity 0-9 (0: always the surest answer)",
        "  F4     phosphor: green, amber, white",
        "Ask about countries, elements, animals, words, sums or ask for a story.",
    };
    static const char *ru[] = {
        "СПРАВКА",
        "  ENTER  задать вопрос   ВВЕРХ  повторить последний вопрос",
        "  ESC    остановить      F2     очистить экран",
        "  F3     фантазия 0-9 (0: всегда самый уверенный ответ)",
        "  F4     цвет люминофора: зелёный, янтарный, белый",
        "  F5     раскладка: русская или латинская",
        "Спросите о странах, животных, словах, примерах или попросите сказку.",
    };
    const char **lines = ui_ru ? ru : en;
    unsigned n = ui_ru ? sizeof ru / sizeof *ru : sizeof en / sizeof *en;
    term_chat_newline();
    for (unsigned i = 0; i < n; i++) {
        term_chat_write(lines[i], i ? L_DIM : L_BRIGHT);
        term_chat_newline();
    }
}

static void ask(const char *q) {
    if (!model_ready || generating || !*q) return;
    AthChat *ch = &athena.chat;
    ch->temp = temp_of(creativity);
    term_chat_write("> ", L_BRIGHT);
    term_chat_write(q, L_BRIGHT);
    term_chat_newline();
    if (ath_chat_begin(ch, q) < 0) {
        term_chat_write(TR("TOO LONG. PLEASE ASK IN FEWER WORDS.", "СЛИШКОМ ДЛИННО. СПРОСИТЕ КОРОЧЕ."), L_RED);
        term_chat_newline();
        return;
    }
    printf("> %s\n", q);
    snprintf(last_question, sizeof last_question, "%s", q);
    generating = true;
    gen_tokens = 0;
    gen_t0 = time_us_64();
    gen_t1 = 0;
}

static void finish_answer(void) {
    generating = false;
    term_chat_cursor(false);
    term_chat_newline();
    term_chat_newline();
    uint64_t t = time_us_64();
    if (gen_tokens > 1 && gen_t1)
        last_tps = (float)(gen_tokens - 1) * 1e6f / (float)(t - gen_t1);
    printf("\n[%d tok, %.2f tok/s, first token after %llu ms]\n", gen_tokens, (double)last_tps,
           (unsigned long long)((gen_t1 ? gen_t1 : t) - gen_t0) / 1000);
    draw_status();
}

/* Russian when most of the model's word pieces are Cyrillic (UTF-8 lead bytes D0, D1) */
static void set_language(void) {
    int cyr = 0;
    if (model_ready)
        for (int i = 0; i < athena.t.n; i++) {
            const char *v = athena.t.vocab[i];
            char c = v[0] == ' ' ? v[1] : v[0];               /* past the word-start space */
            cyr += c == (char)0xD0 || c == (char)0xD1;
        }
    ui_ru = layout_ru = cyr > athena.t.n / 4;
}

/* one forward pass of the answer being written, if any */
static void chat_service(void) {
    if (!generating) return;
    AthChat *ch = &athena.chat;
    int tok = ath_chat_step(ch);
    if (tok == -1) return;          /* still reading the question */
    if (tok == -2) {
        finish_answer();
        return;
    }
    char s[64];
    if (!gen_tokens) gen_prev = ch->prev, gen_t1 = time_us_64();
    if (ath_decode(&athena.t, gen_prev, tok, s)) {
        term_chat_write(s, L_TEXT);
        fputs(s, stdout);
    }
    gen_prev = tok;
    gen_tokens++;
    term_chat_cursor(true);
}

static void handle_key(int k) {
    if (k == K_ESC) {
        if (generating) {
            ath_chat_stop(&athena.chat);
            term_chat_write(TR(" [STOPPED]", " [ОСТАНОВЛЕНО]"), L_DIM);
            finish_answer();
        }
        return;
    }
    if (k == K_F1) { show_help(); return; }
    if (k == K_F2) { term_chat_clear(); return; }
    if (k == K_F3) { creativity = (creativity + 1) % 10; draw_status(); return; }
    if (k == K_F4) { term_set_scheme(term_scheme() + 1); return; }
    if (k == K_F5) { layout_ru = !layout_ru; draw_status(); return; }
    if (generating) return;         /* typing waits for the answer */
    if (k == K_UP) {
        snprintf(input, sizeof input, "%s", last_question);
        input_n = (int)strlen(input);
    } else if (k == K_ENTER) {
        input[input_n] = 0;
        ask(input);
        input_n = 0;
    } else if (k == K_BS) {
        while (input_n && ((unsigned char)input[input_n - 1] & 0xC0) == 0x80) input_n--;   /* a whole character */
        if (input_n) input_n--;
    } else if (k >= K_CHAR && k < 0x800 && input_n < (int)sizeof input - 2) {
        input[input_n++] = (char)(0xC0 | k >> 6);           /* a Russian letter, as UTF-8 */
        input[input_n++] = (char)(0x80 | (k & 0x3F));
    } else if (((k >= 32 && k < 127) || (k >= 0x80 && k < 0x100)) && input_n < (int)sizeof input - 1) {
        input[input_n++] = (char)k;                         /* ASCII; or UTF-8 bytes from the console's `type` */
    }
    input[input_n] = 0;
}

/* ---- console commands ------------------------------------------------------ */



static void cmd_stat(int argc, char **argv) {
    printf("Athena " ATHENA_VERSION " on %s, clk_sys %lu MHz, frames %lu\n", board_name,
           (unsigned long)(clock_get_hz(clk_sys) / 1000000), (unsigned long)v8_vsyncs);
    if (model_ready)
        printf("model v%d, %lu bytes dense, PSRAM used %lu KB, SRAM pool %lu KB, context %d/%d, last %.2f tok/s\n",
               athena.version, (unsigned long)athena.file_bytes, (unsigned long)(athena.psram_used >> 10),
               (unsigned long)(athena.sram_used >> 10), athena.chat.n_hist, athena.m.c.ctx, (double)last_tps);
    else
        printf("model not loaded\n");
}

/* `type TEXT`: the words as if typed, then Enter (the development build's keyboard) */
static void cmd_type(int argc, char **argv) {
    for (int i = 1; i < argc; i++) {
        for (const char *p = argv[i]; *p; p++) key_push((unsigned char)*p);
        if (i + 1 < argc) key_push(' ');
    }
    key_push(K_ENTER);
}

static void cmd_key(int argc, char **argv) {
    static const struct { const char *n; int k; } keys[] = {
        {"enter", K_ENTER}, {"esc", K_ESC}, {"up", K_UP}, {"bs", K_BS},
        {"f1", K_F1}, {"f2", K_F2}, {"f3", K_F3}, {"f4", K_F4}, {"f5", K_F5},
    };
    for (int i = 1; i < argc; i++)
        for (unsigned j = 0; j < sizeof keys / sizeof *keys; j++)
            if (!strcmp(argv[i], keys[j].n)) key_push(keys[j].k);
}

/* sequential read MB/s of a region, 32-bit loads, CPU only */
static float __no_inline_not_in_flash_func(seq_mbs)(uintptr_t base, uint32_t bytes) {
    volatile const uint32_t *p = (volatile const uint32_t *)base;
    uint32_t sum = 0;
    uint64_t t0 = time_us_64();
    for (uint32_t i = 0; i < bytes / 4; i += 4) sum += p[i] + p[i + 1] + p[i + 2] + p[i + 3];
    uint64_t t = time_us_64() - t0;
    (void)sum;
    return (float)bytes / (float)(t ? t : 1);
}

static void cmd_bw(int argc, char **argv) {
    const uint32_t n = 1u << 20;
    xip_cache_clean_all();
    printf("sequential 32-bit reads, MB/s (1 MB):\n");
    printf("  PSRAM cached   %.1f\n", (double)seq_mbs(0x11000000u + (2u << 20), n));
    printf("  PSRAM uncached %.1f\n", (double)seq_mbs(0x15000000u + (3u << 20), n));
    printf("  flash cached   %.1f\n", (double)seq_mbs(0x10000000u + (4u << 20), n));
    printf("  flash uncached %.1f\n", (double)seq_mbs(0x14000000u + (5u << 20), n));
    printf("  SRAM           %.1f\n", (double)seq_mbs((uintptr_t)v8_frame, sizeof v8_frame));
}

/* FNV-1a over the logits' bytes */
static uint32_t fnv(const void *p, size_t n, uint32_t h) {
    const uint8_t *b = p;
    while (n--) h = (h ^ *b++) * 16777619u;
    return h;
}

/* `golden 1,4,325,...`: the logits of a fixed sequence, top-1 and a hash per
 * position, to compare with ref/athena --tokens ... --dump-logits (tools/golden.py) */
static void cmd_golden(int argc, char **argv) {
    if (!model_ready || generating || argc < 2) { printf("ERR need a model and a token list\n"); return; }
    uint32_t all = 2166136261u;
    int pos = 0;
    uint64_t t0 = time_us_64();
    for (char *s = argv[1]; *s && pos < athena.m.c.ctx;) {
        char *e;
        int tok = (int)strtol(s, &e, 10);
        if (e == s) break;
        frank_watchdog_feed();
        float *lg = ath_forward(&athena.m, tok, pos);
        int best = 0;
        for (int i = 1; i < athena.m.c.vocab; i++) if (lg[i] > lg[best]) best = i;
        uint32_t h = fnv(lg, athena.m.c.vocab * sizeof(float), 2166136261u);
        all = fnv(lg, athena.m.c.vocab * sizeof(float), all);
        printf("pos %d tok %d top1 %d hash %08lx\n", pos, tok, best, (unsigned long)h);
        pos++;
        s = *e == ',' ? e + 1 : e;
    }
    printf("golden %d positions, all %08lx, %.2f tok/s\n", pos, (unsigned long)all,
           pos * 1e6 / (double)(time_us_64() - t0));
    ath_chat_reset(&athena.chat);   /* the KV cache now holds this sequence */
    term_chat_clear();
}

static void cmd_scheme(int argc, char **argv) {
    term_set_scheme(argc > 1 ? atoi(argv[1]) : term_scheme() + 1);
}

static void cmd_creativity(int argc, char **argv) {
    if (argc > 1) creativity = atoi(argv[1]) % 10;
    printf("creativity %d (temperature %.2f)\n", creativity, (double)temp_of(creativity));
    draw_status();
}


static void cmd_vid(int argc, char **argv) {
    printf("video %s %dx%d: frames %lu\n", v8_backend(), frank_video_width(), frank_video_height(),
           (unsigned long)frank_video_frame_count());
}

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

/* `put PATH SIZE`: "READY", then SIZE raw bytes straight from the CDC driver
 * (no console, no "~BOOT~" matching), then "OK <crc32>" (frank-war2's
 * cdc_xfer.c; tools/console.py put). The card is written 4 KB at a time. */
static void cmd_put(int argc, char **argv) {
#if FRANK_CONSOLE_USB
    static uint8_t buf[4 << 10];   /* SRAM is short on Z0 (PIO-USB) */
    static FIL f;
    if (argc < 3 || generating) { printf("ERR put PATH SIZE\n"); return; }
    uint32_t size = (uint32_t)strtoul(argv[2], NULL, 10), got = 0, fill = 0, crc = 0;
    char dir[64];
    strncpy(dir, argv[1], sizeof dir - 1);
    char *slash = strrchr(dir, '/');
    if (slash && slash != dir) *slash = 0, f_mkdir(dir);
    FRESULT r = f_open(&f, argv[1], FA_WRITE | FA_CREATE_ALWAYS);
    if (r != FR_OK) { printf("ERR create %s: %d\n", argv[1], r); return; }
    printf("READY\n");
    uint64_t last = time_us_64();
    int err = 0;
    while (got < size) {
        uint32_t want = size - got < sizeof buf - fill ? size - got : sizeof buf - fill;
        int n = stdio_get_until((char *)buf + fill, (int)want, make_timeout_time_ms(100));
        frank_watchdog_feed();
        if (n <= 0) {
            if (time_us_64() - last > 5000000) break;   /* the host went away */
            continue;
        }
        last = time_us_64();
        crc = crc32_update(crc, buf + fill, (size_t)n);
        fill += (uint32_t)n, got += (uint32_t)n;
        if (fill == sizeof buf || got == size) {
            UINT wr = 0;
            if (!err && (f_write(&f, buf, fill, &wr) != FR_OK || wr != fill)) err = 1;
            fill = 0;
        }
    }
    f_close(&f);
    if (got < size) printf("ERR timeout at %lu\n", (unsigned long)got);
    else if (err) printf("ERR write\n");
    else printf("CRC %08lx\n", (unsigned long)crc);
#else
    printf("ERR no console upload in the HID build\n");
#endif
}

static void load_progress(int stage, int pct) {
    static int last = -1;
    if (stage == LOAD_INSTALL && pct / 10 != last / 10) printf("  installing to flash %d%%\n", pct);
    last = pct;
}

/* `load [N]`: the model again from the card (after a `put`): ATHENA2.BIN + EXPERTS.BIN, or
 * ATHENA.BIN; N: at most N experts in PSRAM (testing the flash path), -1 as many as fit */
static bool booting = true;        /* the boot is loading the model: no `load` inside it */

static void cmd_load(int argc, char **argv) {
    if (generating || booting) { printf("ERR busy\n"); return; }
    if (argc > 1) model_psram_experts_max = atoi(argv[1]);
    model_ready = false;
    uint64_t t0 = time_us_64();
    const char *err = model_load(load_progress);
    if (err) { printf("ERR %s\n", err); return; }
    model_ready = true;
    printf("loaded v%d, %lu bytes dense in %llu ms", athena.version, (unsigned long)athena.file_bytes,
           (unsigned long long)(time_us_64() - t0) / 1000);
    if (athena.version == 2)
        printf("; experts %d in PSRAM, %d in flash%s", athena.experts_in_psram,
               athena.experts_total - athena.experts_in_psram, athena.installed_now ? " (installed now)" : "");
    if (athena.installed_now) printf("; install %lu ms", (unsigned long)athena.install_ms);
    printf("\n");
    set_language();
    term_chat_clear();
    draw_status();
}

/* `experts`: v2's experts: PSRAM or flash, the flash part's CRC, how often each was chosen */
static void cmd_experts(int argc, char **argv) {
    if (!model_ready || athena.version != 2) { printf("ERR no mixture-of-experts model loaded\n"); return; }
    const AthModel *m = &athena.m;
    int E = m->c.n_experts;
    printf("%d experts x %d layers, top %d, %lu bytes each; %d in PSRAM, %d in flash at 0x%08lx (%lu bytes, crc %08lx)\n",
           E, m->c.n_layers, m->c.top_k, (unsigned long)m->expert_stride, athena.experts_in_psram,
           athena.experts_total - athena.experts_in_psram, (unsigned long)(XIP_BASE + EXPERTS_FLASH_OFFSET),
           (unsigned long)athena.flash_bytes, (unsigned long)athena.flash_region_crc);
    printf("flash size %lu KB\n", (unsigned long)(model_flash_size() >> 10));
    for (int l = 0; l < m->c.n_layers; l++) {
        printf("layer %2d:", l);
        for (int e = 0; e < E; e++) {
            uintptr_t p = (uintptr_t)m->layers[l].experts[e];
            printf(" %c%lu", p >= 0x11000000u ? 'p' : 'f', (unsigned long)m->expert_hits[l * E + e]);
        }
        printf("\n");
    }
}

/* `mv [0|1|2|3] [PCT]`: 0 the reference C loop, 1 SMLAD on core 0, 2 both cores
 * (PCT: core 1's rows; the default), 3 both cores on the streamed weights */
static void cmd_mv(int argc, char **argv) {
    if (argc > 1) {
        int mode = atoi(argv[1]);
        athena.m.matvec = mode ? matvec_dual : NULL;
        matvec_set(mode >= 2, argc > 2 ? atoi(argv[2]) : 0);
        matvec_set_stream(mode >= 3);
        matvec_set_solo(mode == 4);         /* 4: streamed, core 0 alone (test) */
    }
    const char *k = !athena.m.matvec ? "reference C" : !matvec_split() ? "SMLAD, core 0" :
                    matvec_streaming() ? "SMLAD, two cores, streamed" : "SMLAD, two cores";
    printf("matvec: %s; streamed %lu, stalls %lu, aborts %lu\n", k, (unsigned long)matvec_streamed,
           (unsigned long)matvec_stalls, (unsigned long)matvec_aborts);
    if (matvec_aborts)
        printf("first abort (after %lu streams; matrix %lu rows x %lu bytes): take %lu issued %lu of %lu chunks, slots %08lx, dma left %lu busy %lu, "
               "xip stat %08lx stream left %lu, src %08lx\n", (unsigned long)matvec_diag[10],
               (unsigned long)(matvec_diag[9] >> 16), (unsigned long)(matvec_diag[9] & 0xffff), (unsigned long)matvec_diag[0],
               (unsigned long)matvec_diag[1], (unsigned long)matvec_diag[2], (unsigned long)matvec_diag[3],
               (unsigned long)matvec_diag[4], (unsigned long)matvec_diag[5], (unsigned long)matvec_diag[6],
               (unsigned long)matvec_diag[7], (unsigned long)matvec_diag[8]);
}

static void cmd_rm(int argc, char **argv) {
    if (argc < 2) { printf("ERR rm PATH\n"); return; }
    FRESULT r = f_unlink(argv[1]);
    printf(r == FR_OK ? "removed %s\n" : "ERR %s: %d\n", argv[1], r);
}

static void cmd_xs(int argc, char **argv) {
    if (argc < 3) { printf("ERR xs ADDR BYTES\n"); return; }
    uint32_t addr = (uint32_t)strtoul(argv[1], NULL, 0), bytes = (uint32_t)strtoul(argv[2], NULL, 0) & ~3u, left = 0;
    long us = matvec_stream_test(addr, bytes, &left);
    if (us < 0) printf("xs %08lx %lu: STOPPED, %lu words left\n", (unsigned long)addr, (unsigned long)bytes, (unsigned long)left);
    else printf("xs %08lx %lu: %ld us, %.1f MB/s\n", (unsigned long)addr, (unsigned long)bytes, us, (double)bytes / (double)us);
}

/* `addr`: where the engine's per-token buffers live (0x11.. = PSRAM, 0x20.. = SRAM) */
static void cmd_addr(int argc, char **argv) {
    const AthModel *m = &athena.m;
    printf("x %p xb %p xb2 %p hb %p hb2 %p q %p k %p v %p att %p logits %p qx %p sx %p\n",
           (void *)m->x, (void *)m->xb, (void *)m->xb2, (void *)m->hb, (void *)m->hb2, (void *)m->q,
           (void *)m->k, (void *)m->v, (void *)m->att, (void *)m->logits, (void *)m->qx, (void *)m->sx);
    printf("layers %p norm0 %p final_norm %p moe_out %p router_logits %p\n", (void *)m->layers,
           m->layers ? (void *)m->layers[0].att_norm : NULL, (void *)m->final_norm, (void *)m->moe_out,
           (void *)m->router_logits);
}

static void cmd_reboot(int argc, char **argv) { frank_reboot_clean(false); }

/* the commands take the console's line as argc/argv (argv[0]: the name) */
typedef void (*argv_cmd_fn)(int argc, char **argv);

static void run_argv(argv_cmd_fn fn, const char *name, const char *args) {
    static char buf[1024];
    char *argv[16];
    int argc = 0;
    argv[argc++] = (char *)name;
    snprintf(buf, sizeof buf, "%s", args);
    for (char *p = strtok(buf, " "); p && argc < 16; p = strtok(NULL, " ")) argv[argc++] = p;
    fn(argc, argv);
}

#define COMMANDS(X) \
    X(stat, cmd_stat, "board, model and speed") \
    X(type, cmd_type, "TEXT: type it on the terminal, then Enter") \
    X(key, cmd_key, "enter|esc|up|bs|f1..f5") \
    X(bw, cmd_bw, "memory read bandwidth") \
    X(golden, cmd_golden, "IDS: logits hashes of a token sequence") \
    X(scheme, cmd_scheme, "[0..2]: green, amber, white") \
    X(creat, cmd_creativity, "[0..9]: sampling temperature") \
    X(vid, cmd_vid, "video back-end and frame count") \
    X(addr, cmd_addr, "where the engine's buffers live") \
    X(xs, cmd_xs, "ADDR BYTES: stream a range alone (XIP stream + DMA)") \
    X(mv, cmd_mv, "[0|1|2|3] [PCT]: matvec kernel, cores, core 1 share") \
    X(put, cmd_put, "PATH SIZE: upload a file to the microSD (tools/console.py)") \
    X(load, cmd_load, "load the model again (ATHENA2.BIN + EXPERTS.BIN, or ATHENA.BIN)") \
    X(rm, cmd_rm, "PATH: delete a file on the microSD") \
    X(experts, cmd_experts, "where the experts are, the flash CRC, routing counts") \
    X(reboot, cmd_reboot, "restart")

#define THUNK(name, fn, help) static void name##_thunk(const char *a) { run_argv(fn, #name, a); }
COMMANDS(THUNK)
#define ADD(name, fn, help) frank_console_add(#name, name##_thunk, help);

/* ---- boot -------------------------------------------------------------------- */

/* the loader's stages as boot lines, each with its bar (and on the console) */
static int boot_stage = -1;

static void boot_progress(int stage, int pct) {
    static int shown = -1;
    static const char *const names[] = {
        [LOAD_DENSE] = "LOADING ATHENA",
        [LOAD_EXPERTS] = "LOADING THE EXPERTS INTO PSRAM",
        [LOAD_CHECK] = "CHECKING THE EXPERTS IN FLASH",
        [LOAD_INSTALL] = "INSTALLING ATHENA TO FLASH - DO NOT POWER OFF",
        [LOAD_VERIFY] = "VERIFYING THE FLASH",
    };
    static const char *const names_ru[] = {
        [LOAD_DENSE] = "ЗАГРУЗКА АФИНЫ",
        [LOAD_EXPERTS] = "ЗАГРУЗКА ЭКСПЕРТОВ В PSRAM",
        [LOAD_CHECK] = "ПРОВЕРКА ЭКСПЕРТОВ ВО ФЛЕШ-ПАМЯТИ",
        [LOAD_INSTALL] = "УСТАНОВКА АФИНЫ ВО ФЛЕШ-ПАМЯТЬ - НЕ ВЫКЛЮЧАЙТЕ ПИТАНИЕ",
        [LOAD_VERIFY] = "ПРОВЕРКА ФЛЕШ-ПАМЯТИ",
    };
    if (stage != boot_stage) {
        if (boot_stage >= 0) term_boot_line("", L_DIM, 0);   /* keep the last bar */
        term_boot_line(ui_ru ? names_ru[stage] : names[stage], stage == LOAD_INSTALL ? L_BRIGHT : L_TEXT, 0);
        printf("%s\n", names[stage]);
        boot_stage = stage, shown = -1;
    }
    if (pct != shown) {
        term_boot_progress(0, pct);
        if (stage == LOAD_INSTALL && pct / 10 != shown / 10) printf("  %d%%\n", pct);
        shown = pct;
    }
    service();
}

static void boot(void) {
    char line[160];                 /* UTF-8: a Russian letter is two bytes */
    term_boot_reset();
    term_boot_line("Athena Neural Interface v." ATHENA_VERSION, L_BRIGHT, 8);
    term_boot_line(TR("Created by Mikhail Matveev, 2026", "Создатель: Михаил Матвеев, 2026"), L_DIM, 4);
    term_boot_line("rh1.tech   xtreme@rh1.tech", L_DIM, 4);
    term_boot_line("", L_DIM, 0);
    snprintf(line, sizeof line, TR("%s  RP2350 @ %lu MHZ  ...  OK", "%s  RP2350 @ %lu МГЦ  ...  OK"), board_name,
             (unsigned long)(clock_get_hz(clk_sys) / 1000000));
    term_boot_line(line, L_TEXT, 4);
    snprintf(line, sizeof line, TR("PSRAM %luK  ...  OK", "PSRAM %lu КБ  ...  OK"), (unsigned long)(frank_psram_size() >> 10));
    term_boot_line(line, L_TEXT, 4);
    int colours = strcmp(v8_backend(), "pio") ? 256 : FRANK_VIDEO_HIRES_PIO_COLOURS;
    snprintf(line, sizeof line, TR("HDMI 640X480 %d COLOURS  ...  OK", "HDMI 640X480, %d ЦВЕТОВ  ...  OK"), colours);
    term_boot_line(line, L_TEXT, 4);
#if FRANK_USB_HOST
    term_boot_line(TR("USB KEYBOARD  ...  READY", "USB-КЛАВИАТУРА  ...  ГОТОВА"), L_TEXT, 4);
#else
    term_boot_line(TR("PS/2 KEYBOARD  ...  READY", "КЛАВИАТУРА PS/2  ...  ГОТОВА"), L_TEXT, 4);
#endif
#if FRANK_CONSOLE_USB && FRANK_USB_HOST != 1
    term_boot_line(TR("USB: DEVELOPMENT CONSOLE", "USB: КОНСОЛЬ РАЗРАБОТЧИКА"), L_DIM, 4);
#endif
    bool alerted = false;
    while (!model_sd_mount()) {
        term_alert(TR("INSERT MICROSD CARD", "ВСТАВЬТЕ КАРТУ MICROSD"),
                   TR("ATHENA.BIN GOES IN /ATHENA", "ФАЙЛЫ МОДЕЛИ - В ПАПКЕ /ATHENA"));
        alerted = true;
        for (int i = 0; i < 100; i++) service(), sleep_ms(10);
    }
    if (alerted) term_boot_reset();   /* the alert's box over the log: start it again */
    term_boot_line(TR("MICROSD  ...  OK", "КАРТА MICROSD  ...  OK"), L_TEXT, 4);
    for (;;) {
        boot_stage = -1;
        const char *err = model_load(boot_progress);
        if (!err) break;
        printf("model: %s\n", err);
        term_alert(err, TR("COPY ATHENA2.BIN AND EXPERTS.BIN (OR ATHENA.BIN) TO /ATHENA",
                           "ЗАПИШИТЕ ATHENA2.BIN И EXPERTS.BIN В ПАПКУ /ATHENA"));
        alerted = true;
        for (int i = 0; i < 200; i++) service(), sleep_ms(10);
        model_sd_mount();
    }
    term_boot_line("", L_DIM, 0);
    booting = false;
    model_ready = true;
    set_language();                 /* from here on: the model's language */
    if (athena.version == 2)
        snprintf(line, sizeof line, TR("ATHENA 2: %d LAYERS, %d WIDE, %d EXPERTS x %d, TOP %d  ...  OK",
                                       "АФИНА 2: %d СЛОЁВ, ШИРИНА %d, %d ЭКСПЕРТОВ x %d, ПО %d  ...  OK"),
                 athena.m.c.n_layers, athena.m.c.dim, athena.m.c.n_experts, athena.m.c.n_layers, athena.m.c.top_k);
    else
        snprintf(line, sizeof line, TR("ATHENA: %d LAYERS, %d WIDE, %d WORDS, %lu BYTES  ...  OK",
                                       "АФИНА: %d СЛОЁВ, ШИРИНА %d, %d СЛОВ, %lu БАЙТ  ...  OK"),
                 athena.m.c.n_layers, athena.m.c.dim, athena.m.c.vocab, (unsigned long)athena.file_bytes);
    term_boot_line(line, L_TEXT, 4);
    printf("%s\n", line);
    if (athena.installed_now) printf("experts installed to flash in %lu ms\n", (unsigned long)athena.install_ms);
    term_boot_line("", L_DIM, 0);
    term_boot_line(TR("> RUN ATHENA.EXE", "> ЗАПУСК ATHENA.EXE"), L_BRIGHT, 30);
    sleep_ms(400);
}

int main(void) {
    frank_init("Athena", ATHENA_VERSION);
    printf("Athena " ATHENA_VERSION " on %s (%s %s)\n", board_name, __DATE__, __TIME__);
    frank_watchdog_start(8000);

    if (!v8_init()) printf("video: init failed\n");   /* its DMA before the microSD driver picks its own */
    term_init();
    matvec_init();                  /* after the HDMI's DMA, before the microSD's and core 1 */
    frank_launch_core1(core1_main);
    frank_input_init();
    COMMANDS(ADD)
    frank_boot_ok();                /* up: a missing card or model is not a failed boot */

    boot();
    term_chrome();
    term_chat_write(TR("Welcome to Athena. Ask me a question.", "Добро пожаловать! Я Афина. Задайте мне вопрос."), L_BRIGHT);
    term_chat_newline();
    term_chat_write(TR("Press F1 for help.", "Нажмите F1 для справки."), L_DIM);
    term_chat_newline();
    term_chat_newline();
    draw_status();

    uint32_t blink_at = 0;
    bool blink = true;
    for (uint32_t pass = 0;; pass++) {
        frank_crumb(1, pass);
        frank_crumb_tick();
        service();
        poll_keyboard();
        for (int k; (k = key_pop()) >= 0;) handle_key(k);
        chat_service();
        uint32_t now = to_ms_since_boot(get_absolute_time());
        if (now - blink_at > 500) blink = !blink, blink_at = now;
        /* the input line, when it changes (a redraw every pass would flicker) */
        static char shown[sizeof input] = "\1";
        static int shown_blink = -1;
        const char *want = generating ? "" : input;
        int want_blink = !generating && blink;
        if (strcmp(shown, want) || shown_blink != want_blink) {
            term_input(want, want_blink);
            strcpy(shown, want);
            shown_blink = want_blink;
        }
    }
}

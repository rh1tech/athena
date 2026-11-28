/*
 * Athena — 640 x 480 8-bit on HDMI.
 *
 * Copyright (c) 2026 Mikhail Matveev <xtreme@rh1.tech>
 * https://github.com/rh1tech/athena
 * SPDX-License-Identifier: GPL-3.0-or-later
 *
 * The frame is 640 x 480 bytes in SRAM, drawn in place; frank-sdk's hi-res
 * mode sends each row through the palette as it is scanned out (HSTX: M2,
 * FRANK Next; PIO: Z0, whose HDMI pins the HSTX cannot reach). Palette
 * changes take effect at the next frame.
 *
 * Scanlines on the HSTX boards: odd lines are sent as a copy of the row with
 * every index moved up by 32, where the palette holds the same colours,
 * dimmer. The PIO back-end shows 16 colours in this mode: no room for the
 * copy, so no scanlines there.
 */
#include "video8.h"

#include <string.h>

#include "frank/video.h"
#include "hardware/sync.h"
#include "pico/stdlib.h"

uint8_t v8_frame[V8_H][V8_W] __attribute__((aligned(4)));
volatile uint32_t v8_vsyncs;

static bool pio_back_end;
/* the dimmed odd lines, made in the line interrupt: the back-end reads a row
 * a line or two after asking for it */
static uint32_t dim_rows[4][V8_W / 4];

static const uint8_t *__not_in_flash_func(row_fn)(uint32_t row) {
    if (row >= V8_H) return NULL;
    if (pio_back_end || !(row & 1)) return v8_frame[row];
    const uint32_t *s = (const uint32_t *)v8_frame[row];
    uint32_t *d = dim_rows[row & 3];
    for (int i = 0; i < V8_W / 4; i++) d[i] = s[i] | 0x20202020u;
    return (const uint8_t *)d;
}

static void __not_in_flash_func(vsync_fn)(void) { v8_vsyncs++; }

bool v8_init(void) {
    if (!frank_video_set_mode(V8_W, V8_H)) return false;
    frank_video_init();
    pio_back_end = !strcmp(frank_video_backend(), "pio");
    frank_video_set_row_callback(row_fn);
    frank_video_set_vsync_callback(vsync_fn);
    return true;
}

void v8_start(void) { frank_video_start(); }

const char *v8_backend(void) { return frank_video_backend(); }

void v8_set_palette(const uint8_t rgb[32][3], int scan_pct) {
    static uint8_t pal[256][3];
    memset(pal, 0, sizeof pal);
    for (int i = 0; i < 32; i++)
        for (int c = 0; c < 3; c++) {
            pal[i][c] = rgb[i][c];
            pal[i + 32][c] = (uint8_t)(rgb[i][c] * scan_pct / 100);
        }
    frank_video_set_palette(&pal[0][0], 3);
}

void v8_wait_vsync(void) {
    uint32_t v = v8_vsyncs;
    absolute_time_t end = make_timeout_time_ms(40);
    while (v8_vsyncs == v && !time_reached(end)) tight_loop_contents();
}

/*
 * Athena — 640 x 480 8-bit on HDMI (frank-sdk's hi-res video mode).
 *
 * Copyright (c) 2026 Mikhail Matveev <xtreme@rh1.tech>
 * https://github.com/rh1tech/athena
 * SPDX-License-Identifier: GPL-3.0-or-later
 */
#ifndef VIDEO8_H
#define VIDEO8_H

#include <stdbool.h>
#include <stdint.h>

#define V8_W 640
#define V8_H 480

/* the frame, 8-bit indices, drawn in place (single buffered). The terminal
 * uses indices 0..15 only: a PIO board (Z0) shows no more in this mode. */
extern uint8_t v8_frame[V8_H][V8_W];
extern volatile uint32_t v8_vsyncs;

/* Core 0, before the microSD; core 1 then calls v8_start(). */
bool v8_init(void);
void v8_start(void);
/* Colours 0..31 (RGB888) from the next vertical blank. On an HSTX board odd
 * lines show them at scan_pct % brightness: the CRT's scanlines. */
void v8_set_palette(const uint8_t rgb[32][3], int scan_pct);
void v8_wait_vsync(void);
const char *v8_backend(void);

#endif

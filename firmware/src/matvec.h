/*
 * Athena — the int4 x int8 matrix-vector product on two Cortex-M33s.
 *
 * Copyright (c) 2026 Mikhail Matveev <xtreme@rh1.tech>
 * https://github.com/rh1tech/athena
 * SPDX-License-Identifier: GPL-3.0-or-later
 */
#ifndef MATVEC_H
#define MATVEC_H

#include <stdbool.h>

#include "athena_core.h"

/* AthMatvecFn: rows split between core 0 (the caller) and core 1 */
void matvec_dual(const AthModel *m, float *y, const AthQ4 *w, int r0, int r1);
/* core 1's loop after it has started the HDMI scan-out */
void matvec_core1_loop(void);
/* two_cores false: core 0 alone; core1_pct: core 1's share of the rows */
void matvec_set(bool two_cores, int core1_pct);
int matvec_split(void);
/* claims the stream DMA channel, its interrupt (DMA_IRQ_0, on this core) */
void matvec_init(void);
/* stream the weights through the XIP stream FIFO (two cores only) */
void matvec_set_stream(bool on);
void matvec_set_solo(bool on);
long matvec_stream_test(uint32_t addr, uint32_t bytes, uint32_t *left);
bool matvec_streaming(void);
extern volatile uint32_t matvec_streamed, matvec_stalls, matvec_aborts, matvec_diag[11];

#endif

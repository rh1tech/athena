/*
 * Athena — the shared engine (ref/athena_core.c), built for the board.
 *
 * Copyright (c) 2026 Mikhail Matveev <xtreme@rh1.tech>
 * https://github.com/rh1tech/athena
 * SPDX-License-Identifier: GPL-3.0-or-later
 *
 * The same source as the Mac's ref/athena: only ATH_HOT differs, putting
 * the forward pass and its kernels in SRAM. From flash they would share
 * the QSPI bus with the weights streaming out of PSRAM, and the XIP cache
 * that the weights sweep through every token.
 */
#include "pico.h"

#define ATH_HOT __not_in_flash("ath")
#include "athena_core.c"

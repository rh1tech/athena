/*
 * Athena — the model from the microSD: the dense part into PSRAM, a
 * mixture of experts' experts into PSRAM as far as they fit and the rest
 * into the flash (installed once).
 *
 * Copyright (c) 2026 Mikhail Matveev <xtreme@rh1.tech>
 * https://github.com/rh1tech/athena
 * SPDX-License-Identifier: GPL-3.0-or-later
 */
#ifndef MODEL_H
#define MODEL_H

#include <stdbool.h>
#include <stdint.h>

#include "athena_core.h"

#define MODEL_DIR "/athena"
#define MODEL_PATH "/athena/ATHENA.BIN"        /* v1, dense */
#define MODEL2_PATH "/athena/ATHENA2.BIN"      /* v2, mixture of experts ... */
#define EXPERTS_PATH "/athena/EXPERTS.BIN"     /* ... and its experts */
#define EXPERTS_FLASH_OFFSET (1u << 20)        /* in the flash, after the firmware */

typedef struct {
    AthModel m;
    AthTokenizer t;
    AthChat chat;
    int version;                /* 1 or 2 */
    uint32_t file_bytes;        /* the dense part */
    uint32_t psram_used;        /* model + run state (+ experts), bytes */
    uint32_t sram_used;
    /* v2 */
    int experts_total, experts_in_psram;
    uint32_t flash_region_crc, flash_bytes;
    bool installed_now;         /* the flash part was written at this boot */
    uint32_t install_ms;
} athena_t;

extern athena_t athena;
/* testing: at most this many experts in PSRAM (-1: as many as fit) */
extern int model_psram_experts_max;

enum { LOAD_DENSE, LOAD_EXPERTS, LOAD_CHECK, LOAD_INSTALL, LOAD_VERIFY };

bool model_sd_mount(void);
/* ATHENA2.BIN (+ EXPERTS.BIN) if present, else ATHENA.BIN. NULL on success,
 * else the reason; progress(stage, pct) as it goes (stage: LOAD_*). */
const char *model_load(void (*progress)(int stage, int pct));
uint32_t model_flash_size(void);

#endif

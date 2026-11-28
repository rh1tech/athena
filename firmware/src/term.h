/*
 * Athena — the green-phosphor terminal: 80 x 30 cells of 8 x 16 on 640 x 480.
 *
 * Copyright (c) 2026 Mikhail Matveev <xtreme@rh1.tech>
 * https://github.com/rh1tech/athena
 * SPDX-License-Identifier: GPL-3.0-or-later
 */
#ifndef TERM_H
#define TERM_H

#include <stdbool.h>

#define TERM_COLS 80
#define TERM_ROWS 30

/* brightness levels of the phosphor: 0 is the background, 15 full */
enum { L_BG = 0, L_FAINT = 4, L_DIM = 8, L_TEXT = 12, L_BRIGHT = 15 };
/* errors, whatever the scheme: two phosphor steps no text uses, so that the
 * whole palette is 16 colours (all a PIO board shows at 640 x 480) */
#define L_RED 14
#define L_RED_GLOW 11

enum { SCHEME_GREEN, SCHEME_AMBER, SCHEME_WHITE, SCHEME_COUNT };

void term_init(void);
void term_set_scheme(int scheme);
int term_scheme(void);

/* one cell (a CP866 glyph) / a UTF-8 string at a cell; inverse: dark text on a lit cell */
void term_cell(int col, int row, unsigned char ch, int level, bool inverse);
void term_text(int col, int row, const char *s, int level, bool inverse);
void term_center(int row, const char *s, int level);
int term_len(const char *s);            /* characters of a UTF-8 string (cells it takes) */
void term_clear_rows(int row0, int row1);
void term_hline(int row, int level);

/* the frame around the session: the title line, separators, status bar */
void term_chrome(void);
void term_status(const char *left, const char *right);

/* the scrolling chat area (word-wrapped, rows 2..26) */
void term_chat_clear(void);
void term_chat_write(const char *s, int level);
void term_chat_newline(void);
void term_chat_cursor(bool on);

/* the input line (row 28) */
void term_input(const char *text, bool cursor_on);

/* full-screen boot log and alerts (before the chrome) */
void term_boot_reset(void);
void term_boot_line(const char *s, int level, int type_ms);
void term_boot_progress(int row, int pct);
void term_alert(const char *line1, const char *line2);

#endif

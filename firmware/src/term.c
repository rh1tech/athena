/*
 * Athena — the green-phosphor terminal.
 *
 * Copyright (c) 2026 Mikhail Matveev <xtreme@rh1.tech>
 * https://github.com/rh1tech/athena
 * SPDX-License-Identifier: GPL-3.0-or-later
 *
 * A green-phosphor monitor, as the old terminals had: CP437 8x16 glyphs
 * (frank-286's VGA font, box drawing included), each with a one-pixel glow
 * in a dimmer step of the phosphor; scanlines from video8's dim odd-line
 * palette. The palette is 16 steps from the tube's black to the phosphor,
 * so a scheme change (green, amber, white) is a palette swap, no redraw.
 *
 * Text comes in as UTF-8 (the model's, and the Russian keyboard's) and is
 * drawn in the font's code page, CP866: ASCII as is, the Russian alphabet
 * (А-я, Ё, ё) to its glyphs, anything else as '?'. The box drawing the
 * frame uses (═ █ ░) sits at the same codes in CP866 as in CP437.
 */
#include "term.h"

#include <stdio.h>
#include <string.h>

#include "font8x16.h"
#include "pico/stdlib.h"
#include "video8.h"

#define CHAT_TOP 2          /* under the one-line title and its rule */
#define CHAT_LEFT 1        /* a margin, as the terminals have */
#define CHAT_BOTTOM 26
#define INPUT_ROW 28
#define STATUS_ROW 29

static int scheme;

/* tube black and phosphor for each scheme */
static const uint8_t SCHEMES[SCHEME_COUNT][2][3] = {
    {{0x03, 0x0e, 0x06}, {0x41, 0xff, 0x7a}},   /* phosphor green */
    {{0x10, 0x09, 0x02}, {0xff, 0xb6, 0x42}},   /* amber */
    {{0x06, 0x09, 0x0c}, {0xdc, 0xf0, 0xff}},   /* white */
};

static void build_palette(void) {
    static uint8_t rgb[32][3];
    const uint8_t *bg = SCHEMES[scheme][0], *fg = SCHEMES[scheme][1];
    memset(rgb, 0, sizeof rgb);
    for (int i = 0; i < 16; i++) {
        /* a gamma-ish curve: the low steps stay dark, for glow and dim text */
        int w = i * i + 2 * i;              /* 0 .. 255 */
        for (int c = 0; c < 3; c++)
            rgb[i][c] = (uint8_t)(bg[c] + (fg[c] - bg[c]) * w / 255);
    }
    rgb[L_RED][0] = 0xff, rgb[L_RED][1] = 0x48, rgb[L_RED][2] = 0x30;
    rgb[L_RED_GLOW][0] = 0x50, rgb[L_RED_GLOW][1] = 0x10, rgb[L_RED_GLOW][2] = 0x0a;
    v8_set_palette(rgb, 62);
}

void term_set_scheme(int s) {
    scheme = (s % SCHEME_COUNT + SCHEME_COUNT) % SCHEME_COUNT;
    build_palette();
}

int term_scheme(void) { return scheme; }

void term_init(void) {
    memset(v8_frame, L_BG, sizeof v8_frame);
    build_palette();
}

/* ---- UTF-8 -> CP866 ------------------------------------------------------- */

static unsigned char cp866(unsigned cp) {
    if (cp < 0x80) return (unsigned char)cp;
    if (cp >= 0x410 && cp <= 0x43F) return (unsigned char)(0x80 + cp - 0x410);   /* А-п */
    if (cp >= 0x440 && cp <= 0x44F) return (unsigned char)(0xE0 + cp - 0x440);   /* р-я */
    if (cp == 0x401) return 0xF0;                                                  /* Ё */
    if (cp == 0x451) return 0xF1;                                                  /* ё */
    return '?';
}

/* one UTF-8 character of *s as a glyph code; *s moves past it */
static unsigned char next_glyph(const char **s) {
    const unsigned char *p = (const unsigned char *)*s;
    unsigned cp = p[0];
    int n = cp < 0x80 ? 0 : cp >= 0xF0 ? 3 : cp >= 0xE0 ? 2 : cp >= 0xC0 ? 1 : 0;
    cp &= n ? 0x3F >> n : 0xFF;
    int i = 1;
    for (; i <= n && (p[i] & 0xC0) == 0x80; i++) cp = cp << 6 | (p[i] & 0x3F);
    *s += i;
    return i <= n ? '?' : cp866(cp);
}

int term_len(const char *s) {
    int n = 0;
    while (*s) next_glyph(&s), n++;
    return n;
}

static int glow_of(int level) { return level == L_RED ? L_RED_GLOW : level / 4 + 1; }

void term_cell(int col, int row, unsigned char ch, int level, bool inverse) {
    if ((unsigned)col >= TERM_COLS || (unsigned)row >= TERM_ROWS) return;
    const uint8_t *g = &font_8x16[ch * 16];
    uint8_t fg = (uint8_t)level, glow = (uint8_t)glow_of(level), bg = L_BG;
    if (inverse) fg = L_BG, glow = (uint8_t)(level > 2 ? level - 2 : level), bg = (uint8_t)level;
    for (int r = 0; r < 16; r++) {
        uint8_t *px = &v8_frame[row * 16 + r][col * 8];
        unsigned bits = g[r];
        unsigned near = (r ? g[r - 1] : 0) | (r < 15 ? g[r + 1] : 0) | bits << 1 | bits >> 1;
        unsigned halo = near & ~bits & 0xff;
        for (int x = 0; x < 8; x++) {
            unsigned m = 1u << x;          /* the font's bit 0 is the left pixel */
            px[x] = (bits & m) ? fg : (halo & m) ? glow : bg;
        }
    }
}

void term_text(int col, int row, const char *s, int level, bool inverse) {
    while (*s && col < TERM_COLS)
        term_cell(col++, row, next_glyph(&s), level, inverse);
}

void term_center(int row, const char *s, int level) {
    term_text((TERM_COLS - term_len(s)) / 2, row, s, level, false);
}

void term_clear_rows(int row0, int row1) {
    if (row0 < 0) row0 = 0;
    if (row1 >= TERM_ROWS) row1 = TERM_ROWS - 1;
    if (row1 >= row0) memset(&v8_frame[row0 * 16][0], L_BG, (size_t)(row1 - row0 + 1) * 16 * V8_W);
}

void term_hline(int row, int level) {
    for (int c = 0; c < TERM_COLS; c++) term_cell(c, row, 0xCD, level, false);   /* ═ */
}

void term_chrome(void) {
    term_clear_rows(0, TERM_ROWS - 1);
    static const char ver[] = "v." ATHENA_VERSION;
    term_text(CHAT_LEFT, 0, "Athena Neural Interface", L_BRIGHT, false);
    term_text(TERM_COLS - 1 - (int)(sizeof ver - 1), 0, ver, L_BRIGHT, false);
    term_hline(1, L_FAINT + 2);
    term_hline(CHAT_BOTTOM + 1, L_FAINT + 2);
    term_chat_clear();
}

void term_status(const char *left, const char *right) {
    int nl = term_len(left), nr = term_len(right);
    for (int c = 0; c < TERM_COLS; c++) term_cell(c, STATUS_ROW, ' ', L_TEXT, true);
    term_text(1, STATUS_ROW, left, L_TEXT, true);
    if (nr < TERM_COLS - 2 - nl) term_text(TERM_COLS - 1 - nr, STATUS_ROW, right, L_TEXT, true);
}

/* ---- chat area ----------------------------------------------------------- */

static int chat_row = CHAT_TOP, chat_col = CHAT_LEFT;
static char line_ch[TERM_COLS];
static uint8_t line_lv[TERM_COLS];

static void chat_scroll(void) {
    uint8_t *top = &v8_frame[CHAT_TOP * 16][0];
    size_t row_bytes = 16 * V8_W, rows = CHAT_BOTTOM - CHAT_TOP;
    memmove(top, top + row_bytes, rows * row_bytes);
    term_clear_rows(CHAT_BOTTOM, CHAT_BOTTOM);
}

void term_chat_clear(void) {
    term_clear_rows(CHAT_TOP, CHAT_BOTTOM);
    chat_row = CHAT_TOP, chat_col = CHAT_LEFT;
}

void term_chat_newline(void) {
    term_cell(chat_col, chat_row, ' ', L_BG, false);   /* the cursor's cell */
    chat_col = CHAT_LEFT;
    if (chat_row == CHAT_BOTTOM) chat_scroll();
    else chat_row++;
}

static void chat_put(unsigned char c, int level) {
    if (c == '\n') {
        term_chat_newline();
        return;
    }
    if (c < 32) c = ' ';
    if (chat_col >= TERM_COLS - 1) {
        /* word wrap: carry the word being written to the next line */
        int cut = chat_col;
        while (cut > CHAT_LEFT && line_ch[cut - 1] != ' ') cut--;
        if (c == ' ' || cut == CHAT_LEFT || cut < TERM_COLS / 2) cut = chat_col;
        int n = chat_col - cut;
        char carry_ch[TERM_COLS];
        uint8_t carry_lv[TERM_COLS];
        memcpy(carry_ch, line_ch + cut, n);
        memcpy(carry_lv, line_lv + cut, n);
        for (int i = cut; i <= chat_col; i++) term_cell(i, chat_row, ' ', L_BG, false);   /* and the cursor */
        chat_col = cut;
        term_chat_newline();
        for (int i = 0; i < n; i++) {
            line_ch[CHAT_LEFT + i] = carry_ch[i], line_lv[CHAT_LEFT + i] = carry_lv[i];
            term_cell(CHAT_LEFT + i, chat_row, (unsigned char)carry_ch[i], carry_lv[i], false);
        }
        chat_col = CHAT_LEFT + n;
        if (c == ' ') return;            /* a space at the wrap is not shown */
    }
    line_ch[chat_col] = c, line_lv[chat_col] = (uint8_t)level;
    term_cell(chat_col++, chat_row, (unsigned char)c, level, false);
}

/* the answer arrives a token at a time, and a byte-fallback token can end
   inside a character: the bytes of an unfinished one wait for the rest */
void term_chat_write(const char *s, int level) {
    static char pend[4];
    static int npend;
    for (; *s; s++) {
        unsigned char b = (unsigned char)*s;
        if (b < 0x80 || b >= 0xC0) npend = 0;           /* ASCII or a lead byte: a new character */
        if (b < 0x80) {
            chat_put(b, level);
            continue;
        }
        if (npend < 4) pend[npend++] = (char)b;
        int need = (unsigned char)pend[0] >= 0xF0 ? 4 : (unsigned char)pend[0] >= 0xE0 ? 3 : 2;
        if (npend == need) {
            char tmp[5];
            const char *p = tmp;
            memcpy(tmp, pend, need);
            tmp[need] = 0;
            chat_put(next_glyph(&p), level);
            npend = 0;
        }
    }
}

void term_chat_cursor(bool on) {
    term_cell(chat_col, chat_row, on ? 0xDB : ' ', L_TEXT, false);   /* █ */
}

void term_input(const char *text, bool cursor_on) {
    int n = term_len(text), skip = n > TERM_COLS - 4 ? n - (TERM_COLS - 4) : 0;
    for (int i = 0; i < skip; i++) next_glyph(&text);    /* a long line shows its end */
    term_clear_rows(INPUT_ROW, INPUT_ROW);
    term_text(0, INPUT_ROW, ">", L_BRIGHT, false);
    term_text(2, INPUT_ROW, text, L_BRIGHT, false);
    if (cursor_on) term_cell(2 + n - skip, INPUT_ROW, 0xDB, L_TEXT, false);
}

/* ---- boot log ------------------------------------------------------------- */

static int boot_row;

void term_boot_reset(void) {
    term_clear_rows(0, TERM_ROWS - 1);
    boot_row = 1;
}

/* a line typed out at type_ms per character, the way the terminals print */
void term_boot_line(const char *s, int level, int type_ms) {
    if (boot_row >= TERM_ROWS - 1) {
        memmove(&v8_frame[16][0], &v8_frame[32][0], (size_t)(TERM_ROWS - 2) * 16 * V8_W);
        term_clear_rows(TERM_ROWS - 2, TERM_ROWS - 2);
        boot_row = TERM_ROWS - 2;
    }
    for (int c = 0; *s && c < TERM_COLS - 2; c++) {
        term_cell(c + 1, boot_row, next_glyph(&s), level, false);
        if (type_ms) {
            term_cell(c + 2, boot_row, 0xDB, L_TEXT, false);
            sleep_ms(type_ms);
            term_cell(c + 2, boot_row, ' ', L_BG, false);
        }
    }
    boot_row++;
}

/* a block bar on `row` (0 = the line after the last boot line) */
void term_boot_progress(int row, int pct) {
    if (!row) row = boot_row;
    int w = TERM_COLS - 12, fill = w * pct / 100;
    term_cell(1, row, '[', L_TEXT, false);
    for (int i = 0; i < w; i++) term_cell(2 + i, row, i < fill ? 0xDB : 0xB0, i < fill ? L_TEXT : L_FAINT, false);
    term_cell(2 + w, row, ']', L_TEXT, false);
    char p[8];
    snprintf(p, sizeof p, "%3d%%", pct);
    term_text(4 + w, row, p, L_TEXT, false);
}

void term_alert(const char *line1, const char *line2) {
    int r = TERM_ROWS / 2 - 2;
    term_clear_rows(r - 1, r + 3);
    for (int c = 10; c < 70; c++) term_cell(c, r - 1, 0xCD, L_RED, false), term_cell(c, r + 3, 0xCD, L_RED, false);
    term_center(r, line1, L_RED);
    if (line2) term_center(r + 2, line2, L_RED);
}

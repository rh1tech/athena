/* athena_core.h - the ATHENA.BIN engine, shared by the desktop CLI
   (athena_cli.c) and the RP2350 firmware (firmware/src/model.c).

   No stdio, no exit(): the caller owns memory (an allocator callback, told
   whether a buffer is hot) and I/O. Built with -ffp-contract=off on both
   sides, the forward pass gives bit-identical logits on the Mac and on the
   board: the dot products are integer, the float order is the source's. */
#ifndef ATHENA_CORE_H
#define ATHENA_CORE_H

#include <stddef.h>
#include <stdint.h>

/* the firmware puts the hot kernels in SRAM (code in flash would share the
   QSPI bus with the weights) */
#ifndef ATH_HOT
#define ATH_HOT
#endif

typedef struct {
    int dim, n_layers, n_heads, n_kv_heads, hidden, vocab, ctx, group;
    int n_experts, top_k;       /* ATH2; n_experts 0 for a dense ATH1 */
} AthConfig;

typedef struct {               /* int4 table: rows x cols, row-major as in the file */
    const uint8_t *p;
    int rows, cols, rowbytes;
} AthQ4;

typedef struct {
    float *att_norm, *ffn_norm;
    AthQ4 wq, wk, wv, wo, w1, w3, w2;   /* w1, w3, w2: dense (ATH1) */
    float *router;                       /* ATH2: n_experts x dim */
    const uint8_t **experts;             /* ATH2: each expert's w1, w3, w2, wherever it lives */
} AthLayer;

typedef struct AthModel AthModel;

/* y[r0..r1) = W x for rows r0..r1, x already quantised in m->qx / m->sx.
   The firmware splits the rows over both cores through this hook. */
typedef void (*AthMatvecFn)(const AthModel *m, float *y, const AthQ4 *w, int r0, int r1);

struct AthModel {
    AthConfig c;
    int hd, kv_dim;
    const uint8_t *emb8;       /* vocab x (4 + dim) */
    AthLayer *layers;
    float *final_norm;
    AthQ4 head;
    /* run state */
    float *x, *xb, *xb2, *hb, *hb2, *q, *k, *v, *att, *logits;
    float *rope_cos, *rope_sin; /* ctx x hd/2 */
    int8_t *qx;                 /* quantised matvec input */
    float *sx;
    int8_t *kc, *vc;            /* L x ctx x kv_dim */
    float *ks, *vs;             /* L x ctx x n_kv_heads */
    AthMatvecFn matvec;         /* NULL: ath_matvec_rows over all rows, here */
    /* ATH2 */
    float *moe_out, *router_logits;
    uint32_t experts_bytes, experts_crc, expert_stride;
    uint32_t *expert_hits;      /* n_layers x n_experts: how often each was chosen */
};

typedef struct { const char *str; int id; } AthPiece;

typedef struct {
    char **vocab;
    float *scores;
    AthPiece *sorted;
    int n, max_len, dummy_prefix, bos, eos;
    int byte_id[256];           /* <0xNN> piece ids, -1 if absent */
    int id_user, id_bot, id_end, id_nl;
    uint8_t *nomerge;           /* control, special and byte pieces: never a merge result */
    char *buf;                  /* merge scratch */
} AthTokenizer;

/* hot: a small buffer read every token (the firmware's SRAM); else big
   or rarely used (PSRAM). Must return zeroed memory, or NULL. */
typedef void *(*AthAlloc)(size_t n, int hot, void *ctx);

/* Parse ATH1 in place: buf must outlive the model (weights point into it).
   Returns NULL on success, else an error message. */
const char *ath_load(AthModel *m, AthTokenizer *t, const uint8_t *buf, size_t size, AthAlloc alloc, void *ctx);
/* ATH2: the experts as one block (EXPERTS.BIN, in one memory). A caller
   that splits them fills m->layers[l].experts[e] itself (expert (l, e) is
   at (l * n_experts + e) * expert_stride in the file). */
const char *ath_set_experts(AthModel *m, const uint8_t *experts, size_t size);

ATH_HOT void ath_matvec_rows(const AthModel *m, float *y, const AthQ4 *w, int r0, int r1);
float *ath_forward(AthModel *m, int tok, int pos);

/* One segment as SentencePiece encodes it (see athena_core.c). */
int ath_encode(AthTokenizer *t, const char *text, int prefix, int *out, int max);
/* The text of `tok` after `prev`, NUL-terminated in out (>= max_len + 1
   bytes); returns its length (0 for control tokens). */
int ath_decode(const AthTokenizer *t, int prev, int tok, char *out);

/* Sampling: temp <= 0 is greedy. probs: vocab entries of scratch. */
typedef struct { float p; int i; } AthProb;
int ath_sample(float *logits, int n, float temp, float top_p, AthProb *probs, uint64_t *rng);

/* ---- chat: "<|user|>" lowercased text "<|end|>" "<|bot|>" answer "<|end|>"
   The KV cache is kept across turns; when the context fills, the oldest
   turns are dropped and the rest is prefilled again. Driven one forward
   pass at a time, so a UI can keep running between them. */
typedef struct {
    AthModel *m;
    AthTokenizer *t;
    int *hist, *turn_start, *tmp;
    AthProb *probs;
    int base, n_hist, n_turns, pos;
    int prev, gen, state;       /* state: 0 idle, 1 prefilling, 2 generating */
    float *logits;
    float temp, top_p;
    uint64_t rng;
} AthChat;

const char *ath_chat_init(AthChat *ch, AthModel *m, AthTokenizer *t, AthAlloc alloc, void *ctx);
void ath_chat_reset(AthChat *ch);
/* Start a turn with the user's text (lowercased here). Returns 0, or -1 if
   it is too long for the context. */
int ath_chat_begin(AthChat *ch, const char *text);
/* One forward pass. Returns a generated token id (>= 0) to show, -1 while
   prefilling or re-prefilling (call again), -2 when the answer is done. */
int ath_chat_step(AthChat *ch);
/* Stop the answer now (Esc): closes the turn as if <|end|> came. */
void ath_chat_stop(AthChat *ch);

#endif

/* athena_core.c - the ATHENA.BIN engine, portable C99 (see athena_core.h).

   The kernels are the ones the RP2350 firmware runs: int8 input groups x
   int4 weight groups with integer dot products, an int8 KV cache, int8
   embedding lookup. Everything is allocated once in ath_load and
   ath_chat_init; the forward pass and the chat steps never allocate.

   Structure (forward pass, sampler, BPE encoder) adapted from Karpathy's
   llama2.c run.c / runq.c (MIT, github.com/karpathy/llama2.c).

   ATHENA.BIN, version 1. Little-endian; every section starts 4-byte aligned.

     header (20 bytes)
       char[4]  "ATH1"
       u16      dim, n_layers, n_heads, n_kv_heads, hidden_dim, vocab, ctx, group
     tokenizer
       u32      flags           bit 0: add a dummy-prefix space before encoding
       i32      bos_id, eos_id  (-1 = none)
       u32      max_piece_len
       vocab x  { f32 score, u8 len, u8 bytes[len] }   "▁" stored as " "
       u8       0 pad to a multiple of 4
     emb8       vocab x { f32 scale, i8 q[dim] }
     per layer: f32 attention_norm[dim]; Q4 wq, wk, wv, wo;
                f32 ffn_norm[dim];      Q4 w1, w3, w2
     f32        final_norm[dim]
     Q4         head (vocab x dim)
     Q4 row:    { f16 scale[cols/group], u8 packed[cols/2] },
                col 2j = low nibble of byte j, col 2j+1 = high nibble.

   ATHENA.BIN version 2 (ATH2, a mixture of experts; train/export.py):
     header (40 bytes) "ATH2", the 8 u16 above, u16 n_experts, top_k, 0, 0,
                u32 experts_bytes, experts_crc32, expert_stride
     tokenizer, emb8 as version 1
     per layer: f32 attention_norm[dim]; Q4 wq, wk, wv, wo;
                f32 ffn_norm[dim]; f32 router[n_experts][dim]
     f32 final_norm[dim]; Q4 head
   EXPERTS.BIN (a separate block: the board keeps it in flash): expert
     (l, e) at (l * n_experts + e) * expert_stride = Q4 w1 (hidden x dim),
     w3 (hidden x dim), w2 (dim x hidden); padded to 4096.
   The FFN: router logits = router . ffn_norm(x) (f32, in index order), the
   top_k largest (the lower index first on a tie), gates = softmax over
   those, sum of gate * SwiGLU_e in rank order.
*/
#include "athena_core.h"

#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static uint16_t rd16(const uint8_t *p) { return (uint16_t)(p[0] | p[1] << 8); }
static uint32_t rd32(const uint8_t *p) { return p[0] | p[1] << 8 | p[2] << 16 | (uint32_t)p[3] << 24; }
static float rdf32(const uint8_t *p) { uint32_t u = rd32(p); float f; memcpy(&f, &u, 4); return f; }

static ATH_HOT float half_to_float(uint16_t h)
{
    uint32_t s = (uint32_t)(h & 0x8000) << 16, e = (h >> 10) & 0x1F, m = h & 0x3FF, u;
    float f;
    if (e == 0) {                     /* zero or subnormal: m * 2^-24 */
        f = ldexpf((float)m, -24);
        return s ? -f : f;
    }
    if (e == 31)
        u = s | 0x7F800000 | m << 13;
    else
        u = s | (e + 112) << 23 | m << 13;
    memcpy(&f, &u, 4);
    return f;
}

/* ---- the engine's own math -----------------------------------------------
   libm's expf, sin, cos and pow differ between the Mac (Apple's libm) and the
   board (newlib) in the last bit now and then, and one bit in a softmax or a
   RoPE table is enough for the logits to drift apart. These use IEEE +, -,
   *, / only (exactly rounded on both; no FMA: -ffp-contract=off), so both
   machines compute the same bits, within about an ulp of libm. */

/* e^x in float: Cody-Waite reduction by ln 2, Cephes' polynomial */
static ATH_HOT float ath_expf(float x)
{
    float n, r, z, p;
    union { float f; uint32_t u; } k;
    if (x > 88.3f) x = 88.3f;
    if (x < -87.0f) return 0.0f;           /* below FLT_MIN: no subnormals, 0 on both */
    n = floorf(x * 1.44269504088896341f + 0.5f);
    r = x - n * 0.693359375f;
    r = r - n * -2.12194440e-4f;
    z = r * r;
    p = 1.9875691500e-4f;
    p = p * r + 1.3981999507e-3f;
    p = p * r + 8.3334519073e-3f;
    p = p * r + 4.1665795894e-2f;
    p = p * r + 1.6666665459e-1f;
    p = p * r + 5.0000001201e-1f;
    p = p * z + r + 1.0f;
    k.u = (uint32_t)((int)n + 127) << 23; /* 2^n, n in -126..127 here */
    return p * k.f;
}

/* e^x in double, for the tables at load time: reduction by ln 2, Taylor */
static double ath_exp(double x)
{
    double n = floor(x * 1.4426950408889634 + 0.5), r, term, sum;
    int i;
    union { double d; uint64_t u; } k;
    r = x - n * 6.93147180369123816490e-01;
    r = r - n * 1.90821492927058770002e-10;
    term = 1.0, sum = 1.0;
    for (i = 1; i < 22; i++) {
        term = term * r / i;
        sum += term;
    }
    k.u = (uint64_t)((int64_t)n + 1023) << 52;
    return sum * k.d;
}

/* sin and cos in double: quadrant reduction by pi/2 in three parts, Taylor */
static void ath_sincos(double x, double *s, double *c)
{
    double q = floor(x * 0.63661977236758134308 + 0.5), r, r2, ts, tc, ss, cc;
    int i, quad;
    r = x - q * 1.57079632673412561417e+00;
    r = r - q * 6.07710050650619224932e-11;
    r = r - q * 2.02226624879595063154e-21;
    r2 = r * r;
    ts = r, ss = r, tc = 1.0, cc = 1.0;
    for (i = 1; i < 14; i++) {
        ts = -ts * r2 / ((2 * i) * (2 * i + 1));
        ss += ts;
        tc = -tc * r2 / ((2 * i - 1) * (2 * i));
        cc += tc;
    }
    quad = (int)((int64_t)q & 3);
    if (quad == 0) *s = ss, *c = cc;
    else if (quad == 1) *s = cc, *c = -ss;
    else if (quad == 2) *s = -ss, *c = -cc;
    else *s = -cc, *c = ss;
}

/* ---- tokenizer lookup --------------------------------------------------- */

static int cmp_piece(const void *a, const void *b)
{
    return strcmp(((const AthPiece *)a)->str, ((const AthPiece *)b)->str);
}

static int lookup(const AthTokenizer *t, const char *s)
{
    AthPiece key, *r;
    key.str = s;
    r = bsearch(&key, t->sorted, t->n, sizeof(AthPiece), cmp_piece);
    return r ? r->id : -1;
}

/* ---- loading ----------------------------------------------------------- */

static const uint8_t *take_q4(AthQ4 *t, const uint8_t *p, int rows, int cols, int group)
{
    t->p = p; t->rows = rows; t->cols = cols;
    t->rowbytes = cols / group * 2 + cols / 2;
    return p + (size_t)rows * t->rowbytes;
}

#define ALLOC(dst, n, hot) do { if (!((dst) = alloc((size_t)(n), hot, ctx))) return "out of memory"; } while (0)

static const uint8_t *take_f32(float *dst, const uint8_t *p, int n)
{
    int i;
    for (i = 0; i < n; i++)
        dst[i] = rdf32(p + 4 * i);
    return p + 4 * n;
}

const char *ath_load(AthModel *m, AthTokenizer *t, const uint8_t *buf, size_t size, AthAlloc alloc, void *ctx)
{
    const uint8_t *p, *end = buf + size;
    AthConfig *c = &m->c;
    int i, l, kvh;
    char name[16];

    memset(m, 0, sizeof *m);
    memset(t, 0, sizeof *t);
    if (size < 20 || (memcmp(buf, "ATH1", 4) != 0 && memcmp(buf, "ATH2", 4) != 0)) return "not an ATH1/ATH2 file";
    p = buf + 4;
    c->dim = rd16(p); c->n_layers = rd16(p + 2); c->n_heads = rd16(p + 4); c->n_kv_heads = rd16(p + 6);
    c->hidden = rd16(p + 8); c->vocab = rd16(p + 10); c->ctx = rd16(p + 12); c->group = rd16(p + 14);
    p += 16;
    if (buf[3] == '2') {
        if (size < 40) return "file is truncated";
        c->n_experts = rd16(p); c->top_k = rd16(p + 2);
        m->experts_bytes = rd32(p + 8); m->experts_crc = rd32(p + 12); m->expert_stride = rd32(p + 16);
        p += 20;
        if (c->n_experts < 2 || c->top_k < 1 || c->top_k > c->n_experts || c->top_k > 8) return "unsupported experts";
    }
    if (c->dim % c->n_heads || c->n_heads % c->n_kv_heads || c->dim % c->group ||
        c->hidden % c->group || c->group % 2)
        return "unsupported shape";
    m->hd = c->dim / c->n_heads;
    m->kv_dim = c->n_kv_heads * m->hd;

    /* tokenizer */
    t->dummy_prefix = rd32(p) & 1;
    t->bos = (int32_t)rd32(p + 4);
    t->eos = (int32_t)rd32(p + 8);
    t->max_len = rd32(p + 12);
    p += 16;
    t->n = c->vocab;
    ALLOC(t->vocab, t->n * sizeof(char *), 0);
    ALLOC(t->scores, t->n * sizeof(float), 0);
    ALLOC(t->sorted, t->n * sizeof(AthPiece), 0);
    for (i = 0; i < t->n; i++) {
        int len = p[4];
        if (p + 5 + len > end) return "file is truncated";
        t->scores[i] = rdf32(p);
        ALLOC(t->vocab[i], len + 1, 0);
        memcpy(t->vocab[i], p + 5, len);
        t->sorted[i].str = t->vocab[i];
        t->sorted[i].id = i;
        p += 5 + len;
    }
    p += (4 - (size_t)(p - buf) % 4) % 4;
    qsort(t->sorted, t->n, sizeof(AthPiece), cmp_piece);
    ALLOC(t->buf, 2 * t->max_len + 3, 0);
    for (i = 0; i < 256; i++) {
        snprintf(name, sizeof name, "<0x%02X>", i);
        t->byte_id[i] = lookup(t, name);
    }
    /* SentencePiece gives control/user/byte pieces score 0, above every real
       merge, so they must be fenced off or "<s" + ">" would become <s> */
    ALLOC(t->nomerge, t->n, 0);
    for (i = 0; i < t->n; i++) {
        const char *v = t->vocab[i];
        size_t len = strlen(v);
        t->nomerge[i] = i == t->bos || i == t->eos || !strcmp(v, "<unk>") || !strcmp(v, "<s>") ||
                        !strcmp(v, "</s>") || !strcmp(v, "<pad>") ||
                        (len >= 4 && !strncmp(v, "<|", 2) && !strcmp(v + len - 2, "|>"));
    }
    for (i = 0; i < 256; i++)
        if (t->byte_id[i] >= 0) t->nomerge[t->byte_id[i]] = 1;
    t->id_user = lookup(t, "<|user|>");
    t->id_bot = lookup(t, "<|bot|>");
    t->id_end = lookup(t, "<|end|>");
    t->id_nl = lookup(t, "\n");
    if (t->id_nl >= 0) t->nomerge[t->id_nl] = 1;

    /* weights */
    m->emb8 = p;
    p += (size_t)c->vocab * (4 + c->dim);
    ALLOC(m->layers, c->n_layers * sizeof(AthLayer), 1);
    for (l = 0; l < c->n_layers; l++) {
        AthLayer *L = &m->layers[l];
        if (p + 4 * c->dim > end) return "file is truncated";
        ALLOC(L->att_norm, c->dim * sizeof(float), 1);
        p = take_f32(L->att_norm, p, c->dim);
        p = take_q4(&L->wq, p, c->dim, c->dim, c->group);
        p = take_q4(&L->wk, p, m->kv_dim, c->dim, c->group);
        p = take_q4(&L->wv, p, m->kv_dim, c->dim, c->group);
        p = take_q4(&L->wo, p, c->dim, c->dim, c->group);
        if (p + 4 * c->dim > end) return "file is truncated";
        ALLOC(L->ffn_norm, c->dim * sizeof(float), 1);
        p = take_f32(L->ffn_norm, p, c->dim);
        if (c->n_experts) {
            if (p + 4 * (size_t)c->n_experts * c->dim > end) return "file is truncated";
            ALLOC(L->router, (size_t)c->n_experts * c->dim * sizeof(float), 0);   /* 100 KB in all: not the SRAM pool */
            p = take_f32(L->router, p, c->n_experts * c->dim);
            ALLOC(L->experts, c->n_experts * sizeof(uint8_t *), 1);
        } else {
            p = take_q4(&L->w1, p, c->hidden, c->dim, c->group);
            p = take_q4(&L->w3, p, c->hidden, c->dim, c->group);
            p = take_q4(&L->w2, p, c->dim, c->hidden, c->group);
        }
        if (p > end) return "file is truncated";
    }
    if (p + 4 * c->dim > end) return "file is truncated";
    ALLOC(m->final_norm, c->dim * sizeof(float), 1);
    p = take_f32(m->final_norm, p, c->dim);
    p = take_q4(&m->head, p, c->vocab, c->dim, c->group);
    if (p != end) return "file size does not match its header";

    /* run state */
    {
        int big = c->hidden > c->dim ? c->hidden : c->dim;
        size_t kv = (size_t)c->n_layers * c->ctx;
        ALLOC(m->x, c->dim * sizeof(float), 1);
        ALLOC(m->xb, c->dim * sizeof(float), 1);
        ALLOC(m->xb2, c->dim * sizeof(float), 1);
        ALLOC(m->hb, c->hidden * sizeof(float), 1);
        ALLOC(m->hb2, c->hidden * sizeof(float), 1);
        ALLOC(m->q, c->dim * sizeof(float), 1);
        ALLOC(m->k, m->kv_dim * sizeof(float), 1);
        ALLOC(m->v, m->kv_dim * sizeof(float), 1);
        ALLOC(m->att, c->ctx * sizeof(float), 1);
        ALLOC(m->logits, c->vocab * sizeof(float), 1);
        ALLOC(m->qx, big, 1);
        ALLOC(m->sx, big / c->group * sizeof(float), 1);
        ALLOC(m->kc, kv * m->kv_dim, 0);
        ALLOC(m->vc, kv * m->kv_dim, 0);
        ALLOC(m->ks, kv * c->n_kv_heads * sizeof(float), 0);
        ALLOC(m->vs, kv * c->n_kv_heads * sizeof(float), 0);
        if (c->n_experts) {
            uint32_t want = 2 * (uint32_t)c->hidden * (c->dim / c->group * 2 + c->dim / 2) +
                            (uint32_t)c->dim * (c->hidden / c->group * 2 + c->hidden / 2);
            if (m->expert_stride != want) return "expert stride does not match the shape";
            ALLOC(m->moe_out, c->dim * sizeof(float), 1);
            ALLOC(m->router_logits, c->n_experts * sizeof(float), 1);
            ALLOC(m->expert_hits, (size_t)c->n_layers * c->n_experts * sizeof(uint32_t), 0);
        }
        ALLOC(m->rope_cos, (size_t)c->ctx * (m->hd / 2) * sizeof(float), 0);
        ALLOC(m->rope_sin, (size_t)c->ctx * (m->hd / 2) * sizeof(float), 0);
        for (i = 0; i < c->ctx; i++)        /* double, then float: matches model.py */
            for (kvh = 0; kvh < m->hd / 2; kvh++) {
                /* 1 / 10000^(2k/hd) = e^(-(2k/hd) ln 10000) */
                double f = ath_exp(-(double)(2 * kvh) / m->hd * 9.21034037197618273607), sn, cs;
                ath_sincos(i * f, &sn, &cs);
                m->rope_cos[i * (m->hd / 2) + kvh] = (float)cs;
                m->rope_sin[i * (m->hd / 2) + kvh] = (float)sn;
            }
    }
    return NULL;
}

const char *ath_set_experts(AthModel *m, const uint8_t *experts, size_t size)
{
    int l, e;
    if (!m->c.n_experts) return NULL;
    if (size < (size_t)m->c.n_layers * m->c.n_experts * m->expert_stride) return "the experts block is too short";
    for (l = 0; l < m->c.n_layers; l++)
        for (e = 0; e < m->c.n_experts; e++)
            m->layers[l].experts[e] = experts + ((size_t)l * m->c.n_experts + e) * m->expert_stride;
    return NULL;
}

/* ---- kernels ----------------------------------------------------------- */

static ATH_HOT float round_away(float v) { return v < 0 ? -floorf(-v + 0.5f) : floorf(v + 0.5f); }

/* q = round(x * 127 / amax) per group of n; scales in s */
static ATH_HOT void quant8(int8_t *q, float *s, const float *x, int len, int n)
{
    int g, i;
    for (g = 0; g < len / n; g++) {
        const float *xg = x + g * n;
        float amax = 0.0f, inv;
        for (i = 0; i < n; i++)
            if (fabsf(xg[i]) > amax) amax = fabsf(xg[i]);
        inv = amax > 0.0f ? 127.0f / amax : 0.0f;
        for (i = 0; i < n; i++) {
            float r = round_away(xg[i] * inv);
            q[g * n + i] = (int8_t)(r > 127.0f ? 127 : r < -127.0f ? -127 : r);
        }
        s[g] = amax / 127.0f;
    }
}

/* y[r] = W x for r in [r0, r1), x already in m->qx / m->sx */
ATH_HOT void ath_matvec_rows(const AthModel *m, float *y, const AthQ4 *w, int r0, int r1)
{
    int r, g, j, gs = m->c.group, ng = w->cols / gs;
    for (r = r0; r < r1; r++) {
        const uint8_t *row = w->p + (size_t)r * w->rowbytes, *pk = row + 2 * ng;
        const int8_t *qx = m->qx;
        float acc = 0.0f;
        for (g = 0; g < ng; g++) {
            int32_t isum = 0;
            for (j = 0; j < gs / 2; j++) {
                int b = pk[j];
                int lo = (b & 0x0F) - ((b & 0x08) << 1);   /* sign-extend nibbles */
                int hi = (b >> 4) - ((b & 0x80) >> 3);
                isum += qx[2 * j] * lo + qx[2 * j + 1] * hi;
            }
            acc += (float)isum * (m->sx[g] * half_to_float(rd16(row + 2 * g)));
            pk += gs / 2;
            qx += gs;
        }
        y[r] = acc;
    }
}

static ATH_HOT void matvec(const AthModel *m, float *y, const AthQ4 *w)
{
    if (m->matvec)
        m->matvec(m, y, w, 0, w->rows);
    else
        ath_matvec_rows(m, y, w, 0, w->rows);
}

static ATH_HOT void mv(AthModel *m, float *y, const float *x, const AthQ4 *w)
{
    quant8(m->qx, m->sx, x, w->cols, m->c.group);
    matvec(m, y, w);
}

static ATH_HOT void rmsnorm(float *o, const float *x, const float *g, int n)
{
    float ss = 0.0f;
    int i;
    for (i = 0; i < n; i++)
        ss += x[i] * x[i];
    ss = 1.0f / sqrtf(ss / n + 1e-5f);
    for (i = 0; i < n; i++)
        o[i] = x[i] * ss * g[i];
}

static ATH_HOT void rope(const AthModel *m, float *v, int heads, int pos)
{
    int h, i, half = m->hd / 2;
    const float *c = m->rope_cos + pos * half, *s = m->rope_sin + pos * half;
    for (h = 0; h < heads; h++)
        for (i = 0; i < half; i++) {
            float *p = v + h * m->hd + 2 * i, a = p[0], b = p[1];
            p[0] = a * c[i] - b * s[i];
            p[1] = a * s[i] + b * c[i];
        }
}

static ATH_HOT void softmax(float *x, int n)
{
    float mx = x[0], sum = 0.0f;
    int i;
    for (i = 1; i < n; i++)
        if (x[i] > mx) mx = x[i];
    for (i = 0; i < n; i++)
        sum += (x[i] = ath_expf(x[i] - mx));
    for (i = 0; i < n; i++)
        x[i] /= sum;
}

/* the mixture of experts: m->xb (ffn_norm(x)) -> m->moe_out */
static ATH_HOT void moe_ffn(AthModel *m, const AthLayer *L, int l)
{
    const AthConfig *c = &m->c;
    int D = c->dim, H = c->hidden, E = c->n_experts, K = c->top_k, e, i, r;
    int sel[8];
    float gate[8], mx, sum = 0.0f, *lg = m->router_logits;
    uint32_t rb_d = (uint32_t)(D / c->group * 2 + D / 2);   /* row bytes of w1 / w3 */

    for (e = 0; e < E; e++) {             /* router: f32, in index order */
        const float *w = L->router + (size_t)e * D;
        float s = 0.0f;
        for (i = 0; i < D; i++)
            s += w[i] * m->xb[i];
        lg[e] = s;
    }
    for (r = 0; r < K; r++) {             /* top k: strictly larger wins, so the lower index on a tie */
        int best = -1, k;
        for (e = 0; e < E; e++) {
            int taken = 0;
            for (k = 0; k < r; k++) taken |= sel[k] == e;
            if (!taken && (best < 0 || lg[e] > lg[best])) best = e;
        }
        sel[r] = best;
    }
    mx = lg[sel[0]];
    for (r = 0; r < K; r++) sum += (gate[r] = ath_expf(lg[sel[r]] - mx));
    for (r = 0; r < K; r++) gate[r] /= sum;
    for (i = 0; i < D; i++) m->moe_out[i] = 0.0f;
    for (r = 0; r < K; r++) {
        const uint8_t *p = L->experts[sel[r]];
        AthQ4 w1, w3, w2;
        take_q4(&w1, p, H, D, c->group);
        take_q4(&w3, p + (size_t)H * rb_d, H, D, c->group);
        take_q4(&w2, p + 2 * (size_t)H * rb_d, D, H, c->group);
        if (m->expert_hits) m->expert_hits[l * E + sel[r]]++;
        quant8(m->qx, m->sx, m->xb, D, c->group);   /* again: w2's input replaced it */
        matvec(m, m->hb, &w1);
        matvec(m, m->hb2, &w3);
        for (i = 0; i < H; i++)
            m->hb[i] = m->hb[i] / (1.0f + ath_expf(-m->hb[i])) * m->hb2[i];
        mv(m, m->xb2, m->hb, &w2);
        for (i = 0; i < D; i++)
            m->moe_out[i] += gate[r] * m->xb2[i];
    }
}

ATH_HOT float *ath_forward(AthModel *m, int tok, int pos)
{
    const AthConfig *c = &m->c;
    int l, h, i, t, D = c->dim, hd = m->hd, rep = c->n_heads / c->n_kv_heads;
    const uint8_t *e = m->emb8 + (size_t)tok * (4 + D);
    float es = rdf32(e), inv_sqrt = 1.0f / sqrtf((float)hd);

    for (i = 0; i < D; i++)
        m->x[i] = (int8_t)e[4 + i] * es;

    for (l = 0; l < c->n_layers; l++) {
        const AthLayer *L = &m->layers[l];
        size_t base = ((size_t)l * c->ctx + pos);
        int8_t *kc = m->kc + (size_t)l * c->ctx * m->kv_dim, *vc = m->vc + (size_t)l * c->ctx * m->kv_dim;
        float *ks = m->ks + (size_t)l * c->ctx * c->n_kv_heads, *vs = m->vs + (size_t)l * c->ctx * c->n_kv_heads;

        rmsnorm(m->xb, m->x, L->att_norm, D);
        quant8(m->qx, m->sx, m->xb, D, c->group);   /* one input quantisation for q, k, v */
        matvec(m, m->q, &L->wq);
        matvec(m, m->k, &L->wk);
        matvec(m, m->v, &L->wv);
        rope(m, m->q, c->n_heads, pos);
        rope(m, m->k, c->n_kv_heads, pos);
        quant8(m->kc + base * m->kv_dim, m->ks + base * c->n_kv_heads, m->k, m->kv_dim, hd);
        quant8(m->vc + base * m->kv_dim, m->vs + base * c->n_kv_heads, m->v, m->kv_dim, hd);

        for (h = 0; h < c->n_heads; h++) {
            const float *qh = m->q + h * hd;
            int kh = h / rep;
            float *out = m->xb + h * hd;
            for (t = 0; t <= pos; t++) {
                const int8_t *kr = kc + (size_t)t * m->kv_dim + kh * hd;
                float s = 0.0f;
                for (i = 0; i < hd; i++)
                    s += qh[i] * kr[i];
                m->att[t] = s * ks[t * c->n_kv_heads + kh] * inv_sqrt;
            }
            softmax(m->att, pos + 1);
            for (i = 0; i < hd; i++)
                out[i] = 0.0f;
            for (t = 0; t <= pos; t++) {
                const int8_t *vr = vc + (size_t)t * m->kv_dim + kh * hd;
                float a = m->att[t] * vs[t * c->n_kv_heads + kh];
                for (i = 0; i < hd; i++)
                    out[i] += a * vr[i];
            }
        }
        mv(m, m->xb2, m->xb, &L->wo);
        for (i = 0; i < D; i++)
            m->x[i] += m->xb2[i];

        rmsnorm(m->xb, m->x, L->ffn_norm, D);
        if (!c->n_experts) {
            quant8(m->qx, m->sx, m->xb, D, c->group);
            matvec(m, m->hb, &L->w1);
            matvec(m, m->hb2, &L->w3);
            for (i = 0; i < c->hidden; i++)
                m->hb[i] = m->hb[i] / (1.0f + ath_expf(-m->hb[i])) * m->hb2[i];
            mv(m, m->xb, m->hb, &L->w2);
            for (i = 0; i < D; i++)
                m->x[i] += m->xb[i];
        } else {
            moe_ffn(m, L, l);
            for (i = 0; i < D; i++)
                m->x[i] += m->moe_out[i];
        }
    }
    rmsnorm(m->xb, m->x, m->final_norm, D);
    mv(m, m->logits, m->xb, &m->head);
    return m->logits;
}

/* ---- BPE encode / decode (llama2.c style: start from code points, then
   repeatedly merge the adjacent pair with the best score) ----------------- */

/* One newline-free run: code points (special tokens matched literally),
   byte fallback, then the merges. space: start with the dummy-prefix " " */
static int encode_run(AthTokenizer *t, const char *s, const char *end, int space, int *out, int max)
{
    int n = 0, i;
    char *buf = t->buf;

    if (space && max > 0) {
        int sp = lookup(t, " ");
        out[n++] = sp >= 0 ? sp : t->byte_id[' '];
    }
    while (s < end && n < max) {
        if (s[0] == '<' && s[1] == '|') {
            const char *e = strstr(s + 2, "|>");
            if (e && e + 2 <= end && e - s + 2 <= t->max_len) {
                int len = (int)(e - s) + 2, id;
                memcpy(buf, s, len);
                buf[len] = 0;
                if ((id = lookup(t, buf)) >= 0) {
                    out[n++] = id;
                    s += len;
                    continue;
                }
            }
        }
        {
            int len = 1, id;
            while (s + len < end && (s[len] & 0xC0) == 0x80 && len < 4)   /* one UTF-8 code point */
                len++;
            memcpy(buf, s, len);
            buf[len] = 0;
            if ((id = lookup(t, buf)) >= 0)
                out[n++] = id;
            else
                for (i = 0; i < len && n < max; i++)      /* byte fallback */
                    if (t->byte_id[(uint8_t)s[i]] >= 0)
                        out[n++] = t->byte_id[(uint8_t)s[i]];
            s += len;
        }
    }
    for (;;) {               /* merge the pair whose result scores best, leftmost on ties */
        float best = -1e30f;
        int bi = -1, bid = -1;
        for (i = 0; i + 1 < n; i++) {
            int id;
            size_t la, lb;
            if (t->nomerge[out[i]] || t->nomerge[out[i + 1]])
                continue;
            la = strlen(t->vocab[out[i]]);
            lb = strlen(t->vocab[out[i + 1]]);
            if (la + lb > (size_t)t->max_len)
                continue;
            memcpy(buf, t->vocab[out[i]], la);
            memcpy(buf + la, t->vocab[out[i + 1]], lb + 1);
            id = lookup(t, buf);
            if (id >= 0 && !t->nomerge[id] && t->scores[id] > best) {
                best = t->scores[id]; bi = i; bid = id;
            }
        }
        if (bi < 0) break;
        out[bi] = bid;
        memmove(out + bi + 1, out + bi + 2, (n - bi - 2) * sizeof(int));
        n--;
    }
    return n;
}

/* One segment (a document, a user turn or a bot turn) as SentencePiece
   encodes it: the dummy-prefix space at the very start only (not after a
   newline), "\n" as its own token. prefix = 0 suppresses the space. */
int ath_encode(AthTokenizer *t, const char *text, int prefix, int *out, int max)
{
    int n = 0, space = prefix && t->dummy_prefix;
    const char *s = text;

    if (!*text) return 0;
    for (;;) {
        const char *nl = t->id_nl >= 0 ? strchr(s, '\n') : NULL, *end = nl ? nl : s + strlen(s);
        n += encode_run(t, s, end, space, out + n, max - n);
        space = 0;
        if (!nl || n >= max) break;
        out[n++] = t->id_nl;
        s = nl + 1;
    }
    return n;
}

static int hexval(int ch)
{
    return ch >= '0' && ch <= '9' ? ch - '0' : ch >= 'A' && ch <= 'F' ? ch - 'A' + 10 :
           ch >= 'a' && ch <= 'f' ? ch - 'a' + 10 : -1;
}

int ath_decode(const AthTokenizer *t, int prev, int tok, char *out)
{
    const char *p;
    size_t len;
    out[0] = 0;
    if (tok < 0 || tok >= t->n || tok == t->bos || tok == t->eos || tok == t->id_end ||
        tok == t->id_bot || tok == t->id_user)
        return 0;
    p = t->vocab[tok];
    /* the dummy-prefix space of a segment's first piece is not text */
    if (p[0] == ' ' && t->dummy_prefix &&
        (prev < 0 || prev == t->bos || prev == t->id_bot || prev == t->id_user || prev == t->id_end))
        p++;
    len = strlen(p);
    if (len == 6 && !strncmp(p, "<0x", 3) && p[5] == '>' && hexval(p[3]) >= 0 && hexval(p[4]) >= 0) {
        out[0] = (char)(hexval(p[3]) << 4 | hexval(p[4]));
        out[1] = 0;
        return 1;
    }
    memcpy(out, p, len + 1);
    return (int)len;
}

/* ---- sampling ---------------------------------------------------------- */

static uint32_t rng_u32(uint64_t *s)
{
    *s ^= *s >> 12; *s ^= *s << 25; *s ^= *s >> 27;
    return (uint32_t)((*s * 0x2545F4914F6CDD1DULL) >> 32);
}
static float rng_f32(uint64_t *s) { return (rng_u32(s) >> 8) / 16777216.0f; }

static int cmp_prob(const void *a, const void *b)
{
    float x = ((const AthProb *)a)->p, y = ((const AthProb *)b)->p;
    return x > y ? -1 : x < y;
}

int ath_sample(float *logits, int n, float temp, float top_p, AthProb *probs, uint64_t *rng)
{
    int i, best = 0, k = 0;
    float r, cum = 0.0f, cutoff;
    if (temp <= 0.0f) {
        for (i = 1; i < n; i++)
            if (logits[i] > logits[best]) best = i;
        return best;
    }
    for (i = 0; i < n; i++)
        logits[i] /= temp;
    softmax(logits, n);
    cutoff = (1.0f - top_p) / (n - 1);    /* drop what can't be in the nucleus */
    for (i = 0; i < n; i++)
        if (logits[i] >= cutoff) { probs[k].p = logits[i]; probs[k].i = i; k++; }
    qsort(probs, k, sizeof(AthProb), cmp_prob);
    for (i = 0; i < k; i++) {
        cum += probs[i].p;
        if (cum > top_p) { k = i + 1; break; }
    }
    r = rng_f32(rng) * cum;
    cum = 0.0f;
    for (i = 0; i < k; i++) {
        cum += probs[i].p;
        if (r < cum) return probs[i].i;
    }
    return probs[k - 1].i;
}

/* ---- chat ---------------------------------------------------------------- */

const char *ath_chat_init(AthChat *ch, AthModel *m, AthTokenizer *t, AthAlloc alloc, void *ctx)
{
    int n = m->c.ctx;
    memset(ch, 0, sizeof *ch);
    if (t->id_user < 0 || t->id_bot < 0 || t->id_end < 0)
        return "this tokenizer has no <|user|> <|bot|> <|end|> tokens";
    ch->m = m;
    ch->t = t;
    ALLOC(ch->hist, n * sizeof(int), 0);
    ALLOC(ch->turn_start, n * sizeof(int), 0);
    ALLOC(ch->tmp, n * sizeof(int), 0);
    ALLOC(ch->probs, m->c.vocab * sizeof(AthProb), 0);
    ch->temp = 0.8f;
    ch->top_p = 0.9f;
    ch->rng = 1;
    ath_chat_reset(ch);
    return NULL;
}

void ath_chat_reset(AthChat *ch)
{
    ch->base = ch->t->bos >= 0;
    ch->hist[0] = ch->t->bos;           /* every conversation starts with <s>, kept on drops */
    ch->n_hist = ch->base;
    ch->n_turns = 0;
    ch->pos = 0;
    ch->state = 0;
}

int ath_chat_begin(AthChat *ch, const char *text)
{
    AthTokenizer *t = ch->t;
    int ctx = ch->m->c.ctx, n_new, i;
    char low[1024];

    /* lowercase as Python's str.lower() does for ASCII and Russian Cyrillic (UTF-8):
       А-П D0 90-9F -> D0 B0-BF, Р-Я D0 A0-AF -> D1 80-8F, Ё D0 81 -> D1 91 */
    for (i = 0; text[i] && i < (int)sizeof low - 1; i++) {
        unsigned char c = (unsigned char)text[i], c2 = (unsigned char)text[i + 1];
        if (c == 0xD0 && (c2 == 0x81 || (c2 >= 0x90 && c2 <= 0xAF)) && i < (int)sizeof low - 2) {
            if (c2 == 0x81) low[i] = (char)0xD1, low[i + 1] = (char)0x91;
            else if (c2 < 0xA0) low[i] = (char)0xD0, low[i + 1] = (char)(c2 + 0x20);
            else low[i] = (char)0xD1, low[i + 1] = (char)(c2 - 0x20);
            i++;
        } else low[i] = (char)(c >= 'A' && c <= 'Z' ? c + 32 : c);
    }
    low[i] = 0;
    ch->tmp[0] = t->id_user;            /* <|user|> enc(user) <|end|> <|bot|> */
    n_new = 1 + ath_encode(t, low, 1, ch->tmp + 1, ctx - 3);
    ch->tmp[n_new++] = t->id_end;
    ch->tmp[n_new++] = t->id_bot;
    if (n_new > ctx / 2) return -1;

    /* no room for the new turn and an answer of up to ctx/4 tokens: a fresh conversation.
     * Dropping only the oldest turns meant feeding the rest through the model again, one
     * token a forward pass: on the board (~3 a second) a minute or two with nothing on the
     * screen. The BOS at position 0 is the same in every conversation, and so is its KV
     * cache entry: the new turn is fed from position 1 on. */
    if (ch->n_hist + n_new + ctx / 4 > ctx) {
        ch->n_hist = ch->base;
        ch->n_turns = 0;
        ch->pos = ch->base;
    }
    ch->turn_start[ch->n_turns++] = ch->n_hist;
    memcpy(ch->hist + ch->n_hist, ch->tmp, n_new * sizeof(int));
    ch->n_hist += n_new;
    ch->gen = 0;
    ch->state = 1;
    return 0;
}

static void chat_finish(AthChat *ch)
{
    if (ch->hist[ch->n_hist - 1] != ch->t->id_end && ch->n_hist < ch->m->c.ctx)
        ch->hist[ch->n_hist++] = ch->t->id_end;
    ch->state = 0;
}

int ath_chat_step(AthChat *ch)
{
    AthTokenizer *t = ch->t;
    int tok;
    if (ch->state == 1) {               /* prefill: the turn's tokens, one a call */
        ch->logits = ath_forward(ch->m, ch->hist[ch->pos], ch->pos);
        ch->pos++;
        if (ch->pos >= ch->n_hist) {
            ch->state = 2;
            ch->prev = ch->hist[ch->n_hist - 1];
        }
        return -1;
    }
    if (ch->state != 2) return -2;
    if (ch->pos < ch->n_hist)           /* the token shown last time, not fed yet */
        ch->logits = ath_forward(ch->m, ch->hist[ch->pos], ch->pos), ch->pos++;
    if (ch->n_hist >= ch->m->c.ctx) {
        chat_finish(ch);
        return -2;
    }
    tok = ath_sample(ch->logits, ch->m->c.vocab, ch->temp, ch->top_p, ch->probs, &ch->rng);
    ch->hist[ch->n_hist++] = tok;
    if (tok == t->id_end || tok == t->eos) {
        chat_finish(ch);                /* <|end|> itself is fed at the start of the next turn */
        return -2;
    }
    ch->gen++;
    return tok;
}

void ath_chat_stop(AthChat *ch)
{
    if (ch->state) chat_finish(ch);
}

/* athena_cli.c - desktop runner for ATHENA.BIN on top of athena_core.c.

   Usage
     athena ATHENA.BIN [-p prompt] [-n steps] [-t temp] [-P top_p] [-s seed] [--no-bos]
     athena ATHENA.BIN --chat [-t temp] [-P top_p] [-s seed]
     athena ATHENA.BIN --tokens 1,2,3 --dump-logits out.f32     (golden tests)
     athena ATHENA.BIN --encode < lines                          (tokenizer tests)
   A mixture-of-experts model (ATH2) also takes --experts EXPERTS.BIN.
*/
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#include "athena_core.h"

static void die(const char *m) { fprintf(stderr, "athena: %s\n", m); exit(1); }

static void *xalloc(size_t n, int hot, void *ctx)
{
    (void)hot; (void)ctx;
    return calloc(1, n ? n : 1);
}

static uint8_t *read_file(const char *path, size_t *size)
{
    FILE *fp = fopen(path, "rb");
    uint8_t *buf;
    long n;
    if (!fp) die("cannot open the model file");
    fseek(fp, 0, SEEK_END);
    n = ftell(fp);
    fseek(fp, 0, SEEK_SET);
    if (!(buf = malloc(n ? n : 1))) die("out of memory");
    if (fread(buf, 1, n, fp) != (size_t)n) die("short read");
    fclose(fp);
    *size = (size_t)n;
    return buf;
}

static void print_tok(const AthTokenizer *t, int prev, int tok)
{
    char s[256];
    if (ath_decode(t, prev, tok, s)) fputs(s, stdout);
    fflush(stdout);
}

/* CPU time is wall time for this single-threaded loop, and clock() is C99 */
static double now(void) { return (double)clock() / CLOCKS_PER_SEC; }

static void chat(AthModel *m, AthTokenizer *t, float temp, float top_p, uint64_t seed)
{
    AthChat ch;
    char line[1024];
    const char *err = ath_chat_init(&ch, m, t, xalloc, NULL);
    if (err) die(err);
    ch.temp = temp;
    ch.top_p = top_p;
    ch.rng = seed;
    for (;;) {
        int tok, prev;
        double t0;
        printf("> ");
        fflush(stdout);
        if (!fgets(line, sizeof(line), stdin)) break;
        line[strcspn(line, "\r\n")] = 0;
        if (!line[0]) continue;
        if (ath_chat_begin(&ch, line) < 0) { puts("(too long)"); continue; }
        t0 = now();
        while ((tok = ath_chat_step(&ch)) == -1)
            ;
        prev = ch.prev;
        for (; tok >= 0; tok = ath_chat_step(&ch)) {
            print_tok(t, prev, tok);
            prev = tok;
        }
        printf("\n  [%d tok, %.1f tok/s]\n", ch.gen, ch.gen / (now() - t0 + 1e-9));
    }
}

int main(int argc, char **argv)
{
    AthModel m;
    AthTokenizer t;
    AthProb *probs;
    const char *path, *prompt = "", *tokens = NULL, *dump = NULL, *err, *experts = NULL;
    int steps = 256, bos = 1, chat_mode = 0, encode_mode = 0, i, n, *ids, pos, tok;
    float temp = 0.8f, top_p = 0.9f;
    unsigned long long seed = (unsigned long long)time(NULL);
    uint64_t rng;
    float *logits = NULL;
    double t0;
    uint8_t *buf;
    size_t size;

    if (argc < 2) {
        fprintf(stderr, "usage: athena ATHENA.BIN [-p prompt] [-n steps] [-t temp] [-P top_p] [-s seed]"
                        " [--no-bos] [--chat] [--tokens a,b,c --dump-logits file]\n");
        return 2;
    }
    path = argv[1];
    for (i = 2; i < argc; i++) {
        const char *a = argv[i], *v = i + 1 < argc ? argv[i + 1] : NULL;
        if (!strcmp(a, "--no-bos")) { bos = 0; continue; }
        if (!strcmp(a, "--chat")) { chat_mode = 1; continue; }
        if (!strcmp(a, "--encode")) { encode_mode = 1; continue; }
        if (!v) die("missing option value");
        if (!strcmp(a, "-p")) prompt = v;
        else if (!strcmp(a, "-n")) steps = atoi(v);
        else if (!strcmp(a, "-t")) temp = (float)atof(v);
        else if (!strcmp(a, "-P")) top_p = (float)atof(v);
        else if (!strcmp(a, "-s")) seed = strtoull(v, NULL, 10);
        else if (!strcmp(a, "--tokens")) tokens = v;
        else if (!strcmp(a, "--dump-logits")) dump = v;
        else if (!strcmp(a, "--experts")) experts = v;
        else die("unknown option");
        i++;
    }
    rng = seed ? seed : 1;
    buf = read_file(path, &size);
    if ((err = ath_load(&m, &t, buf, size, xalloc, NULL))) die(err);
    if (m.c.n_experts) {
        size_t esize;
        uint8_t *eb;
        if (!experts) {
            if (!encode_mode) die("a mixture-of-experts model (ATH2) needs --experts EXPERTS.BIN");
        } else {
            eb = read_file(experts, &esize);
            if ((err = ath_set_experts(&m, eb, esize))) die(err);
        }
    }
    probs = xalloc(m.c.vocab * sizeof(AthProb), 0, NULL);
    ids = xalloc(m.c.ctx * sizeof(int), 0, NULL);
    fprintf(stderr, "athena: D %d  L %d  H %d/%d  FFN %d%s  vocab %d  ctx %d  group %d\n",
            m.c.dim, m.c.n_layers, m.c.n_heads, m.c.n_kv_heads, m.c.hidden,
            m.c.n_experts ? " (experts)" : "", m.c.vocab, m.c.ctx, m.c.group);
    if (m.c.n_experts) fprintf(stderr, "athena: %d experts, top %d\n", m.c.n_experts, m.c.top_k);

    if (encode_mode) {                         /* one segment per line, \\n = newline */
        static char line[65536];
        int *big = xalloc(sizeof(line) * sizeof(int), 0, NULL);   /* a segment can outrun ctx */
        while (fgets(line, sizeof(line), stdin)) {
            char *r = line, *w = line;
            line[strcspn(line, "\r\n")] = 0;
            for (; *r; r++, w++) {
                if (r[0] == '\\' && (r[1] == 'n' || r[1] == '\\')) { *w = r[1] == 'n' ? '\n' : '\\'; r++; }
                else *w = *r;
            }
            *w = 0;
            n = ath_encode(&t, line, 1, big, (int)sizeof(line));
            for (i = 0; i < n; i++) printf(i ? ",%d" : "%d", big[i]);
            putchar('\n');
        }
        return 0;
    }
    if (chat_mode) {
        chat(&m, &t, temp, top_p, rng);
        return 0;
    }

    if (tokens) {                              /* golden test: given ids, all logits */
        FILE *fo = NULL;
        const char *s = tokens;
        n = 0;
        while (*s && n < m.c.ctx) {
            char *e;
            ids[n++] = (int)strtol(s, &e, 10);
            s = *e == ',' ? e + 1 : e;
            if (e == s && *e) die("bad --tokens list");
        }
        if (dump && !(fo = fopen(dump, "wb"))) die("cannot write logits");
        t0 = now();
        for (pos = 0; pos < n; pos++) {
            if (ids[pos] < 0 || ids[pos] >= m.c.vocab) die("token id out of range");
            logits = ath_forward(&m, ids[pos], pos);
            if (fo) fwrite(logits, sizeof(float), m.c.vocab, fo);
        }
        if (fo) fclose(fo);
        fprintf(stderr, "athena: %d positions, %.1f tok/s\n", n, n / (now() - t0));
        return 0;
    }

    n = 0;
    if (bos && t.bos >= 0) ids[n++] = t.bos;
    n += ath_encode(&t, prompt, 1, ids + n, m.c.ctx - n);
    if (n == 0) die("empty prompt and no BOS token; give -p");
    if (steps > m.c.ctx) steps = m.c.ctx;
    tok = ids[0];
    if (tok != t.bos) print_tok(&t, -1, tok);
    t0 = now();
    for (pos = 0; pos < steps - 1; pos++) {     /* feed the prompt, then sample */
        int next;
        logits = ath_forward(&m, tok, pos);
        next = pos + 1 < n ? ids[pos + 1] : ath_sample(logits, m.c.vocab, temp, top_p, probs, &rng);
        if (pos + 1 >= n && (next == t.eos || next == t.bos || next == t.id_end)) break;
        print_tok(&t, tok, next);
        tok = next;
    }
    printf("\n");
    fprintf(stderr, "athena: %.1f tok/s\n", pos / (now() - t0));
    return 0;
}

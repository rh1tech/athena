#!/usr/bin/env python3
"""QA eval of a checkpoint on data/sft/eval.jsonl (written by data/gen_qa.py).

  python3 train/eval.py out/sft/ckpt.pt --qat --per-kind 400 --procs 16

Greedy answers, <|user|>q<|end|><|bot|> ... until <|end|>. An answer counts
as right when it contains one of the item's keys as a whole word, ignoring
case. Kinds (see gen_qa.py):
  wording     question worded in a way never trained on
  combo       fact never asked in training, only read as prose
  taught      a trained wording
  procedural  sums, numbers, letters
  unknown     made-up names; right = "I don't know"
--qat scores the int4-weight / int8-activation model, i.e. what ships.
CPU only, one process per core: meant for the server, leaving the Mac's GPU
to training.
"""
import argparse
import json
import os
import random
import re
import sys
from collections import defaultdict
from multiprocessing import Pool

import torch

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from model import from_checkpoint  # noqa: E402

BOS, USER, BOT, END = 1, 4, 5, 6
G = {}


def _init(ckpt, tok, qat, max_new, prefix=False):
    import sentencepiece as spm
    torch.set_num_threads(1)
    m, _ = from_checkpoint(ckpt)
    if qat:
        m.set_qat(True)
    m.eval()
    G.update(m=m, sp=spm.SentencePieceProcessor(model_file=tok), max_new=max_new, prefix=prefix)


@torch.no_grad()
def answers(qs):
    """Greedy answers for a batch. Right-padded: attention is causal, so the
    padding after a sequence's last token never reaches it, and each row
    just reads its logits at its own end. Same result as one at a time."""
    m, sp = G["m"], G["sp"]
    seqs = [[BOS, USER] + sp.encode(q.lower()) + [END, BOT] for q in qs]
    start = [len(s) for s in seqs]
    done = [False] * len(seqs)
    for _ in range(G["max_new"]):
        L = max(len(s) for s in seqs)
        x = torch.tensor([s + [0] * (L - len(s)) for s in seqs])
        logits, _ = m(x)
        for i, s in enumerate(seqs):
            if not done[i]:
                nxt = int(logits[i, len(s) - 1].argmax())
                if nxt == END:
                    done[i] = True
                else:
                    s.append(nxt)
        if all(done):
            break
    return [sp.decode(s[b:]) for s, b in zip(seqs, start)]


def score(batch):
    out = []
    for item, a in zip(batch, answers([it["q"] for it in batch])):
        # --prefix (Russian): a key matches the start of a word, so "Франци" finds "во Франции"
        end = "" if G.get("prefix") else r"(?!\w)"
        ok = any(re.search(r"(?<!\w)" + re.escape(k.lower()) + end, a.lower()) for k in item["keys"])
        out.append({**item, "answer": a, "ok": ok})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("ckpt")
    ap.add_argument("--eval", default="data/sft/eval.jsonl")
    ap.add_argument("--tok", default="tokenizer/athena.model")
    ap.add_argument("--qat", action="store_true")
    ap.add_argument("--per-kind", type=int, default=0, help="sample this many per kind (0 = all)")
    ap.add_argument("--max-new", type=int, default=48)
    ap.add_argument("--procs", type=int, default=os.cpu_count())
    ap.add_argument("--batch", type=int, default=32)
    ap.add_argument("--out", default="", help="write every answer here as JSONL")
    ap.add_argument("--prefix", action="store_true", help="keys match word starts (inflected languages)")
    a = ap.parse_args()
    items = [json.loads(l) for l in open(a.eval)]
    if a.per_kind:
        by = defaultdict(list)
        for it in items:
            by[it["kind"]].append(it)
        rng = random.Random(0)
        items = [x for v in by.values() for x in rng.sample(v, min(a.per_kind, len(v)))]
    G["prefix"] = a.prefix
    with Pool(a.procs, initializer=_init, initargs=(a.ckpt, a.tok, a.qat, a.max_new, a.prefix)) as pool:
        # similar lengths together, so a batch doesn't wait on one long answer
        items.sort(key=lambda it: (it["kind"] == "unknown", len(it["q"])))
        batches = [items[i:i + a.batch] for i in range(0, len(items), a.batch)]
        res = [r for b in pool.imap(score, batches) for r in b]
    kinds, cats = defaultdict(list), defaultdict(list)
    for r in res:
        kinds[r["kind"]].append(r["ok"])
        cats[r["cat"]].append(r["ok"])
    print(f"{a.ckpt}  {'int4 (qat)' if a.qat else 'float'}  {len(res)} questions")
    for k, v in sorted(kinds.items()):
        print(f"  {k:11s} {100*sum(v)/len(v):5.1f}%  ({len(v)})")
    print("  by category:", "  ".join(f"{c} {100*sum(v)/len(v):.0f}%" for c, v in sorted(cats.items())))
    rng = random.Random(1)
    print("  sample wrong answers:")
    for r in rng.sample([r for r in res if not r["ok"]], min(8, sum(not r["ok"] for r in res))):
        print(f"    [{r['kind']}] {r['q']!r} -> {r['answer']!r}  (want {r['keys'][0]!r})")
    if a.out:
        with open(a.out, "w") as f:
            for r in res:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()

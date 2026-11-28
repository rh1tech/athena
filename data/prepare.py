#!/usr/bin/env python3
"""Tokenise the data mix into flat uint16 shards for train/train.py.

  python3 data/prepare.py pretrain --tok tokenizer/athena.model --out data/shards/pretrain
  python3 data/prepare.py sft      --tok tokenizer/athena.model --out data/shards/sft

pretrain: <s> + document, for TinyStories + Simple Wikipedia (--wiki, v2) + encyclopedia (repeated
  --enc-repeat times: it is small next to the stories and carries the
  facts) + a slice of the chat set, so the chat format is not new at SFT.
sft: <s> + <|user|>q<|end|><|bot|>a<|end|> ... per conversation, plus a
  uint8 mask, 1 on the bot's tokens and its closing <|end|>: the model is
  taught to answer, not to imitate the questions.
Files: {train,val}_000.bin (+ _mask.bin for sft), and meta.json.

pretrain with --texts (ATHENA-RU): only the listed documents files
("path:repeat,..."; documents separated by "<|endoftext|>" lines), no stories
or chat unless asked; --val-frac of the documents go to val. Written as they
are encoded: 1.5 B tokens as Python lists would not fit in memory.
"""
import argparse
import json
import os
import random
import sys
from multiprocessing import Pool

import numpy as np
import sentencepiece as spm

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from textnorm import norm, stories  # noqa: E402

BOS, USER, BOT, END = 1, 4, 5, 6
_sp = None


def _init(tok):
    global _sp
    _sp = spm.SentencePieceProcessor(model_file=tok)


def enc_doc(text):
    return [BOS] + _sp.encode(text)


def enc_conv(turns):
    ids, mask = [BOS], [0]
    for u, b in turns:
        q = [USER] + _sp.encode(norm(u).lower()) + [END, BOT]
        r = _sp.encode(norm(b)) + [END]
        ids += q + r
        mask += [0] * len(q) + [1] * len(r)
    return ids, mask


def enc_doc_np(text):
    return np.asarray([BOS] + _sp.encode(text), dtype=np.uint16)


def read_docs(path):
    buf = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.strip() == "<|endoftext|>":
                if buf:
                    yield "".join(buf).strip()
                buf = []
            else:
                buf.append(line)
    if "".join(buf).strip():
        yield "".join(buf).strip()


def pretrain_texts(a, pool, meta):
    """--texts: shuffle documents, encode in parallel, append to the shard files"""
    rng = random.Random(0)
    docs, counts = [], {}
    for spec in a.texts.split(","):
        path, _, rep = spec.partition(":")
        rep = float(rep or 1)
        ds = list(read_docs(path))
        whole, frac = int(rep), rep - int(rep)
        docs += ds * whole + [d for d in ds if rng.random() < frac]
        counts[os.path.basename(path)] = {"docs": len(ds), "repeat": rep}
    rng.shuffle(docs)
    nval = max(1, int(len(docs) * a.val_frac))
    for name, part in (("val", docs[:nval]), ("train", docs[nval:])):
        n = 0
        with open(os.path.join(a.out, f"{name}_000.bin"), "wb") as f:
            for arr in pool.imap(enc_doc_np, part, chunksize=256):
                arr.tofile(f)
                n += len(arr)
        meta[f"{name}_tokens"] = n
        print(f"{name}: {len(part)} docs, {n/1e6:.1f} M tokens", flush=True)
    meta["texts"] = counts


def write(out, name, chunks, masks=None):
    ids = np.fromiter((t for c in chunks for t in c), dtype=np.uint16)
    ids.tofile(os.path.join(out, f"{name}_000.bin"))
    if masks is not None:
        m = np.fromiter((t for c in masks for t in c), dtype=np.uint8)
        assert len(m) == len(ids)
        m.tofile(os.path.join(out, f"{name}_000_mask.bin"))
    return len(ids)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["pretrain", "sft"])
    ap.add_argument("--tok", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--stories", default="data/raw/TinyStoriesV2-GPT4-train.txt")
    ap.add_argument("--stories-val", default="data/raw/TinyStoriesV2-GPT4-valid.txt")
    ap.add_argument("--corpus", default="data/raw/encyclopedia.txt")
    ap.add_argument("--sft", default="data/sft/sft_train.jsonl")
    ap.add_argument("--enc-repeat", type=int, default=4)
    ap.add_argument("--wiki", default="", help="data/gen_wiki.py's wiki.txt (v2), '' for none")
    ap.add_argument("--wiki-repeat", type=int, default=1)
    ap.add_argument("--sft-frac", type=float, default=0.3, help="share of the chat set mixed into pretraining")
    ap.add_argument("--val-frac", type=float, default=0.01)
    ap.add_argument("--texts", default="", help="pretrain on these documents files only: path:repeat,...")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    if a.texts:
        meta = {"mode": a.mode, "tokenizer": os.path.abspath(a.tok)}
        with Pool(os.cpu_count(), initializer=_init, initargs=(a.tok,)) as pool:
            pretrain_texts(a, pool, meta)
        json.dump(meta, open(os.path.join(a.out, "meta.json"), "w"), indent=1)
        print(json.dumps(meta, indent=1))
        return
    rng = random.Random(0)
    convs = [json.loads(l)["turns"] for l in open(a.sft)]
    rng.shuffle(convs)
    nval = max(1, int(len(convs) * a.val_frac))
    meta = {"mode": a.mode, "tokenizer": os.path.abspath(a.tok)}

    with Pool(os.cpu_count(), initializer=_init, initargs=(a.tok,)) as pool:
        if a.mode == "pretrain":
            docs = list(stories(a.stories))
            enc = [norm(d) for d in open(a.corpus).read().split("<|endoftext|>") if d.strip()]
            docs += enc * a.enc_repeat
            wiki = [d.strip() for d in open(a.wiki).read().split("<|endoftext|>") if d.strip()] if a.wiki else []
            docs += wiki * a.wiki_repeat
            rng.shuffle(docs)
            train = pool.map(enc_doc, docs, chunksize=2000)
            chat = pool.map(enc_conv, convs[nval:nval + int(len(convs) * a.sft_frac)], chunksize=2000)
            train += [c[0] for c in chat]
            rng.shuffle(train)
            val = pool.map(enc_doc, list(stories(a.stories_val)), chunksize=2000)
            val += [c[0] for c in pool.map(enc_conv, convs[:nval], chunksize=2000)]
            meta["train_tokens"] = write(a.out, "train", train)
            meta["val_tokens"] = write(a.out, "val", val)
            meta["docs"] = {"stories": len(docs) - len(enc) * a.enc_repeat - len(wiki) * a.wiki_repeat,
                            "encyclopedia": len(enc), "enc_repeat": a.enc_repeat,
                            "wiki": len(wiki), "wiki_repeat": a.wiki_repeat, "chat": len(chat)}
        else:
            tr = pool.map(enc_conv, convs[nval:], chunksize=2000)
            va = pool.map(enc_conv, convs[:nval], chunksize=2000)
            meta["train_tokens"] = write(a.out, "train", [c[0] for c in tr], [c[1] for c in tr])
            meta["val_tokens"] = write(a.out, "val", [c[0] for c in va], [c[1] for c in va])
            meta["conversations"] = len(convs)
    json.dump(meta, open(os.path.join(a.out, "meta.json"), "w"), indent=1)
    print(json.dumps(meta, indent=1))


if __name__ == "__main__":
    main()

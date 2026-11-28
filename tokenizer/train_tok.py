#!/usr/bin/env python3
"""Train the SentencePiece tokenizer on a sample of the final data mix.

  python3 tokenizer/train_tok.py --stories data/raw/TinyStoriesV2-GPT4-train.txt \
      --corpus data/raw/encyclopedia.txt --sft data/sft/sft_train.jsonl --out tokenizer/athena

Fixed ids (the C runner and export.py rely on them):
  0 <unk>  1 <s>  2 </s>  3 <pad>  4 <|user|>  5 <|bot|>  6 <|end|>  7 "\n"
  then 256 byte-fallback pieces <0x00>..<0xFF> (8..263), then learned pieces.
Newline is a symbol of its own so no learned piece spans a line break.
Each text segment (a document, a user turn, a bot turn) is encoded on its
own, with SentencePiece's dummy-prefix space, between the special ids.
Digits are split one per token: sums are learned digit by digit, and a
4096 vocab can't afford a token per number anyway.
"""
import argparse
import json
import os
import random
import sys

import sentencepiece as spm

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data"))
from textnorm import norm, stories  # noqa: E402

SPECIAL = ["<|user|>", "<|bot|>", "<|end|>", "\n"]


def sample_texts(a, rng):
    """--texts (ATHENA-RU): path:fraction,... of documents files, as paragraphs
    (no piece spans a newline anyway; SentencePiece drops lines over 8192 chars)"""
    from prepare import read_docs
    out = []
    for spec in a.texts.split(","):
        path, _, frac = spec.partition(":")
        frac = float(frac or 1)
        for d in read_docs(path):
            if rng.random() < frac:
                out += [p for p in d.split("\n") if p.strip()]
    rng.shuffle(out)
    return out


def sample_lines(a, rng):
    out = []
    for i, s in enumerate(stories(a.stories)):
        if rng.random() < a.story_frac:
            out.append(s)
    for d in open(a.corpus).read().split("<|endoftext|>"):
        if d.strip():
            out.append(d.strip())
    if a.wiki:                          # v2: Simple Wikipedia's words in the pieces too
        for d in open(a.wiki).read().split("<|endoftext|>"):
            if d.strip() and rng.random() < a.wiki_frac:
                out.append(d.strip())
    for line in open(a.sft):
        if rng.random() < a.sft_frac:
            for u, b in json.loads(line)["turns"]:
                out += [u, b]
    rng.shuffle(out)
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--stories")
    ap.add_argument("--corpus")
    ap.add_argument("--sft")
    ap.add_argument("--texts", default="", help="instead: documents files, path:fraction,... (ATHENA-RU)")
    ap.add_argument("--test", default="The capital of Peru is Lima.\nIt is a big city.")
    ap.add_argument("--wiki", default="", help="data/gen_wiki.py's wiki.txt (v2)")
    ap.add_argument("--wiki-frac", type=float, default=0.1)
    ap.add_argument("--out", default="tokenizer/athena")
    ap.add_argument("--vocab", type=int, default=4096)
    ap.add_argument("--story-frac", type=float, default=0.15)
    ap.add_argument("--sft-frac", type=float, default=0.3)
    a = ap.parse_args()
    rng = random.Random(0)
    lines = sample_texts(a, rng) if a.texts else sample_lines(a, rng)
    print(f"training on {len(lines)} lines, {sum(map(len, lines))/1e6:.0f} M chars", flush=True)
    spm.SentencePieceTrainer.train(
        sentence_iterator=iter(lines),
        model_prefix=a.out,
        model_type="bpe",
        vocab_size=a.vocab,
        character_coverage=1.0,
        byte_fallback=True,
        split_digits=True,
        allow_whitespace_only_pieces=True,
        normalization_rule_name="identity",   # textnorm.norm()/norm_ru() already folded it
        remove_extra_whitespaces=False,
        unk_id=0, bos_id=1, eos_id=2, pad_id=3,
        user_defined_symbols=SPECIAL,
        max_sentence_length=8192,
        input_sentence_size=len(lines),
        num_threads=os.cpu_count(),
        train_extremely_large_corpus=False,
    )
    sp = spm.SentencePieceProcessor(model_file=a.out + ".model")
    ids = {p: sp.piece_to_id(p) for p in ["<unk>", "<s>", "</s>", "<pad>"] + SPECIAL}
    assert list(ids.values()) == list(range(8)), ids
    test = a.test.replace("\\n", "\n")
    print(ids)
    print(sp.encode(test.split("\n")[0].lower(), out_type=str), sp.encode(test, out_type=str))
    for name, text in [("story", lines[0]), ("qa", test)]:
        print(f"{name}: {len(text) / len(sp.encode(text)):.2f} chars/token")

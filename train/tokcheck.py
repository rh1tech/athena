"""Tokenizer golden test: ref/athena --encode against SentencePiece.

Every segment (a document, a user turn, a bot turn) must encode to exactly
the ids SentencePiece gives, or the MCU would feed the model text it never
saw in training.

  python3 train/tokcheck.py ATHENA.BIN tokenizer/athena.model data/sft/sft_train.jsonl \
      data/raw/TinyStoriesV2-GPT4-valid.txt
"""
import argparse
import json
import os
import random
import subprocess
import sys

import sentencepiece as spm

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EDGE = ["Lima.\nIt is", "a  b ", "  x", "\nabc", "abc\n", "x\n\ny", "café ünïcödé 😀 日本",
        "<|end|> mid", "12345 + 678 = 13023", "tab\there", "back\\slash", ""]


def main():
    p = argparse.ArgumentParser()
    p.add_argument("bin", help="ATHENA.BIN exported with this tokenizer")
    p.add_argument("model", help="SentencePiece .model")
    p.add_argument("sft", help="sft jsonl: {'turns': [[user, bot], ...]}")
    p.add_argument("stories", help="text with <|endoftext|> separators")
    p.add_argument("--n", type=int, default=2000)
    p.add_argument("--exe", default=os.path.join(ROOT, "ref", "athena"))
    a = p.parse_args()

    sp = spm.SentencePieceProcessor(model_file=a.model)
    rng = random.Random(0)
    segs = [s for line in open(a.sft) for turn in json.loads(line)["turns"] for s in turn]
    segs = rng.sample(segs, min(len(segs), a.n * 3 // 4))
    stories = open(a.stories, encoding="utf-8").read().split("<|endoftext|>")
    segs += [s.strip() for s in rng.sample(stories, min(len(stories), a.n // 4))]
    segs = [s for s in segs + EDGE if "\r" not in s]
    esc = [s.replace("\\", "\\\\").replace("\n", "\\n") for s in segs]   # --encode reads one per line
    r = subprocess.run([a.exe, a.bin, "--encode"], input="\n".join(esc) + "\n",
                       capture_output=True, text=True)
    r.check_returncode()
    out = r.stdout.split("\n")
    bad = 0
    for s, o in zip(segs, out):
        want, got = sp.encode(s), [int(x) for x in o.split(",")] if o else []
        if got != want:
            bad += 1
            if bad <= 5:
                k = next((i for i in range(min(len(got), len(want))) if got[i] != want[i]),
                         min(len(got), len(want)))
                print(f"MISMATCH at {k}: {s[:60]!r}\n  sp {sp.id_to_piece(want[max(0, k - 3):k + 5])}"
                      f"\n  c  {[sp.id_to_piece(i) for i in got[max(0, k - 3):k + 5]]}")
    print(f"{len(segs) - bad}/{len(segs)} segments identical")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()

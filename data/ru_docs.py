#!/usr/bin/env python3
"""The small Russian story sources as documents files for data/prepare.py --texts (ATHENA-RU).

  python3 data/ru_docs.py --tinystories data/raw/ru/TinyStories_valid_russian.json \
      --tales data/raw/ru/stories_ru.jsonl.gz --out data/raw/ru

ts_ru.txt     the translated TinyStories, one story a document
tales_ru.txt  the titled tales from the public-domain children's books
              (books_ru.py stories), title first, Russian authors only
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gen_qa_ru import load_tales, load_tinystories_ru  # noqa: E402

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--tinystories", required=True)
    ap.add_argument("--tales", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    ts = load_tinystories_ru(a.tinystories)
    with open(os.path.join(a.out, "ts_ru.txt"), "w") as f:
        for s in ts:
            f.write(s + "\n<|endoftext|>\n")
    tales = load_tales(a.tales)
    with open(os.path.join(a.out, "tales_ru.txt"), "w") as f:
        for t in tales:
            f.write(f"{t['title'].rstrip('.')}.\n{t['text']}\n<|endoftext|>\n")
    print(f"{len(ts)} TinyStories ({sum(map(len, ts))/1e6:.1f} M chars), {len(tales)} tales "
          f"({sum(len(t['text']) for t in tales)/1e6:.1f} M chars)")

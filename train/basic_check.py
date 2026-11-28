#!/usr/bin/env python3
"""Basic questions, asked the way people type them, through the C runner.

  python3 train/basic_check.py out/ATHENA2RU2.BIN --experts out/EXPERTS_RU2.BIN \
      --qs train/basic_ru.jsonl --temp 0 --temp 0.68 --seeds 3

Each question in a fresh chat (ref/athena --chat), greedy and sampled at the
board's temperatures; a question counts as right when the answer has one of
its keys at the start of a word (Russian inflects: "Франци" finds "во
Франции"). It is the board's view of the model: the same engine, the same
lowercasing, the same sampler, unlike train/eval.py's greedy PyTorch.
"""
import argparse
import json
import os
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def ask(a, q, temp, seed):
    cmd = [a.exe, a.bin, "--chat", "-t", str(temp), "-s", str(seed)] + (["--experts", a.experts] if a.experts else [])
    out = subprocess.run(cmd, input=q + "\n", capture_output=True, text=True, timeout=120).stdout
    m = re.search(r"> (.*?)\n\s*\[\d+ tok", out, re.S)
    return (m.group(1) if m else out).strip()


def ok(answer, keys):
    a = answer.lower()
    # a key of punctuation ("?" for a joke) is plain text; a word key starts a word
    return any((k in a) if not re.search(r"\w", k) else re.search(r"(?<!\w)" + re.escape(k.lower()), a)
               for k in keys)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("bin")
    ap.add_argument("--experts", default="")
    ap.add_argument("--exe", default=os.path.join(ROOT, "ref", "athena"))
    ap.add_argument("--qs", default=os.path.join(ROOT, "train", "basic_ru.jsonl"))
    ap.add_argument("--temp", type=float, action="append")
    ap.add_argument("--seeds", type=int, default=3, help="samples per question at a temperature > 0")
    ap.add_argument("--show", action="store_true", help="every answer, not only the wrong ones")
    a = ap.parse_args()
    items = [json.loads(l) for l in open(a.qs) if l.strip()]
    for temp in a.temp or [0.0]:
        seeds = [1] if temp == 0 else list(range(1, a.seeds + 1))
        jobs = [(it, s) for it in items for s in seeds]
        with ThreadPoolExecutor(os.cpu_count()) as ex:
            res = list(ex.map(lambda j: (j[0], j[1], ask(a, j[0]["q"], temp, j[1])), jobs))
        right = sum(ok(ans, it["keys"]) for it, _, ans in res)
        print(f"temp {temp}: {right}/{len(res)} right ({100 * right / len(res):.0f}%)")
        for it, s, ans in res:
            if a.show or not ok(ans, it["keys"]):
                print(f"  {'ok ' if ok(ans, it['keys']) else 'BAD'} [{s}] {it['q']} -> {ans[:120]}")


if __name__ == "__main__":
    main()

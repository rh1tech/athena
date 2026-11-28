"""Golden test: PyTorch's QAT forward (fp32, CPU) against ref/athena on the
same token sequence. QAT mode emulates every MCU rounding (W4 weights, A8
matvec inputs, int8 KV, int8 embedding lookup), so the two must agree.

Why not "every logit within 1e-3": the A8 and KV quantisers turn an ulp of
summation-order difference into a whole int8 step whenever a value sits on
a rounding boundary, and a flipped KV entry stays in the cache for every
later position. PyTorch fp32 against PyTorch fp64 (same maths, same
roundings) shows the same spread, so that pair is the noise floor:
  1. short independent runs (4 tokens, before flips can pile up) match to
     1e-4 in at least half of 32 cases. About 3,000 roundings per position
     make ~5% of positions flip, so ~80% are exact; a kernel bug gives ~0%;
  2. C vs fp32 stays within 2x the fp32-vs-fp64 floor (max and mean);
  3. top-1 agrees except where the top two logits are closer than the diff;
  4. C is far closer to the QAT model than to the float model (it really
     emulates the quantisation).

  python3 train/golden.py out/smoke/ckpt.pt --bin out/smoke/ATHENA.BIN
  python3 train/golden.py out/smoke2/ckpt.pt --bin A2.BIN --experts EXPERTS.BIN   (ATH2, mixture of experts)
"""
import argparse
import os
import subprocess
import sys
import tempfile

import numpy as np
import torch

from export import export
from model import from_checkpoint

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("ckpt")
    p.add_argument("--bin", default="", help="exported model (exported here if missing)")
    p.add_argument("--tokenizer", default="")
    p.add_argument("--experts", default="", help="ATH2: EXPERTS.BIN (exported here with --bin if missing)")
    p.add_argument("--exe", default=os.path.join(ROOT, "ref", "athena"))
    p.add_argument("--len", type=int, default=128)
    p.add_argument("--shard", default="", help="take the tokens from this uint16 shard")
    p.add_argument("--tol", type=float, default=1e-4, help="exact-prefix tolerance")
    a = p.parse_args()

    model, _ = from_checkpoint(a.ckpt)
    model.set_qat(True)
    model.eval()
    cfg = model.cfg
    n = min(a.len, cfg.max_seq_len)
    if a.shard:
        toks = np.memmap(a.shard, dtype=np.uint16, mode="r")[:n].astype(np.int64)
    else:
        toks = np.random.default_rng(0).integers(0, cfg.vocab_size, n)

    tmp = tempfile.mkdtemp()
    path = a.bin or os.path.join(tmp, "ATHENA.BIN")
    experts = a.experts or (os.path.join(tmp, "EXPERTS.BIN") if cfg.n_experts > 1 else "")
    if not os.path.exists(path) or (experts and not os.path.exists(experts)):
        export(a.ckpt, path, a.tokenizer or None, experts or None)
    xargs = ["--experts", experts] if experts else []
    dump = os.path.join(tmp, "logits.f32")

    def run_c(ids, quiet=False):
        r = subprocess.run([a.exe, path, *xargs, "--tokens", ",".join(map(str, ids)), "--dump-logits", dump],
                           capture_output=True, text=True)
        if not quiet:
            sys.stderr.write(r.stderr)
        r.check_returncode()
        return np.fromfile(dump, dtype=np.float32).reshape(len(ids), cfg.vocab_size)

    c_logits = run_c(toks)
    short_exact = 0
    for i in range(32):
        ids = toks[4 * i:4 * i + 4] if len(toks) >= 128 else np.random.default_rng(i).integers(0, cfg.vocab_size, 4)
        with torch.no_grad():
            ref = model(torch.from_numpy(np.asarray(ids, np.int64))[None])[0][0].numpy()
        short_exact += np.abs(run_c(ids, quiet=True) - ref).max() < a.tol

    x = torch.from_numpy(toks)[None]
    with torch.no_grad():
        pt = model(x)[0][0].float().numpy()
        model.set_qat(False)
        pfp = model(x)[0][0].float().numpy()
        model.set_qat(True)
        m64 = model.double()
        m64.cos, m64.sin = m64.cos.double(), m64.sin.double()
        p64 = m64(x)[0][0].float().numpy()

    diff = np.abs(pt - c_logits)
    floor = np.abs(pt - p64)
    per_pos = diff.max(-1)
    exact = int(np.argmax(per_pos > a.tol)) if (per_pos > a.tol).any() else n
    top = np.sort(pt, -1)
    margin = top[:, -1] - top[:, -2]
    miss = np.nonzero(pt.argmax(-1) != c_logits.argmax(-1))[0]
    bad_miss = [int(i) for i in miss if margin[i] >= 2 * per_pos[i]]
    fp_gap = np.abs(pfp - pt).mean()
    print(f"positions {n}  vocab {cfg.vocab_size}  logit range {pt.min():.2f}..{pt.max():.2f}")
    print(f"exact          {short_exact}/32 short runs within {a.tol:g}; long run exact for {exact} positions")
    print(f"C vs fp32      max {diff.max():.3e}  mean {diff.mean():.3e}")
    print(f"fp64 vs fp32   max {floor.max():.3e}  mean {floor.mean():.3e}   (noise floor)")
    print(f"QAT vs float   mean {fp_gap:.3e}   (what skipping the emulation would cost)")
    print(f"top-1          {n - len(miss)}/{n} agree; {len(miss) - len(bad_miss)} near-ties, {len(bad_miss)} real misses")
    checks = [("short runs exact >= 16/32", short_exact >= 16),
              ("max within 2x floor", diff.max() <= 2 * floor.max() + a.tol),
              ("mean within 2x floor", diff.mean() <= 2 * floor.mean() + a.tol),
              ("top-1 misses only on near-ties", not bad_miss),
              ("closer to QAT than float by 5x", diff.mean() * 5 < fp_gap)]
    for name, ok in checks:
        print(f"  {'ok  ' if ok else 'FAIL'} {name}")
    ok = all(c for _, c in checks)
    print("PASS" if ok else "FAIL")
    sys.exit(0 if ok else 1)

if __name__ == "__main__":
    main()

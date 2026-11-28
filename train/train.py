"""Train / fine-tune Athena. Loop structure follows llama2.c train.py (MIT).

Data: data/shards/<name>/{train,val}_*.bin, flat uint16 token streams.
SFT shards add <shard>_mask.bin (uint8, 1 = this token is a loss target).

  python3 train/train.py --run smoke --preset smoke --data data/shards/pre --max-iters 300
  python3 train/train.py --run athena-pre --data data/shards/pre --max-tokens 1.5e9
  python3 train/train.py --run athena-sft --data data/shards/sft --init-from out/athena-pre/ckpt.pt \
        --lr 3e-4 --max-iters 4000 --qat-from-frac 0.8
  (add --resume to continue a run from out/<run>/ckpt.pt)
"""
import argparse
import glob
import math
import os
import time
from contextlib import nullcontext
from dataclasses import asdict, replace

import numpy as np
import torch

from model import PRESETS, Athena, Config


class Shards:
    """Random windows of ctx+1 tokens, shards picked in proportion to size."""

    def __init__(self, root, split, ctx):
        files = sorted(f for f in glob.glob(os.path.join(root, f"{split}_*.bin"))
                       if not f.endswith("_mask.bin"))
        assert files, f"no {split}_*.bin shards in {root}"
        self.ctx = ctx
        self.toks = [np.memmap(f, dtype=np.uint16, mode="r") for f in files]
        self.masks = [np.memmap(f[:-4] + "_mask.bin", dtype=np.uint8, mode="r")
                      if os.path.exists(f[:-4] + "_mask.bin") else None for f in files]
        sizes = np.array([len(t) - ctx - 1 for t in self.toks], dtype=np.float64)
        assert (sizes > 0).all(), "a shard is shorter than one context window"
        self.p = sizes / sizes.sum()
        self.n_tokens = int(sum(len(t) for t in self.toks))

    def batch(self, B, rng):
        x = np.empty((B, self.ctx), np.int64)
        y = np.empty((B, self.ctx), np.int64)
        for b, s in enumerate(rng.choice(len(self.toks), size=B, p=self.p)):
            o = rng.integers(0, len(self.toks[s]) - self.ctx - 1)
            w = self.toks[s][o:o + self.ctx + 1].astype(np.int64)
            x[b], y[b] = w[:-1], w[1:]
            if self.masks[s] is not None:      # loss only on bot tokens
                y[b][self.masks[s][o + 1:o + self.ctx + 1] == 0] = -1
        return torch.from_numpy(x), torch.from_numpy(y)


def pick_device(name):
    if name != "auto":
        return name
    if torch.backends.mps.is_available():
        return "mps"
    return "cuda" if torch.cuda.is_available() else "cpu"


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--run", required=True, help="output dir name under --out")
    p.add_argument("--out", default="out")
    p.add_argument("--data", required=True, help="shard directory")
    p.add_argument("--preset", default="athena", choices=PRESETS)
    p.add_argument("--ctx", type=int, default=0, help="training window (0 = model max)")
    p.add_argument("--vocab", type=int, default=0, help="override preset vocab size")
    p.add_argument("--batch-size", type=int, default=16, help="micro-batch, sequences")
    p.add_argument("--tokens-per-step", type=int, default=131072)
    p.add_argument("--max-iters", type=int, default=0)
    p.add_argument("--max-tokens", type=float, default=0, help="alternative to --max-iters")
    p.add_argument("--lr", type=float, default=1e-3)
    p.add_argument("--min-lr-frac", type=float, default=0.1)
    p.add_argument("--warmup-iters", type=int, default=200)
    p.add_argument("--weight-decay", type=float, default=0.1)
    p.add_argument("--grad-clip", type=float, default=1.0)
    p.add_argument("--eval-interval", type=int, default=250)
    p.add_argument("--eval-iters", type=int, default=20)
    p.add_argument("--log-interval", type=int, default=10)
    p.add_argument("--ckpt-minutes", type=float, default=60)
    p.add_argument("--qat-from-frac", type=float, default=1.0,
                   help="switch int4/int8 fake-quant on from this fraction of max iters")
    p.add_argument("--init-from", default="", help="checkpoint to take weights from (SFT)")
    p.add_argument("--resume", action="store_true")
    p.add_argument("--device", default="auto")
    # measured on the M2 Pro, athena preset: fp32 b16 21.3k tok/s, fp32 b32 18.7k,
    # bf16 b32 16.5k (MPS autocast costs more than it saves at this size)
    p.add_argument("--dtype", default="auto", choices=["auto", "bf16", "fp32"],
                   help="auto: bf16 on cuda, fp32 on mps/cpu")
    p.add_argument("--seed", type=int, default=1337)
    a = p.parse_args()

    out_dir = os.path.join(a.out, a.run)
    os.makedirs(out_dir, exist_ok=True)
    ckpt_path = os.path.join(out_dir, "ckpt.pt")
    dev = pick_device(a.device)
    if a.dtype == "auto":
        a.dtype = "bf16" if dev == "cuda" else "fp32"
    torch.manual_seed(a.seed)
    rng = np.random.default_rng(a.seed)

    ck = None
    if a.resume:
        ck = torch.load(ckpt_path, map_location="cpu", weights_only=False)
        cfg = Config(**ck["config"])
    elif a.init_from:
        init = torch.load(a.init_from, map_location="cpu", weights_only=False)
        cfg = Config(**init["config"])
    else:
        cfg = PRESETS[a.preset]
        if a.vocab:
            cfg = replace(cfg, vocab_size=a.vocab)
    ctx = a.ctx or cfg.max_seq_len
    assert ctx <= cfg.max_seq_len

    model = Athena(cfg)
    if ck is not None:
        model.load_state_dict(ck["model"])
    elif a.init_from:
        model.load_state_dict(init["model"])
        del init
    model.to(dev)

    train_data, val_data = Shards(a.data, "train", ctx), Shards(a.data, "val", ctx)
    accum = max(1, a.tokens_per_step // (a.batch_size * ctx))
    step_tokens = accum * a.batch_size * ctx
    max_iters = a.max_iters or math.ceil(a.max_tokens / step_tokens)
    assert max_iters > 0, "give --max-iters or --max-tokens"
    qat_iter = int(a.qat_from_frac * max_iters)
    print(f"{dev} {a.dtype}  {model.n_params()/1e6:.2f} M params  train {train_data.n_tokens/1e6:.1f} M tok"
          f"  {step_tokens} tok/step ({a.batch_size}x{ctx}x{accum})  {max_iters} iters"
          f"  QAT from {qat_iter}")

    # weight decay only on matrices: norms gains (1-D) stay free
    params = [p for p in model.parameters() if p.requires_grad]
    groups = [{"params": [p for p in params if p.dim() >= 2], "weight_decay": a.weight_decay},
              {"params": [p for p in params if p.dim() < 2], "weight_decay": 0.0}]
    opt = torch.optim.AdamW(groups, lr=a.lr, betas=(0.9, 0.95), eps=1e-8,
                            fused=dev == "cuda")
    it, best_val = 0, float("inf")
    if ck is not None:
        opt.load_state_dict(ck["optim"])
        it, best_val = ck["iter"], ck["best_val"]
        rng = np.random.default_rng(a.seed + it)   # don't replay the same batches
        del ck

    amp = (torch.autocast(device_type=dev, dtype=torch.bfloat16)
           if a.dtype == "bf16" and dev in ("mps", "cuda") else nullcontext())

    def lr_at(i):
        if i < a.warmup_iters:
            return a.lr * (i + 1) / a.warmup_iters
        t = min(1.0, (i - a.warmup_iters) / max(1, max_iters - a.warmup_iters))
        lo = a.lr * a.min_lr_frac
        return lo + 0.5 * (1 + math.cos(math.pi * t)) * (a.lr - lo)

    @torch.no_grad()
    def evaluate():
        model.eval()
        erng = np.random.default_rng(0)           # same val windows every time
        losses = []
        for _ in range(a.eval_iters):
            x, y = val_data.batch(a.batch_size, erng)
            with amp:
                _, loss = model(x.to(dev), y.to(dev))
            losses.append(loss.item())
        model.train()
        return float(np.mean(losses))

    def save(val):
        torch.save({"model": model.state_dict(), "optim": opt.state_dict(), "iter": it,
                    "best_val": best_val, "val": val, "qat": model.qat,
                    "config": asdict(cfg), "args": vars(a)}, ckpt_path + ".tmp")
        os.replace(ckpt_path + ".tmp", ckpt_path)   # never leave a half-written ckpt

    model.train()
    t_log = t_ckpt = time.time()
    tok_log = 0
    while it < max_iters:
        if it >= qat_iter and not model.qat:
            model.set_qat(True)
            print(f"iter {it}: QAT on (W4 A8, int8 KV, int8 emb lookup)")
        for g in opt.param_groups:
            g["lr"] = lr_at(it)

        if it % a.eval_interval == 0 or it == max_iters - 1:
            val = evaluate()
            best_val = min(best_val, val)
            print(f"iter {it}: val {val:.4f}  (best {best_val:.4f})")
            if it > 0:
                save(val)
                t_ckpt = time.time()

        loss_sum = 0.0
        for _ in range(accum):
            x, y = train_data.batch(a.batch_size, rng)
            with amp:
                _, loss = model(x.to(dev, non_blocking=True), y.to(dev, non_blocking=True))
            (loss / accum).backward()
            loss_sum += loss.item() / accum
        gn = torch.nn.utils.clip_grad_norm_(model.parameters(), a.grad_clip)
        opt.step()
        opt.zero_grad(set_to_none=True)
        it += 1
        tok_log += step_tokens

        if it % a.log_interval == 0:
            dt = time.time() - t_log
            print(f"iter {it}: loss {loss_sum:.4f}  lr {lr_at(it):.2e}  gnorm {gn:.2f}"
                  f"  {tok_log/dt:,.0f} tok/s")
            t_log, tok_log = time.time(), 0
        if time.time() - t_ckpt > a.ckpt_minutes * 60:
            save(float("nan"))
            t_ckpt = time.time()

    val = evaluate()
    best_val = min(best_val, val)
    save(val)
    print(f"done: iter {it}  val {val:.4f}  -> {ckpt_path}")


if __name__ == "__main__":
    main()

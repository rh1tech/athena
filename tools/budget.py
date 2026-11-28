#!/usr/bin/env python3
"""Size / speed budget for an Athena config on RP2350 + QSPI flash/PSRAM.

Decoding is memory-bound: every token streams the weights it uses once over
the shared QMI bus, plus the KV cache of the current context.

  python3 tools/budget.py                              # v1: dense 7 M
  python3 tools/budget.py --dim 320 --layers 10 --heads 10 --experts 8 --topk 2 --hidden 416
                                                       # v2: mixture of experts

Bandwidths are the FRANK Next's, measured (firmware `bw`): PSRAM 66 MB/s,
flash 53 MB/s, one bus; the streamed matvec reaches ~93 % of it. With
experts, the dense part, the KV cache and as many experts as fit go to the
8 MB PSRAM, the other experts to flash after the firmware.
"""
import argparse

PSRAM = 8 << 20
FLASH_FREE = (16 << 20) - (1 << 20)     # experts from 1 MB in (the firmware is ~0.2 MB)
RUNTIME = 600 << 10                      # tokenizer, RoPE tables, chat buffers, slack


def budget(a):
    hd = a.dim // a.heads
    kv_dim = a.kv_heads * hd
    attn = a.dim * a.dim * 2 + a.dim * kv_dim * 2          # wq, wo, wk, wv
    ffn1 = a.dim * a.hidden * 3                             # one SwiGLU (an expert)
    e = max(a.experts, 1)
    router = a.dim * e if a.experts > 1 else 0
    emb = a.vocab * a.dim                                   # tied with the output head
    norms = a.dim * 2
    total = a.layers * (attn + ffn1 * e + router + norms) + emb + a.dim
    active = a.layers * (attn + ffn1 * (a.topk if a.experts > 1 else 1) + router) + emb

    def q(n):                                               # int4 + f16 scale per group
        return n * a.wbits / 8 + n / a.group * 2

    dense_bytes = q(a.layers * attn + emb) + a.vocab * (a.dim + 4) + 4 * (a.layers * (router + norms) + a.dim)
    expert_bytes = q(ffn1)                                  # one expert, all three matrices
    all_experts = expert_bytes * e * a.layers
    kv = a.layers * a.ctx * 2 * kv_dim + a.layers * a.ctx * 2 * a.kv_heads * 4
    psram_left = PSRAM - dense_bytes - kv - RUNTIME
    in_psram = min(all_experts, max(0, psram_left))
    in_flash = all_experts - in_psram
    frac_flash = in_flash / all_experts if all_experts else 0

    read_dense = q(a.layers * attn + emb) + 4 * a.layers * router
    read_exp = expert_bytes * a.layers * (a.topk if a.experts > 1 else 1)
    psram_bw, flash_bw, eff = a.psram_bw * 1e6 * 0.93, a.flash_bw * 1e6 * 0.93, 1.0
    t_short = read_dense / psram_bw + read_exp * (1 - frac_flash) / psram_bw + read_exp * frac_flash / flash_bw
    t_full = t_short + kv / psram_bw

    print(f"config      D {a.dim}  L {a.layers}  H {a.heads}/{a.kv_heads}kv (hd {hd})  FFN {a.hidden}"
          f"{f' x {e} experts, top {a.topk}' if a.experts > 1 else ''}  vocab {a.vocab}  ctx {a.ctx}")
    print(f"params      {total/1e6:.2f} M total, {active/1e6:.2f} M active per token")
    print(f"stored      dense {dense_bytes/1e6:.2f} MB + experts {all_experts/1e6:.2f} MB  "
          f"(PSRAM {in_psram/1e6:.2f} MB, flash {in_flash/1e6:.2f} MB of {FLASH_FREE/1e6:.1f})")
    print(f"PSRAM       dense + KV {kv/1e3:.0f} KB + runtime + experts = "
          f"{(dense_bytes + kv + RUNTIME + in_psram)/1e6:.2f} of {PSRAM/1e6:.2f} MB")
    print(f"read/token  {(read_dense + read_exp)/1e6:.2f} MB (+ KV up to {kv/1e3:.0f} KB)")
    print(f"speed       {1/t_short:.1f} tok/s (short context) .. {1/t_full:.1f} tok/s (full)")
    ok = in_flash <= FLASH_FREE and dense_bytes + kv + RUNTIME <= PSRAM
    print("fits" if ok else "DOES NOT FIT")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--dim", type=int, default=256)
    p.add_argument("--layers", type=int, default=8)
    p.add_argument("--heads", type=int, default=8)
    p.add_argument("--kv-heads", type=int, default=2)
    p.add_argument("--hidden", type=int, default=768, help="FFN hidden size (of one expert)")
    p.add_argument("--experts", type=int, default=1)
    p.add_argument("--topk", type=int, default=2)
    p.add_argument("--vocab", type=int, default=4096)
    p.add_argument("--ctx", type=int, default=512)
    p.add_argument("--group", type=int, default=32)
    p.add_argument("--wbits", type=int, default=4)
    p.add_argument("--psram-bw", type=float, default=66.0, help="MB/s, measured")
    p.add_argument("--flash-bw", type=float, default=53.0, help="MB/s, measured")
    budget(p.parse_args())

"""Quantisers shared by QAT (fake-quant), export and the golden test.

Weights:      int4 symmetric, one fp16 scale per group of 32 inputs (W4).
Activations:  int8 symmetric, one fp32 scale per group of 32 (A8), made at
              run time by the MCU before every matvec, so the kernel is an
              integer dot product per group (SMLAD-friendly).
KV cache:     int8, one fp32 scale per (position, kv head).
Emb lookup:   int8, one fp32 scale per row (a second copy of the tied table;
              the int4 copy is the output head).

Every rounding here is written the way ref/athena.c does it (multiply by
the inverse, round half away from zero), so PyTorch and C agree bit for bit
on identical inputs.
"""
import torch

GROUP = 32


def round_away(x):
    # C roundf(); torch.round() rounds half to even and would disagree on ties
    return torch.sign(x) * torch.floor(x.abs() + 0.5)


def quant_w4(w, group=GROUP):
    """w (rows, cols) -> q (rows, ng, group) in [-8, 7], s (rows, ng) fp16-exact."""
    rows, cols = w.shape
    g = w.detach().float().reshape(rows, cols // group, group)
    s = (g.abs().amax(-1) / 7).half().float()
    inv = torch.where(s > 0, 1.0 / s, torch.zeros_like(s))
    q = round_away(g * inv[..., None]).clamp(-8, 7)
    return q, s


def quant_a8(x, group):
    """x (..., n) -> q (..., n/group, group) in [-127, 127], s (..., n/group) fp32."""
    g = x.float().reshape(*x.shape[:-1], x.shape[-1] // group, group)
    amax = g.abs().amax(-1)
    inv = torch.where(amax > 0, 127.0 / amax, torch.zeros_like(amax))
    q = round_away(g * inv[..., None]).clamp(-127, 127)
    return q, amax / 127


def fake_w4(w, group=GROUP):
    q, s = quant_w4(w, group)
    deq = (q * s[..., None]).reshape(w.shape).to(w.dtype)
    return w + (deq - w).detach()          # straight-through estimator


def fake_a8(x, group=GROUP):
    q, s = quant_a8(x, group)
    deq = (q * s[..., None]).reshape(x.shape).to(x.dtype)
    return x + (deq - x).detach()

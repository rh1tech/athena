"""Athena: a Llama-style decoder small enough to stream from QSPI on RP2350.

Structure follows Karpathy's llama2.c model.py (MIT, github.com/karpathy/llama2.c):
RMSNorm, RoPE (interleaved pairs), GQA, SwiGLU, no biases, tied embeddings.
Added here: QAT that emulates the MCU exactly (W4 weights, A8 activations,
int8 KV cache, int8 embedding lookup), see quant.py; and (v2) a mixture of
experts FFN: n_experts SwiGLUs, top_k of them per token, so the model stores
far more than it reads per token (the board's flash holds the experts).
"""
import math
from dataclasses import dataclass, asdict

import torch
import torch.nn as nn
import torch.nn.functional as F

from quant import GROUP, fake_a8, fake_w4


@dataclass
class Config:
    dim: int = 256
    n_layers: int = 8
    n_heads: int = 8
    n_kv_heads: int = 2
    hidden_dim: int = 768
    vocab_size: int = 4096
    max_seq_len: int = 512
    norm_eps: float = 1e-5
    rope_theta: float = 10000.0
    group: int = GROUP
    n_experts: int = 1          # 1: a dense FFN (v1)
    top_k: int = 2
    aux_coef: float = 0.01      # Switch load balancing
    z_coef: float = 1e-3        # router z-loss


PRESETS = {
    "smoke": Config(dim=128, n_layers=4, n_heads=4, n_kv_heads=2, hidden_dim=384),
    "athena": Config(),
    # v2: 33.3 M stored, 11.2 M read per token (tools/budget.py: 8.6 tok/s on FRANK Next).
    # hidden 384: 12 groups of 32, so every int4 row is 4-byte aligned for the board's DMA and SMLAD
    "athena2": Config(dim=320, n_layers=10, n_heads=10, n_kv_heads=2, hidden_dim=384, n_experts=8, top_k=2),
    "smoke2": Config(dim=128, n_layers=4, n_heads=4, n_kv_heads=2, hidden_dim=192, n_experts=8, top_k=2),
}


class QLinear(nn.Linear):
    """nn.Linear that, in QAT mode, sees what the MCU kernel sees: int8 input
    groups times int4 weight groups."""
    qat = False

    def __init__(self, n_in, n_out, group):
        super().__init__(n_in, n_out, bias=False)
        self.group = group

    def forward(self, x):
        if not self.qat:
            return F.linear(x, self.weight)
        return F.linear(fake_a8(x, self.group), fake_w4(self.weight, self.group))


class RMSNorm(nn.Module):
    def __init__(self, dim, eps):
        super().__init__()
        self.eps = eps
        self.weight = nn.Parameter(torch.ones(dim))

    def forward(self, x):
        xf = x.float()
        xf = xf * torch.rsqrt(xf.pow(2).mean(-1, keepdim=True) + self.eps)
        return (xf * self.weight.float()).type_as(x)


def rope_tables(head_dim, seq_len, theta):
    # float64 then cast, as ref/athena.c does, so both sides get the same floats
    i = torch.arange(0, head_dim, 2, dtype=torch.float64)
    freqs = 1.0 / theta ** (i / head_dim)
    ang = torch.outer(torch.arange(seq_len, dtype=torch.float64), freqs)
    return ang.cos().float(), ang.sin().float()


def rope(x, cos, sin):
    # x (B, T, heads, hd); rotates pairs (2i, 2i+1)
    T = x.shape[1]
    xr = x.float().reshape(*x.shape[:-1], -1, 2)
    a, b = xr[..., 0], xr[..., 1]
    c, s = cos[:T][None, :, None, :], sin[:T][None, :, None, :]
    return torch.stack([a * c - b * s, a * s + b * c], -1).flatten(-2).type_as(x)


class Attention(nn.Module):
    qat = False

    def __init__(self, cfg):
        super().__init__()
        self.h, self.kvh = cfg.n_heads, cfg.n_kv_heads
        self.hd = cfg.dim // cfg.n_heads
        g = cfg.group
        self.wq = QLinear(cfg.dim, self.h * self.hd, g)
        self.wk = QLinear(cfg.dim, self.kvh * self.hd, g)
        self.wv = QLinear(cfg.dim, self.kvh * self.hd, g)
        self.wo = QLinear(self.h * self.hd, cfg.dim, g)

    def forward(self, x, cos, sin):
        B, T, _ = x.shape
        q = self.wq(x).view(B, T, self.h, self.hd)
        k = self.wk(x).view(B, T, self.kvh, self.hd)
        v = self.wv(x).view(B, T, self.kvh, self.hd)
        q, k = rope(q, cos, sin), rope(k, cos, sin)
        if self.qat:                       # int8 KV cache, one scale per (pos, kv head)
            k, v = fake_a8(k, self.hd), fake_a8(v, self.hd)
        rep = self.h // self.kvh           # query head h reads kv head h // rep
        k = k.repeat_interleave(rep, dim=2)
        v = v.repeat_interleave(rep, dim=2)
        y = F.scaled_dot_product_attention(q.transpose(1, 2), k.transpose(1, 2),
                                           v.transpose(1, 2), is_causal=True)
        return self.wo(y.transpose(1, 2).reshape(B, T, -1))


class FeedForward(nn.Module):
    def __init__(self, cfg):
        super().__init__()
        self.w1 = QLinear(cfg.dim, cfg.hidden_dim, cfg.group)
        self.w3 = QLinear(cfg.dim, cfg.hidden_dim, cfg.group)
        self.w2 = QLinear(cfg.hidden_dim, cfg.dim, cfg.group)

    def forward(self, x):
        return self.w2(F.silu(self.w1(x)) * self.w3(x))


class MoEFeedForward(nn.Module):
    """n_experts SwiGLUs; a float router picks top_k per token, their outputs
    weighted by the softmax of the top_k router logits. The C engine
    (ref/athena_core.c) routes each token the same way: highest logits, the
    lower index first on a tie.

    Training routes with a fixed capacity per expert (Switch Transformer):
    each expert takes the cap_factor x fair-share tokens with the highest
    gates among those that chose it, so every shape is static and the 8
    experts run as one batched matmul (dynamic per-expert token counts made
    MPS compile a kernel per shape: 1.6 K tok/s, memory growing until it ran
    out). Tokens past an expert's capacity skip it (the residual carries
    them); the balance loss keeps that rare. Out of training the capacity is
    every token: exactly per-token top-k, as on the board."""

    cap_factor = 1.25

    def __init__(self, cfg):
        super().__init__()
        self.k, self.n_e, self.group = cfg.top_k, cfg.n_experts, cfg.group
        D, H, E = cfg.dim, cfg.hidden_dim, cfg.n_experts
        self.router = nn.Linear(D, E, bias=False)
        self.w1 = nn.Parameter(torch.randn(E, H, D) * 0.02)
        self.w3 = nn.Parameter(torch.randn(E, H, D) * 0.02)
        self.w2 = nn.Parameter(torch.randn(E, D, H) * 0.02 / math.sqrt(2 * cfg.n_layers))
        self.qat = False
        self.aux = None

    def _w(self, w):
        if not self.qat:
            return w
        E, R, C = w.shape
        return fake_w4(w.reshape(E * R, C), self.group).reshape(E, R, C)

    def _a(self, x):
        return fake_a8(x, self.group) if self.qat else x

    def forward(self, x):
        shape = x.shape
        xf = x.reshape(-1, shape[-1])
        N, E = xf.shape[0], self.n_e
        rw = self.router.weight            # f32 (f64 in golden.py's noise-floor run)
        logits = self.router(xf.to(rw.dtype if rw.dtype == torch.float64 else torch.float32))
        top, idx = logits.topk(self.k, dim=-1)
        gates = F.softmax(top, dim=-1)
        score = torch.full((N, E), -1.0, device=x.device, dtype=gates.dtype).scatter(1, idx, gates)   # -1: not chosen
        C = min(N, math.ceil(N * self.k / E * self.cap_factor)) if self.training else N
        sel, tok = score.t().topk(C, dim=1)                       # (E, C) gates and token ids
        w_sel = sel.clamp(min=0).to(x.dtype)                      # 0 for slots no token fills
        xe = self._a(xf[tok])                                     # (E, C, D)
        h = F.silu(torch.bmm(xe, self._w(self.w1).transpose(1, 2))) * torch.bmm(xe, self._w(self.w3).transpose(1, 2))
        y = torch.bmm(self._a(h), self._w(self.w2).transpose(1, 2)) * w_sel[..., None]
        out = torch.zeros_like(xf).index_add_(0, tok.reshape(-1), y.reshape(-1, shape[-1]))
        if self.training:
            probs = F.softmax(logits, dim=-1)
            frac = torch.zeros(E, device=x.device).index_add_(
                0, idx.reshape(-1), torch.ones(idx.numel(), device=x.device)) / idx.numel()
            self.aux = (E * (frac * probs.mean(0)).sum(), torch.logsumexp(logits, dim=-1).pow(2).mean())
        return out.reshape(shape)


class Block(nn.Module):
    def __init__(self, cfg):
        super().__init__()
        self.attention_norm = RMSNorm(cfg.dim, cfg.norm_eps)
        self.attention = Attention(cfg)
        self.ffn_norm = RMSNorm(cfg.dim, cfg.norm_eps)
        self.feed_forward = MoEFeedForward(cfg) if cfg.n_experts > 1 else FeedForward(cfg)

    def forward(self, x, cos, sin):
        x = x + self.attention(self.attention_norm(x), cos, sin)
        return x + self.feed_forward(self.ffn_norm(x))


class Athena(nn.Module):
    def __init__(self, cfg: Config):
        super().__init__()
        assert cfg.dim % cfg.n_heads == 0 and cfg.n_heads % cfg.n_kv_heads == 0
        assert cfg.dim % cfg.group == 0 and cfg.hidden_dim % cfg.group == 0
        if cfg.n_experts > 1:   # an even group count: every int4 row 4-byte aligned (the board's DMA, SMLAD)
            assert (cfg.dim // cfg.group) % 2 == 0 and (cfg.hidden_dim // cfg.group) % 2 == 0
        self.cfg = cfg
        self.qat = False
        self.tok_embeddings = nn.Embedding(cfg.vocab_size, cfg.dim)
        self.layers = nn.ModuleList(Block(cfg) for _ in range(cfg.n_layers))
        self.norm = RMSNorm(cfg.dim, cfg.norm_eps)
        self.output = QLinear(cfg.dim, cfg.vocab_size, cfg.group)
        self.output.weight = self.tok_embeddings.weight      # tied
        cos, sin = rope_tables(cfg.dim // cfg.n_heads, cfg.max_seq_len, cfg.rope_theta)
        self.register_buffer("cos", cos, persistent=False)
        self.register_buffer("sin", sin, persistent=False)

        self.apply(self._init)
        for n, p in self.named_parameters():              # GPT-2 scaled residual init
            if n.endswith("w2.weight") or n.endswith("wo.weight"):
                nn.init.normal_(p, 0.0, 0.02 / math.sqrt(2 * cfg.n_layers))

    @staticmethod
    def _init(m):
        if isinstance(m, (nn.Linear, nn.Embedding)):
            nn.init.normal_(m.weight, 0.0, 0.02)

    def set_qat(self, on=True):
        self.qat = on
        for m in self.modules():
            if isinstance(m, (QLinear, Attention, MoEFeedForward)):
                m.qat = on

    def n_params(self):
        return sum(p.numel() for p in self.parameters())

    def forward(self, tokens, targets=None):
        w = self.tok_embeddings.weight
        if self.qat:                                       # the int8 lookup copy
            w = fake_a8(w, w.shape[1])
        x = F.embedding(tokens, w)
        for layer in self.layers:
            x = layer(x, self.cos, self.sin)
        logits = self.output(self.norm(x))
        loss = None
        if targets is not None:
            loss = F.cross_entropy(logits.float().view(-1, logits.size(-1)),
                                   targets.view(-1), ignore_index=-1)
            if self.training and self.cfg.n_experts > 1:   # the router's own losses, training only
                for layer in self.layers:
                    bal, z = layer.feed_forward.aux
                    loss = loss + self.cfg.aux_coef * bal + self.cfg.z_coef * z
        return logits, loss

    def n_active_params(self):
        """parameters read per token: one tied table, top_k of the experts"""
        n = self.n_params()
        if self.cfg.n_experts > 1:
            per = 3 * self.cfg.dim * self.cfg.hidden_dim
            n -= self.cfg.n_layers * per * (self.cfg.n_experts - self.cfg.top_k)
        return n


def from_checkpoint(path, device="cpu"):
    ck = torch.load(path, map_location=device, weights_only=False)
    m = Athena(Config(**ck["config"]))
    m.load_state_dict(ck["model"])
    return m, ck


if __name__ == "__main__":
    for name, cfg in PRESETS.items():
        m = Athena(cfg)
        print(f"{name:8s} {m.n_params()/1e6:.2f} M params ({m.n_active_params()/1e6:.2f} M active)  {asdict(cfg)}")

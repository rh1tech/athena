"""Export a checkpoint to ATHENA.BIN for ref/athena and the RP2350.

  python3 train/export.py out/athena-sft/ckpt.pt ATHENA.BIN --tokenizer tokenizer/athena.model
  python3 train/export.py out/sft2v/ckpt.pt ATHENA2.BIN --experts EXPERTS.BIN --tokenizer tokenizer/athena2.model

ATHENA.BIN, version 1. Little-endian; every section starts 4-byte aligned.

  header (20 bytes)
    char[4]  "ATH1"
    u16      dim, n_layers, n_heads, n_kv_heads, hidden_dim, vocab, ctx, group

  tokenizer
    u32      flags           bit 0: add a dummy-prefix space before encoding
    i32      bos_id, eos_id  (-1 = none)
    u32      max_piece_len
    vocab x  { f32 score, u8 len, u8 bytes[len] }   SentencePiece "▁" stored as " ";
                                                    byte pieces stay "<0xNN>"
    u8       0 pad to a multiple of 4

  emb8      vocab x { f32 scale, i8 q[dim] }      input lookup: x = q * scale

  per layer l = 0 .. n_layers-1
    f32      attention_norm[dim]
    Q4       wq (dim x dim), wk (kv_dim x dim), wv (kv_dim x dim), wo (dim x dim)
    f32      ffn_norm[dim]
    Q4       w1 (hidden x dim), w3 (hidden x dim), w2 (dim x hidden)

  f32       final_norm[dim]
  Q4        head (vocab x dim)                    the tied embedding, int4
  (end of file)

  Q4 table, rows x cols, ng = cols / group, stored row by row so the kernel
  streams one row at a time:
    row = { f16 scale[ng], u8 packed[cols / 2] }  18 bytes per group of 32
    packed byte j holds col 2j in the low nibble and col 2j+1 in the high
    nibble, two's complement int4 in [-8, 7]; w = q * scale[col / group].

ATHENA.BIN version 2 (ATH2): a mixture-of-experts model (train/model.py
MoEFeedForward), in two files: the dense part (PSRAM on the board) and the
experts (EXPERTS.BIN: the board's flash, and PSRAM as far as it goes).

  header (40 bytes)
    char[4]  "ATH2"
    u16      dim, n_layers, n_heads, n_kv_heads, hidden_dim, vocab, ctx, group
    u16      n_experts, top_k, 0, 0
    u32      experts_bytes   EXPERTS.BIN's size (padded to 4096)
    u32      experts_crc32   of all of EXPERTS.BIN (zlib's crc32)
    u32      expert_stride   bytes of one expert: its w1, w3, w2 tables
  tokenizer, emb8                                  as ATH1
  per layer l = 0 .. n_layers-1
    f32      attention_norm[dim]
    Q4       wq, wk, wv, wo                        as ATH1
    f32      ffn_norm[dim]
    f32      router[n_experts][dim]                logits = router . ffn_norm(x)
  f32 final_norm[dim]; Q4 head                     as ATH1

  EXPERTS.BIN: layer-major, then expert-major; expert (l, e) at
  (l * n_experts + e) * expert_stride:
    Q4 w1 (hidden x dim), Q4 w3 (hidden x dim), Q4 w2 (dim x hidden)
  then 0 bytes to a multiple of 4096 (flash sectors).
  Routing: the top_k largest router logits (the lower index first on a
  tie), gates = softmax over those k, FFN = sum of gate * SwiGLU_e, in rank
  order.

The kernel quantises its input vector to int8 per group (scale amax / 127,
q = round_half_away(x * (127 / amax))), so a row is
sum_g (sum_i qx_i * qw_i) * sx_g * sw_g. train/quant.py has the same maths.
"""
import argparse
import struct
import sys
import zlib

import numpy as np
import torch

from model import from_checkpoint
from quant import quant_a8, quant_w4

MAGIC = b"ATH1"
MAGIC2 = b"ATH2"


def q4_bytes(w, group):
    q, s = quant_w4(w, group)                     # (rows, ng, group), (rows, ng)
    q = q.to(torch.int8).numpy().reshape(w.shape[0], -1)
    nib = (q & 0x0F).astype(np.uint8)
    packed = nib[:, 0::2] | (nib[:, 1::2] << 4)
    scales = s.numpy().astype(np.float16).view(np.uint8).reshape(w.shape[0], -1)
    return np.concatenate([scales, packed], axis=1).tobytes()


def emb8_bytes(w):
    q, s = quant_a8(w, w.shape[1])                # one group = one whole row
    q = q.reshape(w.shape).to(torch.int8).numpy()
    s = s.reshape(-1, 1).numpy().astype(np.float32).view(np.uint8)
    return np.concatenate([s, q.view(np.uint8)], axis=1).tobytes()


def f32_bytes(t):
    return t.detach().float().numpy().astype("<f4").tobytes()


def tokenizer_bytes(path, vocab):
    if path:
        import sentencepiece as spm
        sp = spm.SentencePieceProcessor(model_file=path)
        assert sp.get_piece_size() == vocab, f"tokenizer has {sp.get_piece_size()} pieces, model {vocab}"
        pieces = [sp.id_to_piece(i).replace("▁", " ").encode() for i in range(vocab)]
        scores = [sp.get_score(i) for i in range(vocab)]
        # SentencePiece's dummy prefix shows up as a leading "▁" on the first piece
        flags = 1 if sp.encode("a", out_type=str)[0].startswith("▁") else 0
        bos, eos = sp.bos_id(), sp.eos_id()
    else:  # stub: bytes for 0..255, names for the rest; enough for golden tests
        pieces = [f"<0x{i:02X}>".encode() if i < 256 else f"<t{i}>".encode() for i in range(vocab)]
        scores, flags, bos, eos = [0.0] * vocab, 0, -1, -1
    out = bytearray(struct.pack("<Iiii", flags, bos, eos, max(len(x) for x in pieces)))
    for piece, score in zip(pieces, scores):
        assert len(piece) < 256
        out += struct.pack("<fB", score, len(piece)) + piece
    out += b"\0" * (-len(out) % 4)
    return bytes(out)


def export(ckpt, path, tokenizer=None, experts_path=None):
    """ATH1 for a dense model; ATH2 + EXPERTS.BIN for a mixture of experts.
    Returns the bytes written (both files)."""
    model, _ = from_checkpoint(ckpt)
    c = model.cfg
    g = c.group
    moe = c.n_experts > 1
    with torch.no_grad():
        experts = b""
        if moe:
            blob = []
            for L in model.layers:
                ff = L.feed_forward
                for e in range(c.n_experts):
                    blob += [q4_bytes(ff.w1[e], g), q4_bytes(ff.w3[e], g), q4_bytes(ff.w2[e], g)]
            stride = sum(len(b) for b in blob[:3])
            experts = b"".join(blob)
            experts += b"\0" * (-len(experts) % 4096)
            head = [MAGIC2, struct.pack("<8H", c.dim, c.n_layers, c.n_heads, c.n_kv_heads,
                                         c.hidden_dim, c.vocab_size, c.max_seq_len, g),
                    struct.pack("<4H", c.n_experts, c.top_k, 0, 0),
                    struct.pack("<3I", len(experts), zlib.crc32(experts), stride)]
        else:
            head = [MAGIC, struct.pack("<8H", c.dim, c.n_layers, c.n_heads, c.n_kv_heads,
                                        c.hidden_dim, c.vocab_size, c.max_seq_len, g)]
        parts = head + [tokenizer_bytes(tokenizer, c.vocab_size), emb8_bytes(model.tok_embeddings.weight)]
        for L in model.layers:
            at, ff = L.attention, L.feed_forward
            parts += [f32_bytes(L.attention_norm.weight),
                      q4_bytes(at.wq.weight, g), q4_bytes(at.wk.weight, g),
                      q4_bytes(at.wv.weight, g), q4_bytes(at.wo.weight, g),
                      f32_bytes(L.ffn_norm.weight)]
            if moe:
                parts.append(f32_bytes(ff.router.weight))
            else:
                parts += [q4_bytes(ff.w1.weight, g), q4_bytes(ff.w3.weight, g), q4_bytes(ff.w2.weight, g)]
        parts += [f32_bytes(model.norm.weight), q4_bytes(model.output.weight, g)]
    data = b"".join(parts)
    with open(path, "wb") as f:
        f.write(data)
    if moe:
        if not experts_path:
            raise SystemExit("a mixture-of-experts model needs --experts EXPERTS.BIN")
        with open(experts_path, "wb") as f:
            f.write(experts)
    return len(data) + len(experts)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("ckpt")
    p.add_argument("out")
    p.add_argument("--tokenizer", default="", help="SentencePiece .model (stub if omitted)")
    p.add_argument("--experts", default="", help="EXPERTS.BIN, for a mixture-of-experts model (ATH2)")
    a = p.parse_args()
    n = export(a.ckpt, a.out, a.tokenizer or None, a.experts or None)
    print(f"{a.out}: {n:,} bytes", file=sys.stderr)

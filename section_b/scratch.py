import math
import torch


def sdpa(q, k, v, causal=False, key_padding_mask=None):
    """Masked scaled dot-product attention written from scratch (plain PyTorch).

    q: (B, H, Sq, D); k, v: (B, H, Sk, D); key_padding_mask: bool (B, Sk), True = padding key to ignore.
    causal=True: query i sees keys 0..i only (assumes Sq == Sk). Returns (B, H, Sq, D).
    Rows whose keys are all masked return zeros instead of NaN.
    """
    d = q.shape[-1]
    scores = torch.matmul(q, k.transpose(-2, -1)).float() / math.sqrt(d)     # (B, H, Sq, Sk); softmax in fp32 for fp16 safety
    sq, sk = scores.shape[-2], scores.shape[-1]
    blocked = torch.zeros(sq, sk, dtype=torch.bool, device=q.device)
    if causal:
        blocked = torch.ones(sq, sk, dtype=torch.bool, device=q.device).triu(diagonal=1)   # key j > query i is hidden
    blocked = blocked[None, None]                                              # (1, 1, Sq, Sk)
    if key_padding_mask is not None:
        blocked = blocked | key_padding_mask.to(torch.bool)[:, None, None, :]  # (B, 1, 1, Sk) broadcast over heads and queries
    scores = scores.masked_fill(blocked, float("-inf"))
    weights = torch.softmax(scores, dim=-1)
    weights = torch.nan_to_num(weights, nan=0.0)                               # fully masked row -> all-zero weights
    return torch.matmul(weights.to(v.dtype), v)

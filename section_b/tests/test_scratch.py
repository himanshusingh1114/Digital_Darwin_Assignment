import math, os, sys, unittest
import torch
import torch.nn.functional as F

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from scratch import sdpa


def rand(b=2, h=3, sq=5, sk=5, d=8, seed=0):
    g = torch.Generator().manual_seed(seed)
    return tuple(torch.randn(b, h, s, d, generator=g) for s in (sq, sk, sk))


class TestSDPA(unittest.TestCase):
    def test_shape(self):
        q, k, v = rand(sq=4, sk=7)
        self.assertEqual(sdpa(q, k, v).shape, (2, 3, 4, 8))

    def test_matches_torch_plain(self):
        q, k, v = rand(sq=4, sk=6)
        self.assertTrue(torch.allclose(sdpa(q, k, v), F.scaled_dot_product_attention(q, k, v), atol=1e-5))

    def test_matches_torch_causal(self):
        q, k, v = rand()
        self.assertTrue(torch.allclose(sdpa(q, k, v, causal=True), F.scaled_dot_product_attention(q, k, v, is_causal=True), atol=1e-5))

    def test_causal_future_does_not_leak(self):
        q, k, v = rand()
        out1 = sdpa(q, k, v, causal=True)
        k2, v2 = k.clone(), v.clone()
        k2[:, :, 3:], v2[:, :, 3:] = torch.randn_like(k2[:, :, 3:]), torch.randn_like(v2[:, :, 3:])
        out2 = sdpa(q, k2, v2, causal=True)
        self.assertTrue(torch.allclose(out1[:, :, :3], out2[:, :, :3], atol=1e-6))   # queries 0..2 never see keys >= 3
        self.assertTrue(torch.allclose(out1[:, :, 0], v[:, :, 0], atol=1e-6))        # query 0 sees only key 0

    def test_padding_mask(self):
        q, k, v = rand(sq=4, sk=6)
        pad = torch.tensor([[0, 0, 0, 0, 1, 1], [0, 0, 1, 1, 1, 1]], dtype=torch.bool)
        out = sdpa(q, k, v, key_padding_mask=pad)
        for b in range(2):
            n = int((~pad[b]).sum())
            ref = F.scaled_dot_product_attention(q[b:b + 1], k[b:b + 1, :, :n], v[b:b + 1, :, :n])
            self.assertTrue(torch.allclose(out[b:b + 1], ref, atol=1e-5))

    def test_padding_values_are_ignored(self):
        q, k, v = rand(sq=3, sk=6)
        pad = torch.tensor([[0, 0, 0, 0, 1, 1]] * 2, dtype=torch.bool)
        a = sdpa(q, k, v, key_padding_mask=pad)
        k2, v2 = k.clone(), v.clone()
        k2[:, :, 4:], v2[:, :, 4:] = 1e4, -1e4
        self.assertTrue(torch.allclose(a, sdpa(q, k2, v2, key_padding_mask=pad), atol=1e-6))

    def test_causal_plus_padding(self):
        q, k, v = rand()
        pad = torch.tensor([[0, 0, 0, 0, 1], [0, 0, 0, 1, 1]], dtype=torch.bool)
        out = sdpa(q, k, v, causal=True, key_padding_mask=pad)
        mask = torch.ones(5, 5, dtype=torch.bool).tril()[None, None] & ~pad[:, None, None, :]
        mask = mask | torch.eye(5, dtype=torch.bool)[None, None]  # keep rows non-empty only for the reference
        ref = F.scaled_dot_product_attention(q, k, v, attn_mask=(torch.ones(5, 5, dtype=torch.bool).tril()[None, None] & ~pad[:, None, None, :]))
        valid_rows = ~torch.isnan(ref).any(-1)
        self.assertTrue(torch.allclose(out[valid_rows], ref[valid_rows], atol=1e-5))
        self.assertFalse(torch.isnan(out).any())

    def test_fully_masked_row_is_zero_not_nan(self):
        q, k, v = rand(sq=2, sk=4)
        out = sdpa(q, k, v, key_padding_mask=torch.ones(2, 4, dtype=torch.bool))
        self.assertTrue(torch.equal(out, torch.zeros_like(out)))

    def test_scaling_uses_sqrt_head_dim(self):
        q = torch.zeros(1, 1, 1, 4); k = torch.tensor([[[[1., 0, 0, 0], [0, 0, 0, 0]]]]); v = torch.tensor([[[[1., 0, 0, 0], [0, 0, 0, 0]]]])
        q[..., 0] = 2.0   # scores = [2, 0] / sqrt(4) = [1, 0]
        w = math.e / (math.e + 1)
        self.assertAlmostEqual(sdpa(q, k, v)[0, 0, 0, 0].item(), w, places=5)

    def test_backward_and_fp16_dtype(self):
        q, k, v = [t.requires_grad_() for t in rand()]
        sdpa(q, k, v, causal=True).sum().backward()
        self.assertTrue(all(t.grad is not None and torch.isfinite(t.grad).all() for t in (q, k, v)))
        qh, kh, vh = [t.half() for t in rand()]
        self.assertEqual(sdpa(qh, kh, vh, causal=True).dtype, torch.float16)


if __name__ == "__main__":
    unittest.main()

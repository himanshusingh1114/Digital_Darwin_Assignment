# Section B – Questions (with working)

Model: hidden size `d = 2048`, 28 layers, 16 query heads, 8 key/value heads, head size 128, MLP size 6,144, LoRA `r = 16`, `alpha = 32`,
LoRA on `q, k, v, o, gate, up, down` (no biases).

## Q1. Trainable LoRA parameters per layer and in total

A LoRA adapter on a weight `W ∈ R^(out × in)` adds `A ∈ R^(r × in)` and `B ∈ R^(out × r)`, so it has `r·(in + out)` parameters.

Projection sizes (grouped-query attention: 16 query heads × 128 = 2048, 8 KV heads × 128 = 1024):

| module | in → out | r·(in+out) | parameters |
|---|---|---|---|
| q_proj | 2048 → 2048 | 16 · 4096 | 65,536 |
| k_proj | 2048 → 1024 | 16 · 3072 | 49,152 |
| v_proj | 2048 → 1024 | 16 · 3072 | 49,152 |
| o_proj | 2048 → 2048 | 16 · 4096 | 65,536 |
| gate_proj | 2048 → 6144 | 16 · 8192 | 131,072 |
| up_proj | 2048 → 6144 | 16 · 8192 | 131,072 |
| down_proj | 6144 → 2048 | 16 · 8192 | 131,072 |

* Attention: 65,536 + 49,152 + 49,152 + 65,536 = **229,376**
* MLP: 3 × 131,072 = **393,216**
* **Per layer = 229,376 + 393,216 = 622,592**
* **Total = 28 × 622,592 = 17,432,576 ≈ 17.4 M** trainable parameters (no biases, so nothing else is added).

## Q2. Scaling factors

* LoRA scaling: `alpha / r = 32 / 16 =` **2**. The update is `W' = W + (alpha/r)·B·A`.
* rsLoRA scaling: `alpha / √r = 32 / √16 = 32 / 4 =` **8**.

(rsLoRA keeps the update magnitude stable when `r` grows; with plain `alpha/r` the effective step shrinks as `r` increases.)

## Q3. Why divide attention scores by √d_k? Standard deviation of q·k

For one query/key pair, `q·k = Σ_{i=1..d_k} q_i k_i`. If `q_i, k_i` are independent with mean 0 and variance 1, each term has
`Var(q_i k_i) = E[q_i²]E[k_i²] = 1`, and the terms are independent, so `Var(q·k) = d_k`.

With head size `d_k = 128`: `Var = 128`, so **std = √128 ≈ 11.31**.

Why scale: without it the scores have a standard deviation of ≈ 11, so the softmax receives very large positive and negative logits and becomes almost one-hot
(saturated). Its gradient is then ≈ 0 for almost all positions, so training is slow or unstable. Dividing by `√d_k` makes `Var(q·k/√d_k) = d_k/d_k = 1`
(std = 1) whatever the head size, which keeps the softmax in its sensitive range.

## Q4. Why is LoRA's B initialised to zero? What does `merge_and_unload()` do?

* `A` is initialised with small random values (Kaiming/Gaussian) and `B` with **zeros**, so `ΔW = (alpha/r)·B·A = 0` at step 0:
  the fine-tuned model starts as **exactly the pre-trained model** (no random noise added to good weights, same outputs, stable first steps).
* Learning still starts immediately: `∂L/∂B = (∂L/∂y)·(A x)ᵀ` is non-zero because `A` is random, so `B` moves away from 0 after the first update; then `A` also gets gradients.
  (If both were zero, both gradients would be zero and nothing would ever be learned; if both were random, the model would start with random noise added.)
* `merge_and_unload()` (PEFT) computes `W ← W + (alpha/r)·B·A` for every adapted layer, writes it into the base weights, **removes** the LoRA modules and returns a plain
  `transformers` model. The merged model gives the same outputs as base+adapter (up to fp16 rounding), needs no `peft` at inference, and has no extra latency. It can then be saved
  or pushed as a normal model. (The adapter can no longer be switched off after merging, and merging into 4-bit quantised weights needs the weights to be de-quantised first, which adds rounding error.)

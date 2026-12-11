| Metric | Base Qwen3-1.7B (no fine-tuning) | Fine-tuned (LoRA) |
|---|---|---|
| Valid JSON (%) | 99.55 | 100.0 |
| Field F1 (micro) | 0.8264 | 0.9283 |
| Exact match | 0.4182 | 0.7136 |

Per-field F1 (base -> fine-tuned): intent: 0.7864 -> 0.9591, sentiment: 0.7091 -> 0.7545, order_id: 0.7914 -> 0.9969, product_name: 0.9451 -> 0.9957, city: 0.956 -> 1.0, amount_inr: 0.9851 -> 1.0
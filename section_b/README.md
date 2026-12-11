# Section B – Fine-tuning a small LM for Hinglish order-complaint extraction

**Author:** Himanshu (23AI025)
**Base model:** `Qwen/Qwen3-1.7B`, LoRA r = 16, alpha = 32 on q, k, v, o, gate, up, down; fp16 on a free Colab T4.
**Hugging Face:**
* LoRA adapter: https://huggingface.co/hshhimanshu1114/hinglish-order-extraction-qwen3-1.7b-lora
* Merged full model (plain `transformers`, no `peft` needed): https://huggingface.co/hshhimanshu1114/hinglish-order-extraction-qwen3-1.7b-lora-merged

**Result on our 220-row test set:** field F1 **0.826 → 0.928** and exact match **0.418 → 0.714** (base → fine-tuned).

## Task
Input: a customer message (30–120 words; the task says about 40 % Hinglish, our data has 34 %, see below).
Output: JSON with `intent` (late_delivery, missing_item, damaged_item, wrong_item, refund_status, payment_issue, cancel_order, other),
`sentiment` (positive, neutral, negative), `order_id`, `product_name`, `city`, `amount_inr` (number). Fields that are not in the message are `null`.

## Folder
| Path | What it is |
|---|---|
| `data/train.jsonl`, `data/val.jsonl`, `data/test.jsonl` | 1,700 / 220 / 220 rows: `{"id", "input", "output"}` |
| `scripts/gen_dataset.py` | the dataset generator (standard library only) |
| `notebooks/section_b_finetune_colab_t4.ipynb` | the whole experiment on a Colab T4: base test → LoRA training → fine-tuned test → table → 5 errors → upload to HF (saved **with outputs**) |
| `results/` | outputs of the notebook run: `results_table.md`, `metrics_base.json`, `metrics_ft.json`, `loss_curve.png`, `log_history.json`, `error_examples.json`, predictions and raw generations of both models, `preds_hub.jsonl` |
| `predict.py` | `python predict.py --model-dir <folder or HF repo> --input test.jsonl --output preds.jsonl` |
| `eval_metrics.py` | valid JSON %, field F1 and exact match |
| `common.py` | the prompt and JSON parsing used by training, prediction and evaluation |
| `scratch.py`, `tests/test_scratch.py` | masked scaled dot-product attention from scratch, with 10 tests |
| `answers.md` | answers to Q1–Q4 with working |

## Install
```bash
python3.11 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt     # for a GPU, install the CUDA build of torch first
```

## How the data was made
1. **Specs first, text second.** For every row the script samples a structured *spec*: intent (weighted, e.g. late_delivery 17 %), sentiment (depends on the intent: complaints are mostly negative, `other` is often positive or neutral), and for each field whether it is present and its value.
   - Order ids come in 6 realistic formats, such as `ORD4829131`, `#48213377`, `OD123456789012` or `AB-48213`.
   - Products come from 50 Indian e-commerce and grocery items, and cities from 38 Indian cities.
   - Amounts are drawn from a wide range of whole rupees and paise. Each amount is written in one of 5 styles: `Rs. 1,299`, `₹1,299`, `Rs 1,299`, `1,299 rupees` or `INR 1,299`.
   - Each spec also gets a language (42 % Hinglish), a writing style (angry, polite, typos, sarcastic, …) and a target length.
2. **An LLM writes the message for the spec.** I used Groq; requests rotate across `openai/gpt-oss-120b`, `openai/gpt-oss-20b` and `qwen/qwen3.8-27b` for variety, 8 specs per request, temperature 0.9.
3. **The label is the spec, not an LLM guess.** Every message is then checked by code and dropped if it fails:
   - every present fact appears word for word (the order id exactly, the amount in exactly the requested form);
   - an absent city, order id, product or amount does **not** appear (regular expressions for rupee amounts and order-id-like tokens, plus the city and product lists);
   - it is 30–120 words long;
   - Hinglish rows contain at least 4 Hindi function words (`hai`, `nahi`, `mera`, …), and English rows at most 1;
   - it is not an exact duplicate.

   The rejection reasons and counts are printed in the generator's log.
4. The accepted rows are shuffled with a fixed seed and split into train, validation and test sets: 2,140 rows in total, 1,700 / 220 / 220.

**Hinglish share: 34 %, not 42 %.** The specs asked for 42 % Hinglish, but Hinglish messages failed the language check more often, so the accepted data is 34.2 % Hinglish in every split (train 34.2 %, validation 34.1 %, test 34.1 %). That is a little below the "about 40 %" in the task.
**Generators used:** gpt-oss-120b wrote 958 of the accepted messages, gpt-oss-20b 668 and qwen3.8-27b 518. Mixing three models varies the writing style.

**Manual check (100 rows, `train-0001` … `train-0100`):** full details in [`data/manual_check.md`](data/manual_check.md). Every row was read and compared with all 6 labels; the check was done with Claude Code (automated checks plus a row-by-row reading).
* **Extraction labels (order_id, product_name, city, amount_inr):** 400 / 400 correct.
* **Intent:** 97 / 100 correct. 3 messages describe a different problem than their label (0005 and 0010 are really late deliveries), and 1 message has several intents.
* **Sentiment:** 1 clear error (0068: a polite request labelled negative). 9 more rows sit on the neutral/negative border, where either label is defensible.
* **All 6 labels clearly correct:** 96 / 100 rows.
* **What follows from this:**
  * the extraction labels are reliable;
  * intent and sentiment carry about 4 % noise, which fits the fine-tuned model's lower sentiment F1;
  * amounts are random relative to the product (e.g. a ₹919 TV), a realism limitation that does not affect the labels.
* **The data files were left unchanged,** so they match the published model exactly. The 4 clear errors are listed for the next data round.

## How the models were tested
Both models use **the same prompt** (`common.SYSTEM` with the chat template; Qwen3 "thinking" turned off), the same greedy decoding (`max_new_tokens=120`), the same 220 test rows and the same metrics:

* **Valid JSON %**: the raw generation contains a JSON object with all 6 keys, legal labels and correct types.
* **Field F1 (micro)** over the 6 fields:
  * TP = a non-null prediction equal to the gold value;
  * FP = a non-null prediction that is wrong;
  * FN = a non-null gold value that was not predicted correctly.

  Text fields are compared case-insensitively, the order id exactly, and amounts numerically (difference < 0.01).
* **Exact match**: all 6 fields are correct.

```bash
# base model (no fine-tuning)
python predict.py --model-dir Qwen/Qwen3-1.7B --input data/test.jsonl --output preds_base.jsonl --raw-output raw_base.jsonl
python eval_metrics.py --gold data/test.jsonl --preds preds_base.jsonl --raw raw_base.jsonl
# fine-tuned model, straight from Hugging Face (predict.py detects the LoRA adapter and merges it onto the base)
python predict.py --model-dir hshhimanshu1114/hinglish-order-extraction-qwen3-1.7b-lora --input data/test.jsonl --output preds_ft.jsonl --raw-output raw_ft.jsonl
python eval_metrics.py --gold data/test.jsonl --preds preds_ft.jsonl --raw raw_ft.jsonl
```
**Testing on Hugging Face.** After uploading, the notebook ran `predict.py --model-dir hshhimanshu1114/hinglish-order-extraction-qwen3-1.7b-lora`, so the adapter was downloaded from the Hub and merged onto the base model. The resulting `results/preds_hub.jsonl` is **byte-for-byte identical** to the predictions of the local adapter (`results/preds_ft.jsonl`). The hosted model therefore gives exactly the scores below.

## Results (test set, 220 rows)
| Metric | Base Qwen3-1.7B (no fine-tuning) | Fine-tuned (LoRA) |
|---|---|---|
| Valid JSON (%) | 99.55 | **100.0** |
| Field F1 (micro) | 0.8264 | **0.9283** |
| Exact match | 0.4182 | **0.7136** |

Per-field F1, base → fine-tuned:

| intent | sentiment | order_id | product_name | city | amount_inr |
|---|---|---|---|---|---|
| 0.786 → **0.959** | 0.709 → **0.755** | 0.791 → **0.997** | 0.945 → **0.996** | 0.956 → **1.000** | 0.985 → **1.000** |

(Source: `results/results_table.md`, `results/metrics_base.json`, `results/metrics_ft.json`.)

**Reading the table**
* The base model already produces valid JSON (99.55 %) and finds cities and amounts well. It mainly loses on:
  * `order_id` (38 errors): in 30 it drops the leading `#` (`#55529937` → `55529937`); in 8 it writes the *string* `"null"` instead of JSON `null`;
  * `intent`: most often it confuses `payment_issue` with `refund_status` (10 rows: "money was deducted" read as a refund question) and `damaged_item` with `late_delivery` (5 rows);
  * `sentiment`.
* Fine-tuning almost solves the extraction fields: order_id, product, city and amount are all ≥ 0.996.
* **Sentiment is the remaining weak spot (0.755).** It causes most of the 63 rows that are still wrong.
  * Of the 54 sentiment errors, 25 are gold neutral → predicted negative and 21 are gold negative → predicted neutral.
  * The neutral/negative boundary is subjective. Our sentiment label comes from the generation spec, so a calmly worded message about a real problem can carry either label (see the errors below).

![Loss curve](results/loss_curve.png)

**Loss curve** (`results/loss_curve.png`; numbers in `results/log_history.json`):
* 321 optimizer steps, 3 epochs, about 29 minutes on the T4.
* Train loss falls from 0.139 at step 10 to 0.011 at step 320.
* Validation loss falls steadily from 0.0194 at step 50 to 0.0155 at step 321 and never rises, so there is no sign of overfitting in 3 epochs.

### Training setup
* 3 epochs, batch size 8 × gradient accumulation 2 (16 per step), learning rate 2e-4 with cosine decay and 5 % warm-up.
* `fp16=True`, `bf16=False` (a T4 has no bf16). The base weights are fp16 and the LoRA weights fp32, so the mixed-precision grad scaler works.
* The loss is computed only on the JSON answer tokens: prompt tokens are labelled −100.
* LoRA dropout 0.05; seed 42.

## 5 examples where the fine-tuned model was wrong
From `results/error_examples.json`: the first 5 wrong rows of the test set, in order, not hand-picked. Each row has exactly one wrong field.

| id | Message (shortened) | Field: gold → predicted | Why it went wrong |
|---|---|---|---|
| test-0001 | "The order OD302918038155 for a Havells ceiling fan in Guwahati has not been delivered yet. I am **concerned** about the delay and **would appreciate** an update…" | sentiment: negative → **neutral** | **Polite wording hides a negative message.** There are no angry words, only "concerned" and "would appreciate", so the model reads the calm tone as neutral although the customer is unhappy about a missing delivery. |
| test-0002 | "…My bank statement shows a successful debit of Rs. 2,249… the app displays the order as failed… Please investigate **immediately**…" | sentiment: neutral → **negative** | **Problem content pulls towards negative.** A failed payment plus "immediately" reads as negative to the model, while the label (from the spec) is neutral. This is the most common error type (25 rows) and the label itself is debatable. |
| test-0003 | "Namaste, … INR 3,933 deduct ho gaya lekin mera order confirm hi nahi hua… Kripya … jaldi se resolve karein… Shukriya." | sentiment: neutral → **negative** | **Same as test-0002, in Hinglish.** The polite frame ("Namaste… Kripya… Shukriya") was meant to make it neutral, but the model gives more weight to "paisa deduct ho gaya, order confirm nahi hua". The model *over*-predicts negative here; politeness did not hide anything. |
| test-0009 | "Kya aap meri order AB-408012 cancel kar sakte hain? … Kya process hai…? … please guide me. **Thanks!**" | sentiment: positive → **neutral** | **A closing "Thanks!" is weak evidence for positive.** The message is a plain cancellation request, and only the sign-off is friendly. Neutral is arguably the better label. Positive is our rarest sentiment class for complaint-type intents, and the model rarely predicts it. |
| test-0010 | "I think there's a **typo in my order** 218719941 from Guwahati. The item **arrived broken**, and I am not sure if I need to return it or can just get a refund. Could you clarify…?" | intent: damaged_item → **other** | **A distracting first clause.** The message opens with a vague side issue ("typo in my order"), then states the real problem, and ends with a question about the process. The model follows the first clause and the final question ("clarify the next steps") and picks `other` instead of the core complaint, `damaged_item`. |

**What these errors show**
* 4 of the 5 errors are sentiment, and they go both ways: neutral read as negative (0002, 0003), negative read as neutral (0001), and positive read as neutral (0009). Each is a borderline case where the tone and the content disagree.
* Two improvements would help:
  * a clear written sentiment rule ("a reported problem is negative unless the customer explicitly says they are fine");
  * relabelling the borderline rows by hand.
* The intent error (0010) shows that the model can be distracted when a message has several clauses. More training examples where the real complaint is not in the first sentence would help.

## Scratch part: `scratch.py`
`sdpa(q, k, v, causal=False, key_padding_mask=None)` in 24 lines of plain PyTorch.
* Scores are `q·kᵀ/√d`, computed and soft-maxed in fp32 for fp16 safety.
* The causal mask uses `triu(1)`. The key-padding mask `(B, Sk)` is broadcast to `(B, 1, 1, Sk)`.
* Masked scores are set to −inf. A fully masked row returns zeros instead of NaN.
* The output has the dtype of `v`.

```bash
python -m unittest discover -s tests -v     # 10 tests, all pass
```
The tests compare against `torch.nn.functional.scaled_dot_product_attention` (plain, causal, padding, causal + padding). They also check that future and padded keys cannot leak, that a fully masked row is zero, that the scale is exactly 1/√d, and that gradients and fp16 work.

## Answers
See [`answers.md`](answers.md). In short:
* Q1: 622,592 LoRA parameters per layer, 17,432,576 in total.
* Q2: alpha/r = 2; rsLoRA factor alpha/√r = 8.
* Q3: std of q·k = √128 ≈ 11.3.
* Q4: B = 0 makes ΔW = 0 at the start; `merge_and_unload()` folds (alpha/r)·BA into W.

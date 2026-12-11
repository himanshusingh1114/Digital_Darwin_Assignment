# Section B – manual check of 100 training rows

Rows: `train-0001` … `train-0100` (the first 100 lines of `data/train.jsonl`). Every row was read in full and compared with all 6 labels.
The check was done with Claude Code: automated checks first, then a row-by-row reading.

## Method
* **Automated, all 6 fields:**
  * a labelled order id, product, city or amount appears in the text exactly as labelled;
  * no city, product or order-id-like string appears in the text while its label is null;
  * the message is 30–120 words;
  * the keys are exactly the 6 fields.
* **Reading:** intent and sentiment, which no script can check, were judged for every row.

## Result
| Check | Result |
|---|---|
| order_id / product_name / city / amount_inr (400 field checks) | **400 / 400 correct** |
| intent | **97 / 100 correct**: 3 clear errors, plus 1 message with several intents (0089) |
| sentiment | **99 / 100 not wrong**: 1 clear error; 9 rows on the neutral/negative/positive border, where either label is defensible |
| rows with all 6 labels clearly correct | **96 / 100** (86 if the 10 debatable rows are counted as errors) |

## Clear errors (4)
* `train-0005`: intent should be late_delivery: the item has not been delivered; no payment problem is described
* `train-0010`: intent should be late_delivery: it only asks when the order will arrive; no cancellation is requested
* `train-0068`: sentiment should be neutral: a polite, apologetic address-change request
* `train-0072`: intent should be late_delivery: the payment went through and the item never arrived

## Debatable (10)
* `train-0004`: sentiment: an urgent cancellation said politely ("shukriya, bhai"); neutral is defensible
* `train-0020`: sentiment: a polite refund-status question; neutral is defensible
* `train-0027`: sentiment: a delayed washing machine with "ASAP"; negative is defensible
* `train-0030`: sentiment: a polite refund-status question ("Kripya … Dhanyavaad"); neutral is defensible
* `train-0036`: sentiment: leaking ghee, "worried about the quality"; negative is defensible
* `train-0038`: sentiment: several complaints (coupon, address, invoice) with positive overall wording; mixed
* `train-0055`: sentiment: "glad to finally get this sorted" but "no more delays"; mixed
* `train-0058`: sentiment: a delay with "thoda jaldi karo"; negative is defensible
* `train-0079`: sentiment: the product broke and leaks, but the wording is calm; negative is defensible
* `train-0089`: intent: arrived late AND damaged, asks cancel or replace; several intents in one message

## What I learned and what I did
* **Extraction labels are reliable.** They are the spec values, and the generator only accepts a message if the code finds every fact in it.
* **Intent and sentiment labels carry about 4 % clear noise and about 10 % borderline cases.** The generating LLM sometimes wrote a different problem than the spec asked for (late delivery written for `payment_issue` or `cancel_order`), and it does not always write the exact tone requested.
  * This matches the fine-tuned model's errors: sentiment F1 is 0.755 while the extraction fields are ≥ 0.996.
* **Realism limitation:** amounts are drawn at random, independent of the product (for example a ₹919 TV in 0069, or ₹29,297 for 1 L of ghee in 0067). This does not affect the labels, which are only what the text states.
* **The data files were not changed.** The published model was trained on exactly this `train.jsonl`, so the repo keeps that version.
  * A next round would relabel the 4 clear errors.
  * It would add a written sentiment rule ("a reported problem is negative unless the customer says it is fine").
  * It would ask an LLM judge to re-check the intent of every generated row before accepting it.

## All 100 rows

| id | intent | sentiment | verdict |
|---|---|---|---|
| train-0001 | other | positive | ok |
| train-0002 | late_delivery | negative | ok |
| train-0003 | missing_item | negative | ok |
| train-0004 | cancel_order | negative | debatable |
| train-0005 | payment_issue | negative | **wrong**: intent should be late_delivery: the item has not been delivered; no payment problem is described |
| train-0006 | refund_status | neutral | ok |
| train-0007 | damaged_item | negative | ok |
| train-0008 | refund_status | neutral | ok |
| train-0009 | missing_item | negative | ok |
| train-0010 | cancel_order | neutral | **wrong**: intent should be late_delivery: it only asks when the order will arrive; no cancellation is requested |
| train-0011 | late_delivery | negative | ok |
| train-0012 | missing_item | negative | ok |
| train-0013 | payment_issue | negative | ok |
| train-0014 | late_delivery | negative | ok |
| train-0015 | damaged_item | negative | ok |
| train-0016 | late_delivery | negative | ok |
| train-0017 | late_delivery | negative | ok |
| train-0018 | cancel_order | negative | ok |
| train-0019 | damaged_item | negative | ok |
| train-0020 | refund_status | negative | debatable |
| train-0021 | late_delivery | negative | ok |
| train-0022 | damaged_item | negative | ok |
| train-0023 | cancel_order | neutral | ok |
| train-0024 | late_delivery | negative | ok |
| train-0025 | damaged_item | negative | ok |
| train-0026 | payment_issue | negative | ok |
| train-0027 | late_delivery | neutral | debatable |
| train-0028 | other | positive | ok |
| train-0029 | missing_item | negative | ok |
| train-0030 | refund_status | negative | debatable |
| train-0031 | damaged_item | negative | ok |
| train-0032 | damaged_item | negative | ok |
| train-0033 | damaged_item | negative | ok |
| train-0034 | payment_issue | negative | ok |
| train-0035 | damaged_item | negative | ok |
| train-0036 | damaged_item | neutral | debatable |
| train-0037 | late_delivery | negative | ok |
| train-0038 | other | positive | debatable |
| train-0039 | wrong_item | negative | ok |
| train-0040 | payment_issue | negative | ok |
| train-0041 | missing_item | negative | ok |
| train-0042 | late_delivery | negative | ok |
| train-0043 | payment_issue | negative | ok |
| train-0044 | late_delivery | negative | ok |
| train-0045 | damaged_item | negative | ok |
| train-0046 | damaged_item | negative | ok |
| train-0047 | late_delivery | negative | ok |
| train-0048 | wrong_item | negative | ok |
| train-0049 | payment_issue | neutral | ok |
| train-0050 | wrong_item | negative | ok |
| train-0051 | damaged_item | negative | ok |
| train-0052 | late_delivery | negative | ok |
| train-0053 | wrong_item | negative | ok |
| train-0054 | refund_status | neutral | ok |
| train-0055 | cancel_order | positive | debatable |
| train-0056 | refund_status | negative | ok |
| train-0057 | late_delivery | negative | ok |
| train-0058 | late_delivery | neutral | debatable |
| train-0059 | other | negative | ok |
| train-0060 | damaged_item | negative | ok |
| train-0061 | missing_item | negative | ok |
| train-0062 | late_delivery | negative | ok |
| train-0063 | missing_item | negative | ok |
| train-0064 | refund_status | neutral | ok |
| train-0065 | damaged_item | negative | ok |
| train-0066 | payment_issue | negative | ok |
| train-0067 | damaged_item | negative | ok |
| train-0068 | other | negative | **wrong**: sentiment should be neutral: a polite, apologetic address-change request |
| train-0069 | damaged_item | negative | ok |
| train-0070 | damaged_item | negative | ok |
| train-0071 | wrong_item | negative | ok |
| train-0072 | payment_issue | negative | **wrong**: intent should be late_delivery: the payment went through and the item never arrived |
| train-0073 | cancel_order | negative | ok |
| train-0074 | missing_item | negative | ok |
| train-0075 | cancel_order | neutral | ok |
| train-0076 | wrong_item | negative | ok |
| train-0077 | payment_issue | negative | ok |
| train-0078 | late_delivery | negative | ok |
| train-0079 | damaged_item | neutral | debatable |
| train-0080 | late_delivery | neutral | ok |
| train-0081 | damaged_item | negative | ok |
| train-0082 | damaged_item | negative | ok |
| train-0083 | cancel_order | negative | ok |
| train-0084 | damaged_item | negative | ok |
| train-0085 | damaged_item | negative | ok |
| train-0086 | other | negative | ok |
| train-0087 | cancel_order | neutral | ok |
| train-0088 | damaged_item | negative | ok |
| train-0089 | late_delivery | negative | debatable |
| train-0090 | missing_item | negative | ok |
| train-0091 | missing_item | negative | ok |
| train-0092 | wrong_item | negative | ok |
| train-0093 | payment_issue | negative | ok |
| train-0094 | missing_item | negative | ok |
| train-0095 | wrong_item | neutral | ok |
| train-0096 | payment_issue | negative | ok |
| train-0097 | refund_status | neutral | ok |
| train-0098 | cancel_order | positive | ok |
| train-0099 | wrong_item | negative | ok |
| train-0100 | late_delivery | negative | ok |

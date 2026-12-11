"""Shared prompt + parsing for training, prediction and evaluation (identical prompt everywhere)."""
import json, re

INTENTS = ["late_delivery", "missing_item", "damaged_item", "wrong_item", "refund_status", "payment_issue", "cancel_order", "other"]
SENTIMENTS = ["positive", "neutral", "negative"]
FIELDS = ["intent", "sentiment", "order_id", "product_name", "city", "amount_inr"]

SYSTEM = ("You extract structured data from a customer order-complaint message (English or Hinglish). "
          "Reply with one JSON object only, with exactly these keys: "
          '"intent" (one of late_delivery, missing_item, damaged_item, wrong_item, refund_status, payment_issue, cancel_order, other), '
          '"sentiment" (positive, neutral or negative), "order_id" (string or null), "product_name" (string or null), '
          '"city" (string or null), "amount_inr" (number or null). Use null for anything not stated in the message.')


def messages(text):
    return [{"role": "system", "content": SYSTEM}, {"role": "user", "content": text}]


def target_json(output):
    return json.dumps({k: output.get(k) for k in FIELDS}, ensure_ascii=False)


def parse_output(text):
    """Return (dict|None, valid: bool). valid = JSON object with all 6 keys, legal labels, correct types."""
    try:
        i = text.index("{")
        obj, _ = json.JSONDecoder().raw_decode(text[i:])
    except ValueError:
        return None, False
    if not isinstance(obj, dict):
        return None, False
    ok = (set(obj) >= set(FIELDS) and obj.get("intent") in INTENTS and obj.get("sentiment") in SENTIMENTS
          and all(obj.get(k) is None or isinstance(obj.get(k), str) for k in ("order_id", "product_name", "city"))
          and (obj.get("amount_inr") is None or (isinstance(obj.get("amount_inr"), (int, float)) and not isinstance(obj.get("amount_inr"), bool))))
    return {k: obj.get(k) for k in FIELDS}, ok


def clean(obj):
    """Make any parsed dict schema-safe for the output file."""
    o = dict(obj or {})
    if o.get("intent") not in INTENTS:
        o["intent"] = "other"
    if o.get("sentiment") not in SENTIMENTS:
        o["sentiment"] = "neutral"
    for k in ("order_id", "product_name", "city"):
        v = o.get(k)
        o[k] = None if v is None or (isinstance(v, str) and not v.strip()) else str(v)
    a = o.get("amount_inr")
    if isinstance(a, str):
        try:
            a = float(re.sub(r"[^\d.]", "", a))
        except ValueError:
            a = None
    o["amount_inr"] = a if isinstance(a, (int, float)) and not isinstance(a, bool) else None
    return {k: o.get(k) for k in FIELDS}

"""python eval_metrics.py --gold data/test.jsonl --preds preds.jsonl [--raw raw.jsonl] [--json-out metrics.json]
Metrics
  valid_json_pct : share of raw generations that are a JSON object with all 6 keys, legal labels and correct types (needs --raw;
                   otherwise measured on the cleaned preds file)
  field_f1       : micro-F1 over the 6 fields. Per field: TP = non-null prediction equal to gold; FP = non-null prediction that is wrong;
                   FN = gold non-null and prediction not equal to it. (intent/sentiment are never null.) Matching is case-insensitive for
                   text fields, exact for order_id, and numeric (|a-b| < 0.01) for amount_inr.
  exact_match    : share of rows where all 6 fields are correct."""
import argparse, json
from pathlib import Path

from common import FIELDS, parse_output


def same(field, g, p):
    if g is None or p is None:
        return g is None and p is None
    if field == "amount_inr":
        try:
            return abs(float(g) - float(p)) < 0.01
        except (TypeError, ValueError):
            return False
    if field == "order_id":
        return str(g).strip() == str(p).strip()
    return str(g).strip().lower() == str(p).strip().lower()


def score(gold, preds, raw=None):
    tp = {f: 0 for f in FIELDS}; fp = dict(tp); fn = dict(tp); exact = 0
    for g, p in zip(gold, preds):
        row_ok = True
        for f in FIELDS:
            gv, pv = g["output"].get(f), p["output"].get(f)
            if same(f, gv, pv):
                tp[f] += gv is not None
            else:
                row_ok = False
                fp[f] += pv is not None
                fn[f] += gv is not None
        exact += row_ok
    prf = lambda t, p_, n: (2 * t / (2 * t + p_ + n)) if (2 * t + p_ + n) else 1.0
    n = len(gold)
    if raw is not None:
        valid = sum(parse_output(r["raw"])[1] for r in raw) / n
    else:
        valid = sum(parse_output(json.dumps(p["output"]))[1] for p in preds) / n
    return dict(n=n, valid_json_pct=round(100 * valid, 2), field_f1=round(prf(sum(tp.values()), sum(fp.values()), sum(fn.values())), 4),
                exact_match=round(exact / n, 4), per_field_f1={f: round(prf(tp[f], fp[f], fn[f]), 4) for f in FIELDS})


def read(p):
    return [json.loads(l) for l in Path(p).read_text(encoding="utf-8").splitlines() if l.strip()]


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--gold", required=True); ap.add_argument("--preds", required=True)
    ap.add_argument("--raw", default=None); ap.add_argument("--json-out", default=None)
    a = ap.parse_args()
    gold, preds = read(a.gold), read(a.preds)
    assert [g["id"] for g in gold] == [p["id"] for p in preds], "ids/order differ"
    m = score(gold, preds, read(a.raw) if a.raw else None)
    print(json.dumps(m, indent=2))
    if a.json_out:
        Path(a.json_out).write_text(json.dumps(m, indent=2))

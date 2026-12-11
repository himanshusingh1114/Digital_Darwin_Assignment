"""make eval -> runs the 20 test cases through the real system and writes eval/results.json.
Usage: python -m eval.run_eval [--cases tests/test_cases.jsonl] [--out eval/out]"""
import argparse, asyncio, json, os, sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load(p):
    return [json.loads(l) for l in Path(p).read_text(encoding="utf-8").splitlines() if l.strip()]


def trace(out, cid):
    return load(out / "traces" / f"{cid}.jsonl")


def score(case, res, tr, db, docs):
    e = case["expected"]
    fa = res["final_answer"] or {}
    d = {}
    d["status_ok"] = res["status"] == e["status"]
    if e["status"] == "answered":
        amt_ok = (fa.get("refund_amount_inr") is None and e["refund_amount_inr"] is None) or (
            fa.get("refund_amount_inr") is not None and e["refund_amount_inr"] is not None
            and abs(fa["refund_amount_inr"] - e["refund_amount_inr"]) < 0.01)
        d["answer_ok"] = (d["status_ok"] and fa.get("category") == e["category"] and fa.get("priority") == e["priority"]
                          and fa.get("refund_eligible") == e["refund_eligible"] and amt_ok)
    else:
        d["answer_ok"] = d["status_ok"]
    delegated = {x["args"]["to"] for x in tr if x["event"] == "delegate"}
    d["agents_ok"] = set(e["expected_agents"]) <= delegated
    called = {x["tool"] for x in tr if x["event"] == "tool_call"}
    exp_tools = e["expected_tools"]
    d["tools_ok"] = set(exp_tools) <= called
    d["tools_called"] = sorted(called)
    cites = res["citations"]
    valid = True
    for c in cites:
        if c.startswith("KB-"):
            valid &= c in docs
        elif c.startswith("orders:"):
            valid &= db.execute("SELECT 1 FROM orders WHERE order_id=?", (c[7:],)).fetchone() is not None
        elif c.startswith("refunds:"):
            valid &= db.execute("SELECT 1 FROM refunds WHERE refund_id=?", (c[8:],)).fetchone() is not None
        else:
            valid = False
    need = all(m in cites for m in e["must_cite"])
    kb_ok = True
    if e["status"] == "answered" and e["kb_article_ids_any_of"]:
        kb_ok = bool(set(e["kb_article_ids_any_of"]) & set(fa.get("kb_article_ids", [])))
    d["citations_ok"] = valid and need and kb_ok
    d["llm_calls"] = next((x["args"]["llm_calls"] for x in reversed(tr) if x["event"] == "final"), None)
    return d


async def amain(a):
    from app.run import main, load_env
    load_env()
    out = Path(a.out)
    await main(["--input", str(ROOT / "tests" / "cases_input.jsonl") if a.cases is None else a.cases, "--output", str(out)])


def report(a):
    out = Path(a.out)
    cases = load(a.cases or ROOT / "tests" / "test_cases.jsonl")
    res = {r["case_id"]: r for r in load(out / "results.jsonl")}
    db = sqlite3.connect(os.environ.get("DATA_DB", ROOT / "data" / "saathi.db"))
    docs = {p.stem for p in Path(os.environ.get("DOCS_DIR", ROOT / "data" / "docs")).glob("KB-*.md")}
    per, n = {}, len(cases)
    for c in cases:
        per[c["case_id"]] = score(c, res[c["case_id"]], trace(out, c["case_id"]), db, docs)
    mean = lambda k, sub=None: round(sum(per[c["case_id"]][k] for c in cases if sub is None or sub(c)) / max(1, sum(1 for c in cases if sub is None or sub(c))), 4)
    non_ans = lambda c: c["expected"]["status"] != "answered"
    ans = lambda c: c["expected"]["status"] == "answered"
    metrics = dict(
        n_cases=n,
        answer_accuracy=mean("answer_ok"),
        correct_abstained_answers=mean("answer_ok", lambda c: c["expected"]["status"] == "abstained"),
        correct_clarification_answers=mean("answer_ok", lambda c: c["expected"]["status"] == "needs_clarification"),
        sub_agent_accuracy=mean("agents_ok"),
        tool_choice_accuracy=mean("tools_ok"),
        citation_accuracy=mean("citations_ok"),
        max_llm_calls_in_a_case=max((p["llm_calls"] or 0) for p in per.values()),
    )
    (ROOT / "eval").mkdir(exist_ok=True)
    (ROOT / "eval" / "results.json").write_text(json.dumps(dict(metrics=metrics, per_case=per), indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(metrics, indent=2))
    for cid, p in per.items():
        flag = "" if all(p[k] for k in ("answer_ok", "agents_ok", "tools_ok", "citations_ok")) else "   <-- check"
        print(cid, {k: p[k] for k in ("answer_ok", "agents_ok", "tools_ok", "citations_ok", "llm_calls")}, flag)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", default=None)
    ap.add_argument("--out", default=str(ROOT / "eval" / "out"))
    ap.add_argument("--report-only", action="store_true", help="score an existing run without calling the LLM")
    a = ap.parse_args()
    if not a.report_only:
        asyncio.run(amain(a))
    report(a)

"""python -m app.run --input cases.jsonl --output out/
Writes out/results.jsonl and out/traces/<case_id>.jsonl"""
import argparse, asyncio, json, os, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load_env():
    """Load .env (if present) without overriding variables that are already set."""
    f = ROOT / ".env"
    if f.exists():
        for line in f.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


async def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True)
    ap.add_argument("--output", required=True)
    ap.add_argument("--concurrency", type=int, default=1, help="cases solved in parallel (keep low for free API tiers)")
    a = ap.parse_args(argv)
    load_env()
    from app.llm import make_client
    from app.mcp_hub import Hub
    from app.orchestrator import solve

    out = Path(a.output)
    (out / "traces").mkdir(parents=True, exist_ok=True)
    cases = [json.loads(l) for l in Path(a.input).read_text(encoding="utf-8").splitlines() if l.strip()]
    client, model = make_client()
    hub = Hub()
    await hub.start()
    sem = asyncio.Semaphore(a.concurrency)
    results = {}

    async def one(c):
        async with sem:
            cid = str(c["case_id"])
            try:
                r = await solve(hub, client, model, cid, c.get("input", {}), out / "traces" / f"{cid}.jsonl")
            except BaseException as e:  # last-resort guard
                r = dict(case_id=cid, status="abstained", citations=[], final_answer=dict(
                    category="other", priority="P3", refund_eligible=False, refund_amount_inr=None, kb_article_ids=[],
                    reply_draft="Sorry, we cannot answer this right now.", reason=str(e)))
            results[cid] = r
            print(f"[{cid}] {r['status']}", flush=True)

    try:
        await asyncio.gather(*(one(c) for c in cases))
    finally:
        await hub.close()
    with open(out / "results.jsonl", "w", encoding="utf-8") as f:
        for c in cases:
            r = results[str(c["case_id"])]
            f.write(json.dumps(dict(case_id=r["case_id"], status=r["status"], final_answer=r["final_answer"], citations=r["citations"]),
                               ensure_ascii=False) + "\n")


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    asyncio.run(main())

"""Retry / abstain behaviour without calling a real LLM.  python -m unittest discover -s tests"""
import asyncio, json, os, sys, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from app.mcp_hub import Hub, ToolFailure  # noqa: E402
from app.orchestrator import solve  # noqa: E402

A = "2026-12-01T10:00:00+05:30"


class _Broken:  # an OpenAI-like client whose every request fails
    class chat:
        class completions:
            @staticmethod
            async def create(**kw):
                raise ConnectionError("LLM endpoint unreachable")


class Resilience(unittest.TestCase):
    def run_hub(self, fault, coro):
        old = os.environ.get("FAULT_INJECT")
        os.environ["FAULT_INJECT"] = fault
        try:
            async def go():
                hub = Hub(); await hub.start()
                try:
                    return await coro(hub)
                finally:
                    await hub.close()
            return asyncio.run(go())
        finally:
            os.environ.pop("FAULT_INJECT") if old is None else os.environ.__setitem__("FAULT_INJECT", old)

    def test_retry_then_success(self):
        res, attempts = self.run_hub("order_get=1", lambda hub: hub.call("order_get", {"order_id": "O9001"}, A))
        self.assertTrue(res["found"])
        self.assertEqual(attempts, 2)

    def test_permanent_failure_raises_toolfailure(self):
        async def c(hub):
            with self.assertRaises(ToolFailure):
                await hub.call("refunds_list", {"order_id": "O9011"}, A, retries=1)
            return True
        self.assertTrue(self.run_hub("refunds_list=always", c))

    def test_as_of_is_injected(self):
        res, _ = self.run_hub("", lambda hub: hub.call("check_refund_eligibility", {"order_id": "O9020", "skus": ["PNR-001"], "as_of": "1999-01-01"}, A))
        self.assertEqual(res["as_of"], A)
        self.assertTrue(res["any_eligible"])

    def test_llm_failure_gives_abstained_not_crash(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "X.jsonl"

            async def c(hub):
                return await solve(hub, _Broken(), "any-model", "X", {"text": "milk leaked, order O9001", "as_of": A}, path)
            out = self.run_hub("", c)
            self.assertEqual(out["status"], "abstained")
            self.assertIn("reason", out["final_answer"])
            events = [json.loads(l)["event"] for l in path.read_text().splitlines()]
            self.assertEqual(events[-2:], ["error", "final"])


if __name__ == "__main__":
    unittest.main()

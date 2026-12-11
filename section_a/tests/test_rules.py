"""Unit tests for the refund rules and the KB search (no LLM). Run: python -m unittest discover -s tests"""
import json, os, sys, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("DATA_DB", str(ROOT / "data" / "saathi.db"))
os.environ.setdefault("DOCS_DIR", str(ROOT / "data" / "docs"))
from mcp_servers import refund_policy as rp, crm_db, helpdesk_kb  # noqa: E402

A = "2026-12-01T10:00:00+05:30"


class Rules(unittest.TestCase):
    def test_perishable_window(self):
        self.assertTrue(rp.check_refund_eligibility("O9020", A, ["PNR-001"])["any_eligible"])      # exactly 48 h
        self.assertFalse(rp.check_refund_eligibility("O9002", A, ["MLK-002"])["any_eligible"])     # 50 h
        self.assertFalse(rp.check_refund_eligibility("O9020", "2026-12-01T10:00:01+05:30", ["PNR-001"])["any_eligible"])

    def test_nonperishable_window(self):
        self.assertTrue(rp.check_refund_eligibility("O9003", A, ["DET-001"])["any_eligible"])
        self.assertFalse(rp.check_refund_eligibility("O9004", A, ["OIL-001"])["any_eligible"])

    def test_coupon_share_and_no_fee_for_partial(self):
        r = rp.compute_refund_amount("O9001", A, ["MLK-001"])
        self.assertEqual(r["total_refund_inr"], 104.31)
        self.assertFalse(r["whole_order_refunded"])

    def test_whole_order_includes_fee_and_gold_instant(self):
        r = rp.compute_refund_amount("O9005", A, [])
        self.assertEqual(r["total_refund_inr"], 695.0)
        self.assertTrue(r["whole_order_refunded"] and r["instant_wallet_refund"])

    def test_mixed_windows_no_fee(self):
        r = rp.compute_refund_amount("O9019", A, ["all"])
        self.assertEqual(r["total_refund_inr"], 335.3)
        self.assertEqual(r["delivery_fee_refunded_inr"], 0.0)

    def test_gold_expiry_boundary(self):
        self.assertFalse(rp.compute_refund_amount("O9006", A, ["SHP-001"])["instant_wallet_refund"])   # expired yesterday
        self.assertTrue(rp.compute_refund_amount("O9007", A, ["CFE-001"])["instant_wallet_refund"])    # valid until today

    def test_escalation(self):
        self.assertTrue(rp.escalation_check("C9009", A, 110)["escalate"])        # 4th refund in 30 days
        self.assertFalse(rp.escalation_check("C9010", A, 175)["escalate"])       # only 2 in window
        self.assertTrue(rp.escalation_check("C9001", A, 5000.01)["escalate"])
        self.assertFalse(rp.escalation_check("C9001", A, 5000)["escalate"])

    def test_unknown_order(self):
        self.assertFalse(rp.check_refund_eligibility("O9999", A)["found"])


class Other(unittest.TestCase):
    def test_crm(self):
        self.assertEqual(crm_db.order_get("O9011")["customer_id"], "C9011")
        self.assertEqual(crm_db.refunds_list(order_id="O9011")["refunds"][0]["refund_id"], "R9011")
        self.assertFalse(crm_db.customer_get("NOPE")["found"])

    def test_kb(self):
        ids = [x["article_id"] for x in helpdesk_kb.kb_search("perishable milk refund 48 hours")["results"]]
        self.assertIn("KB-004", ids)
        self.assertEqual(helpdesk_kb.kb_search("zzzz qqqq")["results"], [])
        self.assertTrue(helpdesk_kb.kb_get_article("KB-001")["found"])


if __name__ == "__main__":
    unittest.main()

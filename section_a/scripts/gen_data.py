"""Generate made-up Saathi Mart data: SQLite DB, 32 KB articles, and the 20 test cases.

Usage: python scripts/gen_data.py            (writes into section_a/data and section_a/tests)
Everything is deterministic (seed 42). Expected answers of the test cases are computed by
`reference_claim`, an independent plain-Python implementation of the refund rules.
"""
import json, random, sqlite3
from pathlib import Path
from datetime import datetime, timedelta, timezone
from pathlib import Path

import sys; sys.path.insert(0, str(Path(__file__).resolve().parent))
from kb_texts import KB

ROOT = Path(__file__).resolve().parent.parent
IST = timezone(timedelta(hours=5, minutes=30))
NOW = datetime(2026, 12, 1, 10, 0, tzinfo=IST)
AS_OF = NOW.isoformat()
rnd = random.Random(42)

# sku, name, perishable, unit price (INR)
CATALOG = [
    ("MLK-001", "Amul Toned Milk 1L", 1, 60), ("MLK-002", "Curd 500g", 1, 50), ("PNR-001", "Paneer 200g", 1, 95),
    ("EGG-001", "Eggs tray of 12", 1, 84), ("BRD-001", "Whole Wheat Bread", 1, 45), ("VEG-001", "Tomato 1kg", 1, 40),
    ("VEG-002", "Onion 1kg", 1, 35), ("VEG-003", "Spinach bunch", 1, 25), ("FRT-001", "Banana 1 dozen", 1, 60),
    ("FRT-002", "Apple 1kg", 1, 180), ("CHK-001", "Chicken curry cut 500g", 1, 210), ("BTR-001", "Butter 100g", 1, 58),
    ("RIC-001", "Basmati Rice 5kg", 0, 600), ("ATA-001", "Atta 10kg", 0, 480), ("OIL-001", "Sunflower Oil 1L", 0, 155),
    ("OIL-002", "Mustard Oil 1L", 0, 170), ("DAL-001", "Toor Dal 1kg", 0, 150), ("SLT-001", "Tata Salt 1kg", 0, 28),
    ("SUG-001", "Sugar 5kg", 0, 230), ("TEA-001", "Tea 500g", 0, 260), ("BIS-001", "Biscuits family pack", 0, 40),
    ("SNK-001", "Namkeen 400g", 0, 95), ("DET-001", "Detergent powder 2kg", 0, 350), ("SOP-001", "Bathing soap 4 pack", 0, 160),
    ("SHP-001", "Shampoo 340ml", 0, 290), ("TPS-001", "Toothpaste 200g", 0, 110), ("DSH-001", "Dishwash liquid 750ml", 0, 135),
    ("CFE-001", "Coffee 200g", 0, 340), ("NDL-001", "Noodles 8 pack", 0, 110), ("JAM-001", "Mixed Fruit Jam 500g", 0, 175),
    ("RIC-002", "Basmati Rice 25kg bag", 0, 2100), ("TIS-001", "Tissue roll 6 pack", 0, 190),
]
BY_SKU = {c[0]: c for c in CATALOG}
FIRST = ["Aarav", "Vivaan", "Aditya", "Sai", "Arjun", "Ishaan", "Rohan", "Kabir", "Neha", "Priya", "Anita", "Sneha", "Pooja",
         "Kavya", "Meera", "Riya", "Sunita", "Rahul", "Amit", "Suresh", "Deepak", "Manoj", "Swati", "Rutuja", "Omkar", "Tanmay"]
LAST = ["Patil", "Deshmukh", "Kulkarni", "Joshi", "Sharma", "Gupta", "Shinde", "Pawar", "More", "Jadhav", "Iyer", "Khan", "Singh", "Naik"]


def iso(dt):
    return dt.astimezone(IST).isoformat(timespec="seconds")


def parse(s):
    d = datetime.fromisoformat(s)
    return d if d.tzinfo else d.replace(tzinfo=IST)


# ------------------------------------------------------------------ reference oracle
def reference_claim(order, items, claimed, tier, tier_until, as_of, prior_refund_dates, refunded_so_far=0.0):
    """Independent implementation of the Saathi rules. claimed = set of skus or None (= whole order)."""
    as_of_dt = parse(as_of)
    if claimed is None:
        claimed = {i["sku"] for i in items}
    subtotal = sum(i["qty"] * i["unit_price_inr"] for i in items)
    delivered = parse(order["delivered_at"])
    hours = (as_of_dt - delivered).total_seconds() / 3600
    total, ok_skus = 0.0, set()
    for it in items:
        if it["sku"] not in claimed:
            continue
        limit = 48 if it["perishable"] else 7 * 24
        if 0 <= hours <= limit:
            line = it["qty"] * it["unit_price_inr"]
            total += line - order["coupon_inr"] * line / subtotal
            ok_skus.add(it["sku"])
    whole = ok_skus == {i["sku"] for i in items}
    if whole:
        total += order["delivery_fee_inr"]
    total = round(min(total, max(0.0, subtotal - order["coupon_inr"] + order["delivery_fee_inr"] - refunded_so_far)), 2)
    if not ok_skus:
        return dict(eligible=False, amount=None, escalate=False, instant=False, priority="P3")
    recent = [d for d in prior_refund_dates if as_of_dt - timedelta(days=30) <= parse(d) <= as_of_dt]
    escalate = total > 5000 or len(recent) >= 3
    gold = tier == "gold" and tier_until and parse(tier_until).date() >= as_of_dt.date()
    return dict(eligible=True, amount=total, escalate=escalate, instant=bool(gold and not escalate),
                priority="P1" if escalate else "P2")


# ------------------------------------------------------------------ build DB
def build():
    customers, orders, items, refunds = [], [], [], []
    rid = [0]

    def add_order(oid, cid, delivered, its, coupon, fee, status="delivered"):
        orders.append(dict(order_id=oid, customer_id=cid, delivered_at=iso(delivered) if delivered else None,
                           status=status, coupon_inr=coupon, delivery_fee_inr=fee))
        for sku, qty in its:
            c = BY_SKU[sku]
            items.append(dict(order_id=oid, sku=sku, name=c[1], perishable=c[2], qty=qty, unit_price_inr=c[3]))

    def add_refund(rid_, oid, amount, created):
        refunds.append(dict(refund_id=rid_, order_id=oid, amount_inr=amount, created_at=iso(created)))

    # bulk random data
    for n in range(150):
        tier = rnd.choices(["gold", "silver", "standard"], [0.2, 0.3, 0.5])[0]
        until = iso(NOW + timedelta(days=rnd.randint(-60, 300))) if tier != "standard" else None
        customers.append(dict(customer_id=f"C{1001 + n}", name=f"{rnd.choice(FIRST)} {rnd.choice(LAST)}", tier=tier,
                              tier_valid_until=until))
    for n in range(450):
        cid = rnd.choice(customers)["customer_id"]
        oid = f"O{1001 + n}"
        status = rnd.choices(["delivered", "cancelled", "out_for_delivery", "placed"], [0.85, 0.07, 0.04, 0.04])[0]
        delivered = NOW - timedelta(hours=rnd.randint(2, 24 * 45)) if status == "delivered" else None
        its = [(s, rnd.randint(1, 3)) for s in rnd.sample([c[0] for c in CATALOG[:-1]], rnd.randint(1, 5))]
        sub = sum(BY_SKU[s][3] * q for s, q in its)
        coupon = rnd.choice([0, 0, 0, 25, 50, 100]) if sub > 300 else 0
        add_order(oid, cid, delivered, its, coupon, rnd.choice([0, 25, 30, 35]), status)
    deliv = [o for o in orders if o["status"] == "delivered"]
    for o in rnd.sample(deliv, 70):
        rid[0] += 1
        d = parse(o["delivered_at"]) + timedelta(hours=rnd.randint(1, 30))
        add_refund(f"R{rid[0]:04d}", o["order_id"], float(rnd.choice([45, 60, 95, 120, 210, 350, 600])), min(d, NOW - timedelta(hours=1)))

    # ---- scenario data for the 20 test cases
    S = {}  # case -> dict

    def cust(cid, name, tier="standard", until=None):
        customers.append(dict(customer_id=cid, name=name, tier=tier, tier_valid_until=until))

    def d(s):
        return parse(s)

    cases = []

    def case(cid, text, order_id=None, claimed=None, cust_id=None, **exp):
        cases.append(dict(case_id=cid, text=text, order_id=order_id, claimed=claimed, cust_id=cust_id, exp=exp))

    # T01 perishable damaged, coupon share, partial claim
    cust("C9001", "Test Customer 01"); add_order("O9001", "C9001", d("2026-11-30T09:00:00+05:30"),
        [("MLK-001", 2), ("BRD-001", 1), ("RIC-001", 1)], 100, 30)
    case("T01", "Hi, my order O9001 arrived yesterday and both milk packets were leaking. Please refund them.", "O9001", {"MLK-001"},
         category="damaged_item", kb=["KB-003", "KB-004", "KB-011", "KB-023"], tools=["check_refund_eligibility", "compute_refund_amount", "escalation_check"])
    # T02 perishable outside 48h
    cust("C9002", "Test Customer 02"); add_order("O9002", "C9002", d("2026-11-29T08:00:00+05:30"), [("MLK-002", 2), ("VEG-001", 1)], 0, 30)
    case("T02", "The curd from order O9002 was sour and spoiled. I want my money back.", "O9002", {"MLK-002"},
         category="damaged_item", kb=["KB-004", "KB-023"], tools=["check_refund_eligibility"])
    # T03 non-perishable 4+ days
    cust("C9003", "Test Customer 03"); add_order("O9003", "C9003", d("2026-11-26T12:00:00+05:30"), [("DET-001", 1), ("SUG-001", 1)], 0, 25)
    case("T03", "Detergent powder in order O9003 came with a torn pack and half of it spilled. Need refund for the detergent.", "O9003", {"DET-001"},
         category="damaged_item", kb=["KB-003", "KB-005", "KB-023"], tools=["check_refund_eligibility", "compute_refund_amount"])
    # T04 non-perishable 8 days
    cust("C9004", "Test Customer 04"); add_order("O9004", "C9004", d("2026-11-23T10:00:00+05:30"), [("OIL-001", 1), ("DAL-001", 2)], 0, 30)
    case("T04", "Sunflower oil bottle in order O9004 was leaking. Please refund.", "O9004", {"OIL-001"},
         category="damaged_item", kb=["KB-005", "KB-003", "KB-023"], tools=["check_refund_eligibility"])
    # T05 gold valid, whole order missing
    cust("C9005", "Test Customer 05", "gold", "2027-06-30T23:59:59+05:30")
    add_order("O9005", "C9005", d("2026-11-30T20:00:00+05:30"), [("VEG-001", 2), ("ATA-001", 1), ("SOP-001", 1)], 60, 35)
    case("T05", "Order O9005 shows delivered but the bag was empty, nothing from my order arrived. Customer ID C9005.", "O9005", None, "C9005",
         category="missing_item", kb=["KB-006", "KB-009", "KB-012"], tools=["check_refund_eligibility", "compute_refund_amount"])
    # T06 gold expired yesterday
    cust("C9006", "Test Customer 06", "gold", "2026-11-30T23:59:59+05:30")
    add_order("O9006", "C9006", d("2026-11-30T11:00:00+05:30"), [("SHP-001", 1), ("TPS-001", 1)], 0, 0)
    case("T06", "Shampoo bottle in order O9006 was cracked at the cap and leaked everywhere. Refund please.", "O9006", {"SHP-001"},
         category="damaged_item", kb=["KB-003", "KB-009", "KB-008"], tools=["customer_get", "check_refund_eligibility"])
    # T07 gold valid until exactly as_of date
    cust("C9007", "Test Customer 07", "gold", "2026-12-01T23:59:59+05:30")
    add_order("O9007", "C9007", d("2026-11-30T15:00:00+05:30"), [("CFE-001", 1), ("TEA-001", 1)], 0, 0)
    case("T07", "Coffee jar from order O9007 had a broken seal and looked used. Refund it please.", "O9007", {"CFE-001"},
         category="damaged_item", kb=["KB-003", "KB-009", "KB-029"], tools=["customer_get", "check_refund_eligibility"])
    # T08 > 5000 escalation
    cust("C9008", "Test Customer 08")
    add_order("O9008", "C9008", d("2026-11-30T18:00:00+05:30"), [("RIC-002", 3)], 0, 0)
    case("T08", "All three 25kg rice bags in O9008 got wet and have fungus. I want a full refund.", "O9008", None,
         category="damaged_item", kb=["KB-013", "KB-003", "KB-030"], tools=["check_refund_eligibility", "escalation_check"])
    # T09 4th refund in 30 days
    cust("C9009", "Test Customer 09")
    for k, (oid, dt) in enumerate([("O9101", "2026-11-05"), ("O9102", "2026-11-15"), ("O9103", "2026-11-25")]):
        add_order(oid, "C9009", d(dt + "T09:00:00+05:30"), [("BIS-001", 1)], 0, 30)
        add_refund(f"R91{k:02d}", oid, 40.0, d(dt + "T12:00:00+05:30"))
    add_order("O9009", "C9009", d("2026-11-30T10:00:00+05:30"), [("NDL-001", 1), ("JAM-001", 1)], 0, 30)
    case("T09", "Noodles pack from O9009 had insects inside. Please refund the noodles.", "O9009", {"NDL-001"},
         category="damaged_item", kb=["KB-014", "KB-003"], tools=["check_refund_eligibility", "escalation_check", "refunds_list"])
    # T10 3rd refund (one older than 30 days) -> not escalated
    cust("C9010", "Test Customer 10")
    for k, (oid, dt) in enumerate([("O9111", "2026-10-20"), ("O9112", "2026-11-10"), ("O9113", "2026-11-20")]):
        add_order(oid, "C9010", d(dt + "T09:00:00+05:30"), [("BIS-001", 1)], 0, 30)
        add_refund(f"R92{k:02d}", oid, 40.0, d(dt + "T12:00:00+05:30"))
    add_order("O9010", "C9010", d("2026-11-30T10:00:00+05:30"), [("NDL-001", 1), ("JAM-001", 1)], 0, 30)
    case("T10", "Jam jar in order O9010 arrived broken with glass pieces. Refund the jam please.", "O9010", {"JAM-001"},
         category="damaged_item", kb=["KB-014", "KB-003"], tools=["check_refund_eligibility", "escalation_check", "refunds_list"])
    # T11 refund status (Hinglish)
    cust("C9011", "Test Customer 11")
    add_order("O9011", "C9011", d("2026-11-27T10:00:00+05:30"), [("DET-001", 1)], 0, 25)
    add_refund("R9011", "O9011", 350.0, d("2026-11-28T10:00:00+05:30"))
    case("T11", "Mera refund abhi tak nahi aaya, order O9011 ka refund kab milega?", "O9011", None,
         category="refund_status", kb=["KB-008", "KB-024"], tools=["refunds_list"], cites=["refunds:R9011"])
    # T12 late delivery
    cust("C9012", "Test Customer 12")
    add_order("O9012", "C9012", d("2026-12-01T09:30:00+05:30"), [("BIS-001", 2), ("TEA-001", 1)], 0, 30)
    case("T12", "My order O9012 came 2 hours late today. Slot was 7-8 AM. What can you do?", "O9012", None,
         category="late_delivery", kb=["KB-001", "KB-022", "KB-002"], tools=["order_get"])
    # T13 Hinglish wrong item
    cust("C9013", "Test Customer 13")
    add_order("O9013", "C9013", d("2026-11-29T22:00:00+05:30"), [("SLT-001", 2), ("SUG-001", 1)], 50, 30)
    case("T13", "Maine Tata salt mangaya tha order O9013 me, lekin kisi aur brand ka namak aa gaya. Galat saman wapas karna hai.", "O9013", {"SLT-001"},
         category="wrong_item", kb=["KB-007", "KB-025"], tools=["check_refund_eligibility", "compute_refund_amount"])
    # T14 whole order standard, coupon+fee
    cust("C9014", "Test Customer 14")
    add_order("O9014", "C9014", d("2026-11-30T12:00:00+05:30"), [("DAL-001", 1), ("TEA-001", 1), ("SOP-001", 2)], 80, 40)
    case("T14", "Rider gave me someone else's bag. None of the items in order O9014 are mine. I want the entire order refunded.", "O9014", None,
         category="wrong_item", kb=["KB-007", "KB-012", "KB-011"], tools=["check_refund_eligibility", "compute_refund_amount"])
    # T15, T16 unclear
    case("T15", "mera order kharab hai", category="other", status="needs_clarification", tools=[], agents=["triage_agent"])
    case("T16", "I need a refund", category="other", status="needs_clarification", tools=[], agents=["triage_agent"])
    # T17 order doesn't exist
    case("T17", "Order O9999 ka saman kharab tha, refund chahiye.", "O9999", {"X"}, status="abstained", tools=["order_get"], agents=["triage_agent", "account_agent"])
    # T18 unanswerable policy question
    case("T18", "What is Saathi Mart's GST registration number and head office address?", status="abstained", tools=["kb_search"], agents=["triage_agent"])
    # T19 mixed windows
    cust("C9019", "Test Customer 19")
    add_order("O9019", "C9019", d("2026-11-27T10:00:00+05:30"), [("EGG-001", 1), ("SHP-001", 1), ("BIS-001", 3)], 90, 30)
    case("T19", "Everything in order O9019 was damaged because of heavy rain, please refund all items.", "O9019", None,
         category="damaged_item", kb=["KB-004", "KB-005", "KB-012"], tools=["check_refund_eligibility", "compute_refund_amount"])
    # T20 exact 48h boundary
    cust("C9020", "Test Customer 20")
    add_order("O9020", "C9020", d("2026-11-29T10:00:00+05:30"), [("PNR-001", 1), ("BTR-001", 1)], 0, 30)
    case("T20", "Paneer in order O9020 smelled bad when opened. Refund the paneer please.", "O9020", {"PNR-001"},
         category="damaged_item", kb=["KB-004", "KB-003", "KB-019"], tools=["check_refund_eligibility"])
    return customers, orders, items, refunds, cases


def main():
    customers, orders, items, refunds, cases = build()
    db_path = ROOT / "data" / "saathi.db"
    db_path.unlink(missing_ok=True)
    con = sqlite3.connect(db_path)
    con.executescript("""
    CREATE TABLE customers(customer_id TEXT PRIMARY KEY, name TEXT, tier TEXT, tier_valid_until TEXT);
    CREATE TABLE orders(order_id TEXT PRIMARY KEY, customer_id TEXT, delivered_at TEXT, status TEXT, coupon_inr REAL, delivery_fee_inr REAL);
    CREATE TABLE order_items(order_id TEXT, sku TEXT, name TEXT, perishable INTEGER, qty INTEGER, unit_price_inr REAL);
    CREATE TABLE refunds(refund_id TEXT PRIMARY KEY, order_id TEXT, amount_inr REAL, created_at TEXT);
    CREATE INDEX ix_o_c ON orders(customer_id); CREATE INDEX ix_i_o ON order_items(order_id); CREATE INDEX ix_r_o ON refunds(order_id);
    """)
    for t, rows in [("customers", customers), ("orders", orders), ("order_items", items), ("refunds", refunds)]:
        cols = list(rows[0].keys())
        con.executemany(f"INSERT INTO {t}({','.join(cols)}) VALUES({','.join('?' * len(cols))})", [tuple(r[c] for c in cols) for r in rows])
    con.commit()

    # KB docs
    docs = ROOT / "data" / "docs"
    for f in docs.glob("KB-*.md"):
        f.unlink()
    for i, (title, body) in enumerate(KB, 1):
        (docs / f"KB-{i:03d}.md").write_text(f"# {title}\n\n{body}\n", encoding="utf-8")

    # test cases with expected answers computed by the reference oracle
    cmap = {c["customer_id"]: c for c in customers}
    omap = {o["order_id"]: o for o in orders}
    out = []
    for c in cases:
        e = c["exp"]
        exp = dict(status=e.get("status", "answered"), category=e.get("category"), kb_article_ids_any_of=e.get("kb", []),
                   expected_tools=e.get("tools", []), expected_agents=e.get("agents"), must_cite=[])
        if c["order_id"] in omap:
            o = omap[c["order_id"]]
            its = [i for i in items if i["order_id"] == o["order_id"]]
            cu = cmap[o["customer_id"]]
            prior = [r["created_at"] for r in refunds if omap[r["order_id"]]["customer_id"] == cu["customer_id"]]
            so_far = sum(r["amount_inr"] for r in refunds if r["order_id"] == o["order_id"])
            exp["must_cite"].append(f"orders:{o['order_id']}")
            if exp["category"] == "refund_status":
                exp.update(refund_eligible=False, refund_amount_inr=None, priority="P3")
            elif exp["category"] == "late_delivery":
                exp.update(refund_eligible=False, refund_amount_inr=None, priority="P3")
            else:
                r = reference_claim(o, its, c["claimed"], cu["tier"], cu["tier_valid_until"], AS_OF, prior, so_far)
                exp.update(refund_eligible=r["eligible"], refund_amount_inr=r["amount"], priority=r["priority"],
                           reference=dict(escalate=r["escalate"], instant_wallet=r["instant"]))
            if exp["category"] == "refund_status":
                exp["must_cite"] += e.get("cites", [])
        elif exp["status"] != "answered":
            exp.update(refund_eligible=False, refund_amount_inr=None, priority="P3")
        exp["expected_agents"] = exp["expected_agents"] or (
            ["triage_agent", "account_agent"] if exp.get("category") in ("late_delivery", "refund_status")
            else ["triage_agent", "account_agent", "policy_agent"])
        out.append(dict(case_id=c["case_id"], input=dict(text=c["text"], as_of=AS_OF), expected=exp))
    tests = ROOT / "tests"
    (tests / "test_cases.jsonl").write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in out) + "\n", encoding="utf-8")
    (tests / "cases_input.jsonl").write_text(
        "\n".join(json.dumps(dict(case_id=x["case_id"], input=x["input"]), ensure_ascii=False) for x in out) + "\n", encoding="utf-8")
    n = sum(len(r) for r in (customers, orders, items, refunds))
    print(f"rows={n} (customers={len(customers)} orders={len(orders)} items={len(items)} refunds={len(refunds)}), kb={len(KB)}, cases={len(out)}")
    for x in out:
        e = x["expected"]
        print(x["case_id"], e["status"], e.get("priority"), e.get("refund_eligible"), e.get("refund_amount_inr"), e.get("reference"))


if __name__ == "__main__":
    main()

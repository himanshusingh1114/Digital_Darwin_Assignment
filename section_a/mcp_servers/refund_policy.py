"""MCP server: refund_policy  (check_refund_eligibility, compute_refund_amount, escalation_check).

Rules (from the assignment):
 * perishable items: refund within 48 h of delivered_at (inclusive); other items: within 7 days (inclusive); both measured to as_of
 * coupon discount is shared across items in proportion to their price (qty * unit_price)
 * delivery fee is refunded only when the whole order is refunded (every item claimed and eligible)
 * gold member with tier_valid_until on/after the as_of date -> instant wallet refund
 * claim > Rs 5,000 or 4th refund for the customer in the 30 days before as_of -> escalate
Extra choices (documented in README): amount is capped at what is left on the order after earlier refunds; orders that are not 'delivered' are not refundable.
"""
from datetime import timedelta
from mcp.server.mcpserver import MCPServer
from mcp_servers.common import db, parse_dt, as_of_dt, maybe_fault

mcp = MCPServer("refund_policy")
ESCALATION_LIMIT_INR = 5000
PERISHABLE_H, OTHER_H = 48, 7 * 24


def _load(order_id):
    with db() as con:
        o = con.execute("SELECT * FROM orders WHERE order_id=?", (order_id.strip(),)).fetchone()
        if not o:
            return None, None, None
        items = [dict(r) for r in con.execute("SELECT * FROM order_items WHERE order_id=?", (o["order_id"],))]
        so_far = con.execute("SELECT COALESCE(SUM(amount_inr),0) FROM refunds WHERE order_id=?", (o["order_id"],)).fetchone()[0]
    return dict(o), items, so_far


def _claimed(items, skus):
    """skus: list of SKU codes, or empty/['all'] meaning the whole order."""
    wanted = {s.strip().upper() for s in (skus or []) if s}
    if not wanted or "ALL" in wanted:
        return list(items), []
    chosen = [i for i in items if i["sku"].upper() in wanted]
    unknown = sorted(wanted - {i["sku"].upper() for i in chosen})
    return chosen, unknown


def _eligibility(o, items, skus, as_of):
    chosen, unknown = _claimed(items, skus)
    now = as_of_dt(as_of)
    rows = []
    for it in chosen:
        if o["status"] != "delivered" or not o["delivered_at"]:
            rows.append(dict(sku=it["sku"], eligible=False, reason=f"order status is '{o['status']}', not delivered"))
            continue
        hours = (now - parse_dt(o["delivered_at"])).total_seconds() / 3600
        limit = PERISHABLE_H if it["perishable"] else OTHER_H
        ok = 0 <= hours <= limit
        rows.append(dict(sku=it["sku"], name=it["name"], perishable=bool(it["perishable"]), hours_since_delivery=round(hours, 2),
                         window_hours=limit, eligible=ok,
                         reason="within window" if ok else f"outside {limit}h window ({hours:.1f}h since delivery)"))
    return rows, unknown, chosen


@mcp.tool()
def check_refund_eligibility(order_id: str, as_of: str, skus: list[str] | None = None) -> dict:
    """Check which items of an order can be refunded at time as_of (ISO-8601). skus = SKU codes the customer claims
    (omit or ['all'] for the whole order). Returns per-item eligibility with hours since delivery and the window."""
    maybe_fault("check_refund_eligibility")
    o, items, _ = _load(order_id)
    if not o:
        return dict(found=False, order_id=order_id)
    rows, unknown, chosen = _eligibility(o, items, skus, as_of)
    return dict(found=True, order_id=o["order_id"], customer_id=o["customer_id"], as_of=as_of, items=rows, unknown_skus=unknown,
                any_eligible=any(r["eligible"] for r in rows), all_eligible=bool(rows) and all(r["eligible"] for r in rows))


@mcp.tool()
def compute_refund_amount(order_id: str, as_of: str, skus: list[str] | None = None) -> dict:
    """Compute the refund in INR for the claimed items that are eligible at as_of: item price minus its proportional coupon share;
    delivery fee added only if the whole order is refunded. Also says whether the refund is an instant wallet refund (valid gold member)."""
    maybe_fault("compute_refund_amount")
    o, items, so_far = _load(order_id)
    if not o:
        return dict(found=False, order_id=order_id)
    rows, unknown, chosen = _eligibility(o, items, skus, as_of)
    subtotal = sum(i["qty"] * i["unit_price_inr"] for i in items)
    ok = {r["sku"] for r in rows if r["eligible"]}
    lines, total = [], 0.0
    for it in chosen:
        if it["sku"] not in ok:
            continue
        line = it["qty"] * it["unit_price_inr"]
        share = o["coupon_inr"] * line / subtotal if subtotal else 0.0
        lines.append(dict(sku=it["sku"], line_total_inr=line, coupon_share_inr=round(share, 2), refund_inr=round(line - share, 2)))
        total += line - share
    whole = ok == {i["sku"] for i in items} and bool(ok)
    fee = o["delivery_fee_inr"] if whole else 0.0
    total += fee
    remaining = max(0.0, subtotal - o["coupon_inr"] + o["delivery_fee_inr"] - so_far)
    final = round(min(total, remaining), 2) if ok else 0.0
    with db() as con:
        c = con.execute("SELECT tier, tier_valid_until FROM customers WHERE customer_id=?", (o["customer_id"],)).fetchone()
    gold = bool(c and c["tier"] == "gold" and c["tier_valid_until"]
                and parse_dt(c["tier_valid_until"], True).date() >= as_of_dt(as_of).date())
    return dict(found=True, order_id=o["order_id"], customer_id=o["customer_id"], items=lines, whole_order_refunded=whole,
                delivery_fee_refunded_inr=fee, coupon_inr=o["coupon_inr"], already_refunded_inr=so_far,
                total_refund_inr=final, instant_wallet_refund=gold, refund_method="instant_wallet" if gold else "original_payment_method")


@mcp.tool()
def escalation_check(customer_id: str, as_of: str, amount_inr: float) -> dict:
    """Decide if a refund claim must be escalated: amount above Rs 5,000, or this would be the 4th refund for the customer
    in the 30 days before as_of (i.e. 3 or more refunds already in that window)."""
    maybe_fault("escalation_check")
    now = as_of_dt(as_of)
    start = now - timedelta(days=30)
    with db() as con:
        rows = con.execute("SELECT r.refund_id, r.created_at FROM refunds r JOIN orders o USING(order_id) WHERE o.customer_id=?",
                           (customer_id.strip(),)).fetchall()
    recent = [r["refund_id"] for r in rows if start <= parse_dt(r["created_at"]) <= now]
    reasons = []
    if amount_inr > ESCALATION_LIMIT_INR:
        reasons.append(f"amount {amount_inr} above Rs {ESCALATION_LIMIT_INR}")
    if len(recent) >= 3:
        reasons.append(f"{len(recent) + 1}th refund in 30 days ({len(recent)} already: {', '.join(recent)})")
    return dict(customer_id=customer_id, escalate=bool(reasons), reasons=reasons, refunds_last_30d=len(recent), recent_refund_ids=recent)


if __name__ == "__main__":
    mcp.run(transport="stdio")

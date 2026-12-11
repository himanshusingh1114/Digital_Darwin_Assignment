"""MCP server: crm_db  (customer_get, orders_list, order_get, refunds_list). Read-only SQLite from DATA_DB."""
from mcp.server.mcpserver import MCPServer
from mcp_servers.common import db, maybe_fault

mcp = MCPServer("crm_db")


@mcp.tool()
def customer_get(customer_id: str) -> dict:
    """Get a customer: name, tier (gold/silver/standard) and tier_valid_until."""
    maybe_fault("customer_get")
    with db() as con:
        r = con.execute("SELECT * FROM customers WHERE customer_id=?", (customer_id.strip(),)).fetchone()
    return dict(found=True, **dict(r)) if r else dict(found=False, customer_id=customer_id)


@mcp.tool()
def orders_list(customer_id: str, limit: int = 10) -> dict:
    """List a customer's most recent orders (order_id, delivered_at, status, coupon_inr, delivery_fee_inr)."""
    maybe_fault("orders_list")
    with db() as con:
        rows = con.execute("SELECT * FROM orders WHERE customer_id=? ORDER BY delivered_at DESC LIMIT ?",
                           (customer_id.strip(), max(1, min(limit, 50)))).fetchall()
    return dict(customer_id=customer_id, count=len(rows), orders=[dict(r) for r in rows])


@mcp.tool()
def order_get(order_id: str) -> dict:
    """Get one order with its line items (sku, name, perishable, qty, unit_price_inr), customer_id, delivered_at, coupon and delivery fee."""
    maybe_fault("order_get")
    with db() as con:
        o = con.execute("SELECT * FROM orders WHERE order_id=?", (order_id.strip(),)).fetchone()
        if not o:
            return dict(found=False, order_id=order_id)
        items = [dict(r) for r in con.execute("SELECT sku,name,perishable,qty,unit_price_inr FROM order_items WHERE order_id=?", (o["order_id"],))]
    return dict(found=True, **dict(o), items=items)


@mcp.tool()
def refunds_list(order_id: str = "", customer_id: str = "") -> dict:
    """List refunds (refund_id, order_id, amount_inr, created_at) for an order_id or for all orders of a customer_id."""
    maybe_fault("refunds_list")
    with db() as con:
        if order_id:
            rows = con.execute("SELECT * FROM refunds WHERE order_id=? ORDER BY created_at", (order_id.strip(),)).fetchall()
        elif customer_id:
            rows = con.execute("SELECT r.* FROM refunds r JOIN orders o USING(order_id) WHERE o.customer_id=? ORDER BY r.created_at",
                               (customer_id.strip(),)).fetchall()
        else:
            return dict(error="give order_id or customer_id")
    return dict(count=len(rows), refunds=[dict(r) for r in rows])


if __name__ == "__main__":
    mcp.run(transport="stdio")

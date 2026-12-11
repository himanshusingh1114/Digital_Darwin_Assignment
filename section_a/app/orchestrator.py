"""Orchestrator: plan -> delegate to triage / account / policy sub-agents (JSON messages) -> combine -> final answer."""
import json, re

from app.agents import ACCOUNT, POLICY, TRIAGE, run_agent
from app.llm import CaseLLM, extract_json
from app.mcp_hub import ToolFailure
from app.trace import Timer, Tracer

CATEGORIES = {"late_delivery", "damaged_item", "missing_item", "wrong_item", "refund_status", "other"}
CLAIM_CATS = {"damaged_item", "missing_item", "wrong_item"}

PLAN = ("You are the orchestrator of a support system for Saathi Mart (Pune grocery delivery). Customers write in English or Hinglish.\n"
        "Make a plan for this message. Sub-agents: triage_agent (category + help articles), account_agent (customer/order/refund lookup), "
        "policy_agent (refund eligibility, amount, escalation).\n"
        "Extract ids exactly as written (order ids look like O1023, customer ids like C1001). "
        "needs_clarification=true when the message is too unclear to act on: it names no order id and no customer id although it is about a specific "
        "order, or it does not say what is wrong. General policy questions need no ids. Write one short clarification_question in the customer's language.\n"
        'JSON only: {"language": "english"|"hinglish", "order_ids": [str], "customer_id": str|null, "intent": "refund_claim"|"refund_status"|"late_delivery"|"info"|"unclear", '
        '"needs_clarification": bool, "clarification_question": str|null, "plan": [{"agent": str, "goal": str}]}')

REPLY = ("Write the customer reply for Saathi Mart support. Maximum 80 words. Same language as the customer (English or Hinglish). Polite and specific. "
         "Use ONLY the facts given; never invent amounts, dates or policies. If a refund amount is given, state it in rupees. "
         "If instant_wallet is true say it goes to the wallet instantly, else say 3 to 5 working days to the original payment method. "
         "If escalated, say a senior agent will review within 24 hours. If not eligible, explain the window rule from the facts. "
         "If status is abstained, say honestly that you do not have this information and a human agent will follow up. "
         'JSON only: {"reply_draft": str}')


class Case:
    """Per-case context shared by the orchestrator and sub-agents."""

    def __init__(self, hub, llm: CaseLLM, tracer: Tracer, as_of):
        self.hub, self.llm, self.tracer, self.as_of = hub, llm, tracer, as_of
        self.category = "other"
        self.notes = []      # shared case notes (agent, note)
        self.tool_log = []   # (agent, tool, args, result)

    def note(self, agent, text):
        self.notes.append(dict(agent=agent, note=text))

    async def call_tool(self, agent, tool, args):
        self.tracer.log(agent, "tool_call", tool, args, "started")
        try:
            with Timer() as t:
                res, attempts = await self.hub.call(tool, args, self.as_of)
        except ToolFailure as e:
            self.tracer.log(agent, "error", tool, args, "failed", 0)
            raise
        self.tracer.log(agent, "tool_result", tool, {"attempts": attempts, "result": res}, "ok", t.ms)
        self.tool_log.append((agent, tool, args, res))
        return res

    def results(self, tool):
        return [r for _, t, _, r in self.tool_log if t == tool]


class Abstain(Exception):
    pass


def words100(text, limit=100):
    w = text.split()
    if len(w) <= limit:
        return text.strip()
    cut = " ".join(w[:limit])
    m = max(cut.rfind(". "), cut.rfind("? "), cut.rfind("! "))
    return (cut[:m + 1] if m > 40 else cut).strip()


async def delegate(ctx, to, goal, inputs):
    ctx.tracer.log("orchestrator", "delegate", None, dict(**{"from": "orchestrator"}, to=to, goal=goal, inputs=inputs))


async def solve(hub, client, model, case_id, inp, trace_path):
    tracer = Tracer(trace_path)
    text, as_of = inp.get("text", ""), inp.get("as_of")
    if not as_of:
        from datetime import datetime, timedelta, timezone
        as_of = datetime.now(timezone(timedelta(hours=5, minutes=30))).isoformat(timespec="seconds")
    ctx = Case(hub, CaseLLM(client, model), tracer, as_of)
    out = dict(case_id=case_id, status="abstained", final_answer=None, citations=[])
    try:
        out = await _solve(ctx, case_id, text)
    except Exception as e:  # one failure must never crash the run -> abstained with a reason
        reason = str(e) if isinstance(e, Abstain) else f"{type(e).__name__}: {e}"
        tracer.log("orchestrator", "error", None, dict(reason=reason), "abstained")
        reply = await _reply(ctx, text, dict(status="abstained", reason=reason[:200])) if ctx.llm.remaining > 0 and not isinstance(e, ToolFailure) and "LLM request failed" not in reason \
            else "Sorry, we cannot answer this right now. A human support agent will contact you soon."
        out = dict(case_id=case_id, status="abstained", citations=[], final_answer=dict(
            category=ctx.category, priority="P3", refund_eligible=False, refund_amount_inr=None, kb_article_ids=[],
            reply_draft=words100(reply), reason=reason))
    tracer.log("orchestrator", "final", None, dict(status=out["status"], final_answer=out["final_answer"], citations=out["citations"],
                                                     llm_calls=ctx.llm.used, models=ctx.llm.models_used, notes=ctx.notes))
    tracer.close()
    return out


async def _solve(ctx, case_id, text):
    # 1) plan -------------------------------------------------------------------------------------------
    with Timer() as t:
        msg = await ctx.llm.chat([{"role": "system", "content": PLAN},
                                  {"role": "user", "content": json.dumps(dict(message=text, as_of=ctx.as_of), ensure_ascii=False)}], json_mode=True)
    plan = extract_json(msg.content)
    ctx.tracer.log("orchestrator", "plan", None, plan, "ok", t.ms)
    ctx.note("orchestrator", f"intent={plan.get('intent')} orders={plan.get('order_ids')} customer={plan.get('customer_id')}")
    order_ids = [o for o in (plan.get("order_ids") or []) if o]
    customer_id = plan.get("customer_id")

    # 2) triage (always) ----------------------------------------------------------------------------------
    goal = "Find the category and the relevant help articles"
    await delegate(ctx, "triage_agent", goal, dict(text=text))
    triage = await run_agent(ctx, "triage_agent", TRIAGE, goal, dict(text=text), ["helpdesk_kb"], 2)
    category = triage.get("category") if triage.get("category") in CATEGORIES else "other"
    seen_kb = set()
    for r in ctx.results("kb_search"):
        seen_kb |= {x["article_id"] for x in r.get("results", [])}
    for r in ctx.results("kb_get_article"):
        if r.get("found"):
            seen_kb.add(r["article_id"])
    kb_ids = [k for k in dict.fromkeys(triage.get("kb_article_ids") or []) if k in seen_kb]
    if triage.get("kb_relevant") is False:
        kb_ids = []
    ctx.category = category
    ctx.note("triage_agent", f"category={category} kb={kb_ids}")

    unclear = bool(plan.get("needs_clarification")) or plan.get("intent") == "unclear"
    facts = dict(category=category)
    acct, pol = {}, {}

    if not unclear and (order_ids or customer_id):
        # 3) account lookup -------------------------------------------------------------------------------
        inputs = dict(text=text, order_ids=order_ids, customer_id=customer_id, category=category)
        goal = "Look up the customer, the order(s), their items and refunds; map the claimed items to SKUs"
        await delegate(ctx, "account_agent", goal, inputs)
        try:
            acct = await run_agent(ctx, "account_agent", ACCOUNT, goal, inputs, ["crm_db"], 3)
        except ToolFailure:
            raise
        except Exception as e:  # LLM trouble inside the account agent: look the facts up directly (traced as orchestrator)
            ctx.tracer.log("account_agent", "error", None, dict(reason=f"{type(e).__name__}: {e}"[:300]), "recovered")
            acct = await _direct_account(ctx, order_ids, customer_id)
        ctx.note("account_agent", json.dumps({k: acct.get(k) for k in ("found", "order_id", "claim_scope", "ambiguity")}))
        known_order = next((r for r in ctx.results("order_get") if r.get("found")), None)
        if not acct.get("found") or not known_order:
            raise Abstain(f"order/customer not found in the CRM (looked for {order_ids or customer_id})")
        if acct.get("ambiguity") or (category in CLAIM_CATS and acct.get("claim_scope") == "unknown"):
            unclear = True
            plan["clarification_question"] = plan.get("clarification_question") or (
                "Which item(s) in the order are affected? Please tell us the item name(s).")
        elif category in CLAIM_CATS or plan.get("intent") == "refund_claim":
            # 4) policy ---------------------------------------------------------------------------------
            order = known_order
            valid = {i["sku"] for i in order["items"]}
            skus = [s for s in (acct.get("claimed_skus") or []) if s in valid] if acct.get("claim_scope") != "all" else []
            inputs = dict(order_id=order["order_id"], customer_id=order["customer_id"], claimed_skus=skus or ["all"],
                          claim_scope=acct.get("claim_scope"))
            goal = "Check refund eligibility, amount and escalation for the claim"
            await delegate(ctx, "policy_agent", goal, inputs)
            try:
                pol = await run_agent(ctx, "policy_agent", POLICY, goal, inputs, ["refund_policy"], max(1, ctx.llm.remaining - 1),
                                      summary_required=False)
            except ToolFailure:
                raise
            except Exception as e:  # LLM trouble inside the policy agent: the verified path below calls the tools itself
                ctx.tracer.log("policy_agent", "error", None, dict(reason=f"{type(e).__name__}: {e}"[:300]), "recovered")
                pol = {"incomplete": True}
            ctx.note("policy_agent", json.dumps(pol))
            pol = await _verified_policy(ctx, order, skus, pol)

    # 5) combine ------------------------------------------------------------------------------------------
    order_id = (acct or {}).get("order_id")
    citations = list(kb_ids)
    if acct.get("found"):
        order_ids_found = [r["order_id"] for r in ctx.results("order_get") if r.get("found")]
        citations += [f"orders:{o}" for o in dict.fromkeys(order_ids_found)]
        refs = [x["refund_id"] for r in ctx.results("refunds_list") for x in r.get("refunds", [])]
        refs += [x for r in ctx.results("escalation_check") for x in r.get("recent_refund_ids", [])]
        citations += [f"refunds:{r}" for r in dict.fromkeys(refs)]

    if unclear:
        status = "needs_clarification"
        facts.update(status=status, question=plan.get("clarification_question"))
        final = dict(category=category, priority="P3", refund_eligible=False, refund_amount_inr=None, kb_article_ids=[],
                     reply_draft=words100(plan.get("clarification_question") or "Could you share your order ID and what went wrong?"))
        return dict(case_id=case_id, status=status, final_answer=final, citations=[])

    if not acct and not kb_ids:
        raise Abstain("no relevant help article and no account facts: the answer is not available")

    status = "answered"
    eligible = bool(pol.get("refund_eligible"))
    amount = pol.get("refund_amount_inr") if eligible else None
    escalate = bool(pol.get("escalate"))
    priority = "P1" if escalate else ("P2" if eligible else "P3")
    facts.update(status=status, refund_eligible=eligible, refund_amount_inr=amount, escalated=escalate,
                 instant_wallet=bool(pol.get("instant_wallet")) and not escalate, reasons=pol.get("reasons"),
                 kb=kb_ids, order_id=order_id, refunds=[c for c in citations if c.startswith("refunds:")])
    final = dict(category=category, priority=priority, refund_eligible=eligible,
                 refund_amount_inr=amount, kb_article_ids=kb_ids, reply_draft=await _reply(ctx, text, facts))
    return dict(case_id=case_id, status=status, final_answer=final, citations=citations)


async def _direct_account(ctx, order_ids, customer_id):
    """Fallback when the account agent's LLM fails: plain CRM lookups. Item mapping is unknown, so a damage claim
    will lead to a clarification question rather than a guess."""
    if not order_ids and customer_id:
        lst = await ctx.call_tool("orchestrator", "orders_list", dict(customer_id=customer_id))
        order_ids = [o["order_id"] for o in lst.get("orders", [])]
        if len(order_ids) != 1:
            return dict(found=bool(order_ids), customer_id=customer_id, order_id=None, claim_scope="unknown",
                        ambiguity="Which order is this about? Please share the order ID." if order_ids else None)
    for oid in order_ids:
        o = await ctx.call_tool("orchestrator", "order_get", dict(order_id=oid))
        if o.get("found"):
            r = await ctx.call_tool("orchestrator", "refunds_list", dict(order_id=oid))
            return dict(found=True, order_id=o["order_id"], customer_id=o["customer_id"], status=o["status"],
                        delivered_at=o["delivered_at"], claim_scope="unknown", claimed_skus=[],
                        refund_ids=[x["refund_id"] for x in r.get("refunds", [])], ambiguity=None)
    return dict(found=False)


def _latest(ctx, tool, ok):
    for _, t, a, r in reversed(ctx.tool_log):
        if t == tool and ok(a, r):
            return r
    return None


async def _verified_policy(ctx, order, skus, pol):
    """Build the policy facts from what the policy tools actually returned (not from the LLM's summary).
    If the policy agent skipped a needed tool or called it for the wrong items, the orchestrator calls it itself
    (safety net, traced under 'orchestrator')."""
    intended = set(skus) or {i["sku"] for i in order["items"]}
    args = dict(order_id=order["order_id"], skus=skus)

    def same_claim(a, r):
        got = {x.upper() for x in (a.get("skus") or [])} or {i["sku"].upper() for i in order["items"]}
        return a.get("order_id") == order["order_id"] and got == {x.upper() for x in intended}

    elig = _latest(ctx, "check_refund_eligibility", lambda a, r: r.get("found") and same_claim(a, r)) \
        or await ctx.call_tool("orchestrator", "check_refund_eligibility", args)
    if not elig.get("any_eligible"):
        return dict(refund_eligible=False, refund_amount_inr=None, escalate=False, instant_wallet=False,
                    reasons=[i["reason"] for i in elig.get("items", []) if not i["eligible"]])
    comp = _latest(ctx, "compute_refund_amount", lambda a, r: r.get("found") and same_claim(a, r)) \
        or await ctx.call_tool("orchestrator", "compute_refund_amount", args)
    amount = comp["total_refund_inr"]
    esc = _latest(ctx, "escalation_check", lambda a, r: a.get("customer_id") == order["customer_id"]
                  and abs(float(a.get("amount_inr", -1)) - amount) < 0.01) \
        or await ctx.call_tool("orchestrator", "escalation_check", dict(customer_id=order["customer_id"], amount_inr=amount))
    escalate = bool(esc.get("escalate")) or amount > 5000
    return dict(refund_eligible=amount > 0, refund_amount_inr=amount if amount > 0 else None, escalate=escalate,
                instant_wallet=bool(comp.get("instant_wallet_refund")),
                reasons=(esc.get("reasons") or []) + [i["reason"] for i in elig.get("items", []) if not i["eligible"]])


async def _reply(ctx, text, facts):
    try:
        if ctx.llm.remaining < 1:
            raise RuntimeError("no budget")
        msg = await ctx.llm.chat([{"role": "system", "content": REPLY},
                                  {"role": "user", "content": json.dumps(dict(customer_message=text, facts=facts), ensure_ascii=False)}], json_mode=True)
        return words100(str(extract_json(msg.content)["reply_draft"]))
    except Exception:
        amt = facts.get("refund_amount_inr")
        if facts.get("refund_eligible"):
            return f"Your refund of Rs {amt} is approved" + (" and is being reviewed by a senior agent within 24 hours." if facts.get("escalated") else ".")
        return "We have checked your order. This claim is not eligible under our refund window rules."

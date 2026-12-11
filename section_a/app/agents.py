"""Sub-agents. Each is an LLM tool-calling loop over the MCP tools of its own servers; the LLM picks the tools."""
import json

from app.llm import extract_json
from app.mcp_hub import ToolFailure
from app.trace import Timer

TRIAGE = ("You are triage_agent for Saathi Mart (Pune grocery delivery) support. Read the customer message (English or Hinglish).\n"
          "Decide the category: late_delivery | damaged_item | missing_item | wrong_item | refund_status | other.\n"
          "Use your help-article tools to find the article(s) that answer this problem. Only report article ids that your tools returned. "
          "If no article is relevant, return an empty list and kb_relevant=false. Never guess.\n"
          'Reply with JSON only: {"category": str, "language": "english"|"hinglish", "kb_article_ids": [str], "kb_relevant": bool, "summary": str}')

ACCOUNT = ("You are account_agent. Use your CRM tools to look up the customer, orders and refunds the case needs. "
           "Check that the order exists. If only a customer id is given, list their orders. Load the order lines (sku, name, qty, perishable). "
           "Map what the customer says is damaged/missing/wrong to SKU codes of that order. "
           'claim_scope is "all" if the whole order is claimed, "some" if specific items are named, "unknown" if the message does not say which items. '
           "If the customer asked about refund status, list the refunds of the order. Report only facts returned by tools.\n"
           'Reply with JSON only: {"found": bool, "order_id": str|null, "customer_id": str|null, "tier": str|null, "tier_valid_until": str|null, '
           '"status": str|null, "delivered_at": str|null, "claim_scope": "all"|"some"|"unknown", "claimed_skus": [str], '
           '"order_items": [{"sku": str, "name": str}], "refund_ids": [str], "ambiguity": str|null}')

POLICY = ("You are policy_agent. Decide with your refund-policy tools whether the claimed items can be refunded and how much. "
          "Check eligibility for the claimed SKUs (empty list / ['all'] = whole order), compute the refund amount for them, and check whether the claim "
          "must be escalated (use the customer id and the computed amount). Report only numbers returned by tools; never calculate yourself.\n"
          'Reply with JSON only: {"refund_eligible": bool, "refund_amount_inr": number|null, "escalate": bool, "instant_wallet": bool, "reasons": [str]}')


def _short(obj, n=3500):
    s = json.dumps(obj, ensure_ascii=False, default=str)
    return s if len(s) <= n else s[:n] + "...(truncated)"


async def run_agent(ctx, name, system, goal, inputs, servers, max_llm_calls, summary_required=True):
    """ctx: Case context (llm, hub, tracer, notes, as_of, tool_log). Returns the agent's JSON dict.

    The LLM chooses the tools. When the agent runs out of LLM calls it gets one clean final call (no tools, no tool-call
    history, only a digest of the tool results) so the model cannot try to call another tool. With summary_required=False
    (policy agent) no final call is spent: the orchestrator reads the numbers straight from the tool results."""
    tools = ctx.hub.openai_tools(servers)
    user = json.dumps(dict(goal=goal, inputs=inputs, shared_notes=ctx.notes, as_of=ctx.as_of), ensure_ascii=False)
    messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    digest = []  # (tool, args, result) seen by this agent
    for i in range(max_llm_calls):
        last = i == max_llm_calls - 1 or ctx.llm.remaining <= 1
        if last and i > 0:
            if not summary_required:
                return {"incomplete": True}
            msg = await ctx.llm.chat([{"role": "system", "content": system}, {"role": "user", "content": user + "\n\nTool results:\n" + _short(
                [dict(tool=t, args=a, result=r) for t, a, r in digest], 9000) + "\n\nNow reply with the final JSON only."}], json_mode=True)
            return extract_json(msg.content)
        msg = await ctx.llm.chat(messages, tools=None if last else tools, json_mode=last)
        calls = [] if last else (msg.tool_calls or [])
        if not calls:
            try:
                return extract_json(msg.content)
            except ValueError as e:
                if ctx.llm.remaining > 1 and i < max_llm_calls - 1:
                    messages += [{"role": "assistant", "content": msg.content or ""}, {"role": "user", "content": f"Invalid: {e}. Reply with the JSON only."}]
                    continue
                if not summary_required:
                    return {"incomplete": True}
                raise
        messages.append({"role": "assistant", "content": msg.content or "", "tool_calls": [
            {"id": c.id, "type": "function", "function": {"name": c.function.name, "arguments": c.function.arguments or "{}"}} for c in calls]})
        for c in calls:
            try:
                args = json.loads(c.function.arguments or "{}")
            except ValueError:
                args = {}
            result = await ctx.call_tool(name, c.function.name, args)
            digest.append((c.function.name, args, result))
            messages.append({"role": "tool", "tool_call_id": c.id, "content": _short(result)})
    raise RuntimeError(f"{name} did not finish within {max_llm_calls} LLM calls")

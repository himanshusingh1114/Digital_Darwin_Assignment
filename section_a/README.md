# Section A – Saathi Mart multi-agent support system with MCP

**Author:** Himanshu (23AI026)

The system reads a customer message (English or Hinglish), plans, and delegates to three sub-agents:
* `triage_agent` finds the category and help articles;
* `account_agent` looks up the customer, orders and refunds;
* `policy_agent` checks eligibility, the amount and escalation.

Each sub-agent works only through **three MCP servers that I wrote** (Python `mcp` 2.x, stdio transport). The orchestrator then combines the results and writes a reply of at most 100 words. When the message is unclear it asks a question (`needs_clarification`). When the answer is not available it says so (`abstained`) instead of guessing.

## Install
```bash
python3.11 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # fill in LLM_BASE_URL, LLM_API_KEY, LLM_MODEL
```
Any OpenAI-compatible service works: OpenAI, Groq, OpenRouter, vLLM, or a local Ollama (`LLM_BASE_URL=http://localhost:11434/v1`).
I developed and tested with Groq `openai/gpt-oss-120b`. `LLM_FALLBACK_MODELS` is optional: a comma-separated list of models used only when `LLM_MODEL` answers HTTP 429 (rate limit). I needed it because Groq's free tier allows 8,000 tokens per minute per model.
Variables that are already set in the shell take precedence over `.env`.

## Run
```bash
python -m app.run --input cases.jsonl --output out/
#   -> out/results.jsonl                 one line per case: case_id, status, final_answer, citations
#   -> out/traces/<case_id>.jsonl        one line per step: step, agent, event, tool, args, status, latency_ms
make test     # 14 unit tests: refund rules, CRM, KB search, retry / fault injection, abstain on LLM failure (no API key needed)
make eval     # runs the 20 test cases end to end and writes eval/results.json
make data     # regenerates the database, the 32 help articles and the 20 test cases (deterministic, seed 42)
```
Without `make`: `python -m unittest discover -s tests -v` and `python -m eval.run_eval`.
`python -m eval.run_eval --report-only` re-scores an existing run without calling the LLM.

**Your own data:** set `DATA_DB=/path/to.db` and `DOCS_DIR=/path/to/docs`. The servers read both on every call, and the tables and columns are exactly those in the assignment.
`as_of` is taken from each input line; if it is missing, the current IST time is used.

## Layout
```
app/run.py            CLI entry point (python -m app.run)
app/orchestrator.py   plan -> delegate -> combine; the shared case notes; final answer, citations, status
app/agents.py         the 3 sub-agents: LLM tool-calling loops over the MCP tools of their own server
app/mcp_hub.py        starts the 3 MCP servers (stdio), turns their tool schemas into LLM tools, calls tools with retry
app/llm.py            OpenAI-compatible client, hard budget of 10 LLM calls per case, rate-limit handling
app/trace.py          JSONL trace writer
mcp_servers/helpdesk_kb.py    kb_search (BM25 over KB-*.md), kb_get_article
mcp_servers/crm_db.py         customer_get, orders_list, order_get, refunds_list   (read-only SQLite)
mcp_servers/refund_policy.py  check_refund_eligibility, compute_refund_amount, escalation_check
data/saathi.db, data/docs/KB-001.md … KB-032.md       made-up data
tests/test_cases.jsonl (20 cases + expected answers), tests/cases_input.jsonl (same, input only)
tests/test_rules.py, tests/test_resilience.py         unit tests
eval/run_eval.py, eval/results.json                   evaluation
scripts/gen_data.py, scripts/kb_texts.py              data generator
```

## How it works
**1. Plan (1 LLM call).** The orchestrator extracts the order and customer ids, the intent, and whether the message is too unclear to act on, and writes a plan. This is the `plan` event in the trace.

**2. Delegate.** Work is handed over as JSON messages `{"from", "to", "goal", "inputs"}` (the `delegate` events). Every agent also sees the **shared case notes**: each agent appends a short note, and the notes are saved in the trace's `final` line.
* `triage_agent` (≤ 2 calls) gets the `helpdesk_kb` tools.
* `account_agent` (≤ 3 calls) gets the `crm_db` tools. It confirms the order exists and maps "milk packets" to SKU `MLK-001`.
* `policy_agent` gets the `refund_policy` tools.

**Agents choose their own tools.** No code says "for a damaged item call X". Each agent gets the full tool list (name, description, JSON schema) of its server, straight from MCP `list_tools`, and the LLM decides which tools to call, with which arguments and in which order. The only argument the system fills in is `as_of`: it is hidden from the LLM's schema and injected from the request, so the model cannot invent a date.

**3. Combine and check.** The final numbers come from the **tool results, not from the LLM's text**:
* Refund eligibility, amount, instant-wallet and escalation are read from `check_refund_eligibility`, `compute_refund_amount` and `escalation_check`.
* If the policy agent skipped a tool or called it for the wrong items, the orchestrator calls it itself. These calls are traced under the agent `orchestrator`.
* Article ids that no tool returned are dropped.
* Priority follows from the facts: `P1` = must be escalated, `P2` = refund or replacement due, `P3` = information only.

**4. Reply (1 LLM call).** The reply draft (≤ 100 words, enforced) is written in the customer's language from the checked facts only.

**Statuses**
* `needs_clarification`: the planner finds no order or customer id for an order-specific problem, or the account agent cannot tell which items or which order are meant. The reply is a question.
* `abstained`: the order or customer is not in the CRM; or no help article is relevant and there are no account facts (for example "What is your GST number?"); or a tool still fails after retries; or the LLM fails. The `reason` is given in `final_answer.reason` and in an `error` trace event.

**Errors and limits**
* Every tool call is retried twice (3 attempts), and a crashed MCP server is restarted.
* A failure in one case is caught and that case abstains. The run continues and `results.jsonl` always has a line for every case.
* There is a hard cap of **10 LLM calls per case**: plan 1 + triage ≤ 2 + account ≤ 3 + policy (the rest) + reply 1.
* The number of LLM calls and the model(s) used are written in each trace's `final` line.

## Refund rules (refund_policy server)
* Perishable items: refundable if `0 ≤ as_of − delivered_at ≤ 48 h`. Other items: `≤ 7 days`. Both limits are inclusive.
* Coupon share of an item = `coupon_inr × line_total / order_subtotal`, where line total = qty × unit price. Item refund = line total − coupon share.
* The delivery fee is added only when the whole order is refunded, meaning every item was claimed **and** is eligible. If part of a whole-order claim is out of its window, no fee is refunded (test T19).
* Instant wallet refund: `tier == gold` and the date of `tier_valid_until` is on or after the date of `as_of` (test T07 checks the boundary day).
* Escalate if the claim is above ₹5,000, or if the customer already has ≥ 3 refunds with `created_at` in `[as_of − 30 days, as_of]`, which makes this the 4th.

**My own choices where the assignment is silent:**
* Amounts are rounded to 2 decimals.
* Orders that are not `delivered` cannot be refunded.
* The refund is capped at what is left on the order after earlier refunds.
* `refund_status` and `late_delivery` questions give `refund_eligible=false` and `refund_amount_inr=null` (no new refund is due). The status reply cites the existing refund ids.
* Escalated claims keep `refund_eligible=true` and the computed amount, with priority `P1`.

## Data
`make data` → `data/saathi.db` with 2,142 rows: 166 customers, 472 orders, 1,427 order items and 77 refunds.
There are 32 help articles, 5 of them in Hinglish (KB-022 to KB-026). They cover delays, damaged, missing and wrong items, windows, coupons, the delivery fee, gold tier, escalation, cancellation, payment, areas and more.
* The bulk data is random.
* Customers `C9001`–`C9020` and orders `O9001`–`O9020` (plus `O9101`–`O9113` for refund history) are hand-built scenarios for the test cases.

**20 test cases** (`tests/test_cases.jsonl`, 4 in Hinglish):
* 14 answered:
  * damaged, missing and wrong items;
  * the 48 h and 7-day windows, including the exact 48 h boundary;
  * coupon share and the delivery fee;
  * gold valid, expired yesterday, and valid until today;
  * a claim above ₹5,000;
  * a 4th refund in 30 days vs. a 3rd refund where one refund is older than 30 days;
  * refund status, late delivery, and a mixed-window whole order.
* 2 unclear (`needs_clarification`).
* 2 that cannot be answered (`abstained`): an unknown order id, and a question no article covers.

The expected amounts are computed by `reference_claim()` in `scripts/gen_data.py`. This is a second, separate implementation of the rules, and the unit tests check that the MCP server agrees with it.

## Evaluation (`make eval` → `eval/results.json`)
Full run: **all 20 cases** on Groq, LLM_MODEL=`openai/gpt-oss-120b`, with fallbacks `openai/gpt-oss-20b` and `qwen/qwen3.8-27b` on rate limits. The 157 LLM calls were split 58 / 62 / 37 across the three models.
Outputs: `eval/results.json` (metrics and per-case detail), `eval/out/results.jsonl` and `eval/out/traces/T01.jsonl` … `T20.jsonl`.

| Metric | Definition | Result |
|---|---|---|
| **Answer accuracy** | status correct and, for answered cases, category, priority, refund_eligible and amount (±0.01) all correct | **1.00** (20/20) |
| **Correct abstained answers** | share of the expected-`abstained` cases that abstained | **1.00** (2/2) |
| Correct clarification answers | share of the expected-`needs_clarification` cases | **1.00** (2/2) |
| **Sub-agent accuracy** | the expected sub-agents were delegated to (from the trace) | **1.00** (20/20) |
| **Tool-choice accuracy** | every expected tool was called (from the trace) | **0.95** (19/20) |
| **Citation accuracy** | every citation exists in the data, the required `orders:`/`refunds:` ids are cited, and ≥ 1 acceptable KB article is in `kb_article_ids` | **0.85** (17/20) |

* LLM calls per case: at most **9** (limit 10). Refund cases used 9, refund-status, late-delivery and unknown-order cases used 7, the general question 4, and the unclear cases 3.
* Every `reply_draft` is 9–60 words (limit 100).
* No case crashed, and no sub-agent needed the error-recovery path.

**The 4 misses (none changed an answer)**
* **Citations, T08:** cited KB-005 (the 7-day window, relevant for rice) but not KB-013, the escalation article.
* **Citations, T09:** returned no help article.
* **Citations, T19:** cited KB-003 (damaged items) instead of the window or delivery-fee articles in the expected set.
* **Tool choice, T10:** `account_agent` did not call `refunds_list`. `escalation_check` counts the customer's refunds itself, so the decision (not escalated, ₹175) was still right.

The citation misses share one cause: `triage_agent` chooses help articles *before* the policy result is known, so it cannot know a case will be escalated (T08, T09). A second article lookup after the policy step would fix this. I left the expected answers unchanged rather than loosening them.

**Safety net in use:** in 12 of the 14 refund-claim cases, the orchestrator made one or three tool calls itself, because the policy agent stopped before calling every tool needed for the verified numbers (usually `escalation_check` with the final amount). This is the designed check that numbers come from tools; these calls are traced under the agent `orchestrator`.

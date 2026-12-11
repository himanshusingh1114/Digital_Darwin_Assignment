# Digital Darwin – Home Assignment

**Himanshu (23AI025)**

| Part | Where | Summary |
|---|---|---|
| **A** Multi-agent system with MCP | [`section_a/`](section_a/README.md) | Saathi Mart support system:<br>• orchestrator plus `triage_agent`, `account_agent`, `policy_agent`<br>• 3 MCP servers I wrote (`helpdesk_kb`, `crm_db`, `refund_policy`; `mcp` 2.x, stdio)<br>• 2,142-row SQLite database, 32 help articles, 20 test cases<br>• JSONL traces; `make eval` writes `eval/results.json`<br>• **Eval on all 20 cases:** answer accuracy **1.00**, correct abstained **1.00**, sub-agent **1.00**, tool choice **0.95**, citations **0.85**, ≤ 9 LLM calls per case |
| **B** Fine-tuning a small LM | [`section_b/`](section_b/README.md) | Hinglish order-complaint extraction with Qwen3-1.7B, LoRA (r = 16, alpha = 32), fp16 on a Colab T4:<br>• field F1 **0.826 → 0.928**, exact match **0.418 → 0.714**<br>• `scratch.py` (masked SDPA) with 10 tests; `answers.md` |
| **C** System design | `Himanshu_section_c.docx` (sent separately; source in `section_c/build_docx.py`) | Brahmaputra Logistics policy assistant with access control: 3 pages, with a diagram, cost and latency estimates, testing, risks, a 6-week plan and one key decision |

**Hugging Face**
* LoRA adapter: https://huggingface.co/hshhimanshu1114/hinglish-order-extraction-qwen3-1.7b-lora
* Merged model: https://huggingface.co/hshhimanshu1114/hinglish-order-extraction-qwen3-1.7b-lora-merged

## Quick start
```bash
# Section A
cd section_a && python3.11 -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt
cp .env.example .env            # set LLM_BASE_URL, LLM_API_KEY, LLM_MODEL
python -m app.run --input tests/cases_input.jsonl --output out/
make test && make eval

# Section B
cd section_b && pip install -r requirements.txt
python predict.py --model-dir hshhimanshu1114/hinglish-order-extraction-qwen3-1.7b-lora --input data/test.jsonl --output preds.jsonl
python eval_metrics.py --gold data/test.jsonl --preds preds.jsonl
python -m unittest discover -s tests -v
```

## Data included
* `section_a/data/`: `saathi.db` and `docs/KB-001.md` … `KB-032.md`.
* `section_a/tests/`: the 20 test cases with expected answers.
* `section_b/data/`: `train.jsonl` (1,700), `val.jsonl` (220), `test.jsonl` (220).

No API keys are included: `.env.example` lists the variable names only. Python 3.11+, with exact versions in each `requirements.txt`.

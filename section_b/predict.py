"""python predict.py --model-dir <folder or Hugging Face repo> --input test.jsonl --output preds.jsonl

--model-dir may be a merged model, a LoRA adapter folder/repo (adapter_config.json is detected and merged
onto its base model), or a plain base model such as Qwen/Qwen3-1.7B (zero-shot baseline).
Output: one line per input row, same order: {"id": ..., "output": {...6 fields...}}"""
import argparse, json, sys
from pathlib import Path

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

from common import messages, parse_output, clean


def load(model_dir):
    dtype = torch.float16 if torch.cuda.is_available() else torch.float32      # T4: fp16 (no bf16)
    base_id, adapter = model_dir, None
    try:
        from huggingface_hub import hf_hub_download
        p = Path(model_dir) / "adapter_config.json" if Path(model_dir).exists() else hf_hub_download(model_dir, "adapter_config.json")
        if Path(p).exists():
            base_id, adapter = json.loads(Path(p).read_text())["base_model_name_or_path"], model_dir
    except Exception:
        pass                                                                       # no adapter_config -> a full model
    tok = AutoTokenizer.from_pretrained(adapter or base_id, padding_side="left")
    if tok.pad_token is None:
        tok.pad_token = tok.eos_token
    model = AutoModelForCausalLM.from_pretrained(base_id, torch_dtype=dtype, device_map="auto" if torch.cuda.is_available() else None)
    if adapter:
        from peft import PeftModel
        model = PeftModel.from_pretrained(model, adapter).merge_and_unload()
    return tok, model.eval()


def prompt(tok, text):
    kw = {"enable_thinking": False}                                                # Qwen3: no <think> block
    try:
        return tok.apply_chat_template(messages(text), tokenize=False, add_generation_prompt=True, **kw)
    except TypeError:
        return tok.apply_chat_template(messages(text), tokenize=False, add_generation_prompt=True)


@torch.no_grad()
def run(tok, model, texts, batch_size=16, max_new_tokens=120):
    outs = []
    for i in range(0, len(texts), batch_size):
        enc = tok([prompt(tok, t) for t in texts[i:i + batch_size]], return_tensors="pt", padding=True, add_special_tokens=False).to(model.device)
        gen = model.generate(**enc, max_new_tokens=max_new_tokens, do_sample=False, pad_token_id=tok.pad_token_id)
        outs += tok.batch_decode(gen[:, enc["input_ids"].shape[1]:], skip_special_tokens=True)
        print(f"{min(i + batch_size, len(texts))}/{len(texts)}", file=sys.stderr, flush=True)
    return outs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model-dir", required=True)
    ap.add_argument("--input", required=True)
    ap.add_argument("--output", required=True)
    ap.add_argument("--raw-output", default=None, help="also save the raw generations (for valid-JSON statistics)")
    ap.add_argument("--batch-size", type=int, default=16)
    a = ap.parse_args()
    rows = [json.loads(l) for l in Path(a.input).read_text(encoding="utf-8").splitlines() if l.strip()]
    tok, model = load(a.model_dir)
    raw = run(tok, model, [r["input"] for r in rows], a.batch_size)
    with open(a.output, "w", encoding="utf-8") as f:
        for r, text in zip(rows, raw):
            obj, _ = parse_output(text)
            f.write(json.dumps({"id": r["id"], "output": clean(obj)}, ensure_ascii=False) + "\n")
    if a.raw_output:
        Path(a.raw_output).write_text("\n".join(json.dumps({"id": r["id"], "raw": t}, ensure_ascii=False) for r, t in zip(rows, raw)) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()

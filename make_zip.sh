#!/usr/bin/env bash
# Builds Himanshu_code.zip with section_a/ and section_b/ (no .env, venvs, caches, run outputs or .git)
set -euo pipefail
cd "$(dirname "$0")"
rm -f Himanshu_code.zip
python3 - <<'PY'
import os, zipfile
SKIP_DIRS = {".git", ".venv", "venv", "__pycache__", "ckpt", "adapter", ".ipynb_checkpoints"}
SKIP_FILES = {".env", "_raw.jsonl"}
with zipfile.ZipFile("Himanshu_code.zip", "w", zipfile.ZIP_DEFLATED) as z:
    for top in ("section_a", "section_b"):
        for root, dirs, files in os.walk(top):
            # keep section_a/eval/out (evaluation traces); drop the scratch run folder section_a/out
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not (root == "section_a" and d == "out")]
            for f in files:
                if f in SKIP_FILES or f.endswith(".pyc"):
                    continue
                z.write(os.path.join(root, f))
    print(len(z.namelist()), "files;", ".env included:", any(n.endswith("/.env") for n in z.namelist()))
PY
ls -la Himanshu_code.zip

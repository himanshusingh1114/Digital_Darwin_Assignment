PY ?= python

.PHONY: data eval test run
data:       ## regenerate the made-up database, KB articles and the 20 test cases
	$(PY) scripts/gen_data.py
test:       ## unit tests for the MCP tools and the rules (no LLM needed)
	$(PY) -m unittest discover -s tests -v
eval:       ## run the 20 test cases through the full system and write eval/results.json
	$(PY) -m eval.run_eval
run:        ## python -m app.run on the 20 inputs
	$(PY) -m app.run --input tests/cases_input.jsonl --output out/

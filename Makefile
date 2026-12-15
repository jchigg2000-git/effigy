# Offline, free checks. No model calls, no network. Python 3.11+ with the test extra installed:
#   pip install -e "husk-api[test]"     (PYTHON=/path/to/venv/bin/python make check to pick the interpreter)
PYTHON ?= python3

.PHONY: check
check:
	$(PYTHON) -m pytest -q husk-api/tests
	$(PYTHON) -m pytest -q evals/tests
	$(PYTHON) evals/run_eval.py --verify

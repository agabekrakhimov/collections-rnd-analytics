# Local entry points. `make install` creates .venv; the other targets use it
# when it exists. The image has no venv: python3 there already has the
# dependencies. MPLBACKEND lets the chart scripts save PNGs with no display.

PYTHON ?= python3
export MPLBACKEND ?= Agg

PY = $$( [ -x .venv/bin/python ] && echo .venv/bin/python || echo "$(PYTHON)" )

.PHONY: install test lint run

install:
	$(PYTHON) -m venv .venv
	.venv/bin/python -m pip install --upgrade pip
	.venv/bin/python -m pip install -r requirements.txt

test:
	@$(PY) -m pytest -q
	@$(PY) src/validate_data.py

lint:
	@$(PY) -m ruff check src tests

run:
	@PATH="$(CURDIR)/.venv/bin:$$PATH" bash run_all.sh

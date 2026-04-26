PYTHON ?= python
SYMBOL ?= BTCUSDT
YEAR ?= 2026
MONTH ?= 3
REFERENCE_MODE ?= trade

.PHONY: data data-book enrich analyses figures render-images verify-figures live test lint verify all

data:
	$(PYTHON) -m src.download --symbol $(SYMBOL) --year $(YEAR) --month $(MONTH)

data-book:
	$(PYTHON) -m src.download --symbol $(SYMBOL) --year $(YEAR) --month $(MONTH) --include-bookticker

enrich:
	$(PYTHON) -m src.enrich --symbol $(SYMBOL) --year $(YEAR) --month $(MONTH) --reference-mode $(REFERENCE_MODE)

analyses:
	$(PYTHON) -m src.analyses --symbol $(SYMBOL) --year $(YEAR) --month $(MONTH)

figures:
	$(PYTHON) -m src.plots --symbol $(SYMBOL) --year $(YEAR) --month $(MONTH)

render-images:
	$(PYTHON) -m src.render_table_images --symbol $(SYMBOL) --year $(YEAR) --month $(MONTH)

verify-figures:
	$(PYTHON) -m src.plots --symbol $(SYMBOL) --year $(YEAR) --month $(MONTH) --output-dir figures/candidate
	$(PYTHON) -m src.verify_figures --symbol $(SYMBOL) --year $(YEAR) --month $(MONTH) --candidate-dir figures/candidate

live:
	$(PYTHON) -m src.live_validate --symbol $(SYMBOL) --minutes 15 --print-every 60

test:
	$(PYTHON) -m pytest -q

lint:
	$(PYTHON) -m ruff check src tests

verify:
	$(PYTHON) -m pytest -q
	$(PYTHON) -m ruff check src tests

all: data enrich analyses figures

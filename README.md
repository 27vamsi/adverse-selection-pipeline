# Empirical Adverse Selection Study

I built this repo to answer one practical question:

> After a passive fill, how much does price move against the market maker?

It computes that cost (in bps) over multiple horizons and breaks it down by size and volatility regime.

## What this does

- Downloads Binance monthly `aggTrades` (checksum verified).
- Converts raw data to Parquet for faster processing.
- Builds a reference mid price (trade-smoothed baseline, optional `bookTicker` path).
- Computes adverse selection at `1s, 5s, 10s, 30s, 60s, 300s`.
- Buckets results by size / volatility / hour-of-day.
- Exports tables and plots.

## Quick start

```bash
python -m venv .venv
. .venv/Scripts/activate  # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -e .[dev]
```

Run full pipeline:

```bash
make all SYMBOL=BTCUSDT YEAR=2026 MONTH=3
```

BookTicker mode (stricter reference price):

```bash
make data-book SYMBOL=BTCUSDT YEAR=2026 MONTH=3
make enrich SYMBOL=BTCUSDT YEAR=2026 MONTH=3 REFERENCE_MODE=book
make analyses SYMBOL=BTCUSDT YEAR=2026 MONTH=3
make figures SYMBOL=BTCUSDT YEAR=2026 MONTH=3
```

Generate tables and figures after enrichment:

```bash
make analyses SYMBOL=BTCUSDT YEAR=2026 MONTH=3
make figures  SYMBOL=BTCUSDT YEAR=2026 MONTH=3
```

Run tests:

```bash
make test
```

Run local verification bundle (tests + lint):

```bash
make verify
```

Verify deterministic figure reproducibility:

```bash
make verify-figures SYMBOL=BTCUSDT YEAR=2026 MONTH=3
```

## Live real-time validation

Run a live WebSocket smoke test against Binance trade + book streams:

```bash
make live SYMBOL=BTCUSDT
```

Direct command (custom duration):

```bash
python -m src.live_validate --symbol BTCUSDT --minutes 30 --print-every 60
```

You get rolling stats for `1s/5s/10s/30s/60s`:
- resolved trade count
- mean adverse in bps
- mean trade size
- dropped trades (missing/stale mid)

## Repository layout

- `src/download.py` - download + checksum + parquet conversion
- `src/reference_price.py` - reference mid builders
- `src/enrich.py` - adverse calculations
- `src/conditioning.py` - size/vol/time buckets
- `src/analyses.py` - grouped tables + CI exports
- `src/plots.py` - figure generation
- `tests/` - math and edge-case tests
- `.github/workflows/ci.yml` - CI for test/lint

## Notes

- Default mode uses smoothed trade-derived mid.
- `REFERENCE_MODE=book` uses `bookTicker` mids with crossed/wide-spread filtering.
- Headline curves only include reliable cells (`n >= 100`).

## Sample result images

From current sample run (`BTCUSDT_SAMPLE`, March 2026):

![Sample adverse by size and horizon](figures/results/BTCUSDT_SAMPLE-2026-03-basic.png)

![Sample size-vol heatmap at +60s](figures/results/BTCUSDT_SAMPLE-2026-03-heatmap.png)

![Sample data quality coverage](figures/results/BTCUSDT_SAMPLE-2026-03-data-quality.png)

## Submission checklist

- `make verify` passes locally.
- `make verify-figures SYMBOL=BTCUSDT YEAR=2026 MONTH=3` passes.
- `make data-book ...` and `make enrich ... REFERENCE_MODE=book` run cleanly.
- `tables/*-data-quality.md` shows healthy non-null coverage by horizon.
- README headline chart and generated chart match.

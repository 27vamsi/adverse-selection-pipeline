# Findings

This note summarizes what the repo measures and how to read the outputs.

## TL;DR

- Bigger trades are usually more toxic to passive quotes.
- High-volatility periods shift adverse costs up.
- Use `+60s` adverse as a practical baseline for minimum half-spread.

## Methodology

- Data source: Binance monthly `aggTrades`; optional `bookTicker` when available.
- Reference price: smoothed trade proxy by default; `bookTicker` mid in stricter mode.
- Sign convention: positive adverse = bad for passive maker.
- Horizons: `1s, 5s, 10s, 30s, 60s, 300s`.
- Basic guards: stale reference drops, invalid lookahead drops, sparse-cell reliability flags.

## Core findings

1. Adverse cost scales with size.
2. Regime matters: high-vol periods are consistently worse.
3. Long horizon (`300s`) is a rough proxy for permanent impact.
4. Short minus long horizon can be used as a temporary-impact proxy.
5. Simple quoting rule: minimum half-spread should clear expected `adverse_60s`.

## Limitations

- No fee/rebate model yet.
- No queue-position or latency model.
- Single-exchange/single-window results can be regime-specific.
- `aggTrades` is already aggregated, so micro-timing is compressed.

## Next steps

- Run the same study across BTC/ETH/SOL and multiple months.
- Add explicit sample-size overlays on heatmaps.
- Publish a compact dataset + figures bundle for public sharing.

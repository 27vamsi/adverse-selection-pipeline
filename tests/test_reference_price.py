from __future__ import annotations

from datetime import datetime, timedelta, UTC

import polars as pl

from src.reference_price import build_mid_1s, build_mid_from_bookticker, build_smoothed_mid


def test_reference_price_builds_non_empty() -> None:
    t0 = datetime(2026, 3, 1, tzinfo=UTC)
    df = pl.DataFrame(
        {
            "ts": [t0 + timedelta(milliseconds=100 * i) for i in range(10)],
            "price": [100.0 + i * 0.1 for i in range(10)],
            "quantity": [1.0] * 10,
        }
    )
    mid_100 = build_smoothed_mid(df, interval="100ms")
    mid_1s = build_mid_1s(mid_100)
    assert mid_100.height > 0
    assert mid_1s.height > 0
    assert "mid" in mid_1s.columns


def test_bookticker_filters_crossed_and_wide_spread() -> None:
    t0 = datetime(2026, 3, 1, tzinfo=UTC)
    book = pl.DataFrame(
        {
            "ts": [t0, t0 + timedelta(milliseconds=100), t0 + timedelta(milliseconds=200)],
            "bid_price": [100.0, 101.0, 100.0],
            "ask_price": [100.1, 100.9, 103.0],
            "is_non_crossed": [True, False, True],
            "is_reasonable_spread": [True, True, False],
            "mid": [100.05, 100.95, 101.5],
            "spread_bps": [10.0, -9.9, 295.56],
        }
    )
    out = build_mid_from_bookticker(book)
    assert out.height == 1
    assert out["mid"].to_list() == [100.05]

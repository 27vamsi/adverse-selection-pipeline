from __future__ import annotations

from datetime import UTC, datetime, timedelta

import polars as pl

from src.enrich import is_valid_future_lookup


def test_is_valid_future_lookup_boundary_conditions() -> None:
    t0 = datetime(2026, 3, 1, tzinfo=UTC)
    df = pl.DataFrame(
        {
            "target": [
                t0 + timedelta(seconds=10),
                t0 + timedelta(seconds=10),
                t0 + timedelta(seconds=10),
                t0 + timedelta(seconds=10),
            ],
            "future": [
                t0 + timedelta(seconds=10),  # exact boundary (0ms)
                t0 + timedelta(seconds=9, milliseconds=500),  # valid lag 500ms
                t0 + timedelta(seconds=8),  # invalid lag > 1000ms
                t0 + timedelta(seconds=11),  # invalid future (negative lag)
            ],
        }
    ).with_columns(is_valid_future_lookup("target", "future", max_lag_ms=1_000).alias("ok"))

    assert df["ok"].to_list() == [True, True, False, False]

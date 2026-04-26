from __future__ import annotations

import polars as pl

from src.enrich import compute_adverse


def test_sign_convention_handcrafted() -> None:
    raw = pl.Series("raw", [10.0, -10.0, 10.0, -10.0])
    maker = pl.Series("is_buyer_maker", [True, True, False, False])
    df = pl.DataFrame({"raw": raw, "is_buyer_maker": maker}).with_columns(
        compute_adverse(pl.col("raw"), pl.col("is_buyer_maker")).alias("adverse")
    )
    assert df["adverse"].to_list() == [-10.0, 10.0, 10.0, -10.0]


def test_sign_group_symmetry_on_balanced_sample() -> None:
    # Balanced synthetic sample where both aggressor directions have matching raw moves.
    raw = pl.Series("raw", [5.0, -5.0, 5.0, -5.0])
    maker = pl.Series("is_buyer_maker", [False, False, True, True])
    df = pl.DataFrame({"raw": raw, "is_buyer_maker": maker}).with_columns(
        compute_adverse(pl.col("raw"), pl.col("is_buyer_maker")).alias("adverse")
    )
    mean_sell_passive = df.filter(~pl.col("is_buyer_maker"))["adverse"].mean()
    mean_buy_passive = df.filter(pl.col("is_buyer_maker"))["adverse"].mean()
    assert abs(mean_sell_passive - mean_buy_passive) < 1e-12

from __future__ import annotations

from pathlib import Path

import polars as pl


def build_smoothed_mid(trades: pl.DataFrame, interval: str = "100ms") -> pl.DataFrame:
    """
    Build a smoothed proxy for mid-price from aggTrades only.
    """
    return (
        trades.sort("ts")
        .group_by_dynamic("ts", every=interval, period=interval, closed="right")
        .agg(
            [
                (
                    (pl.col("price") * pl.col("quantity")).sum() / pl.col("quantity").sum()
                ).alias("mid"),
                pl.len().alias("n"),
            ]
        )
        .filter(pl.col("mid").is_not_null())
        .sort("ts")
    )


def build_mid_1s(mid_100ms: pl.DataFrame) -> pl.DataFrame:
    return (
        mid_100ms.group_by_dynamic("ts", every="1s", period="1s", closed="right")
        .agg([pl.last("mid").alias("mid")])
        .filter(pl.col("mid").is_not_null())
        .sort("ts")
    )


def build_mid_from_bookticker(book: pl.DataFrame) -> pl.DataFrame:
    """
    Build high-quality mid-price reference from bookTicker snapshots.
    """
    return (
        book.sort("ts")
        .filter(
            pl.col("bid_price").is_not_null()
            & pl.col("ask_price").is_not_null()
            & (pl.col("bid_price") > 0)
            & (pl.col("ask_price") > 0)
            & pl.col("is_non_crossed")
            & pl.col("is_reasonable_spread")
        )
        .select(["ts", "mid", "spread_bps"])
    )


def load_trades_parquet(path: Path) -> pl.DataFrame:
    return pl.read_parquet(path).sort("ts")


def load_bookticker_parquet(path: Path) -> pl.DataFrame:
    return pl.read_parquet(path).sort("ts")

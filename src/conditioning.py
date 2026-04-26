from __future__ import annotations

import polars as pl


BTC_SIZE_BINS = [0, 1_000, 10_000, 50_000, 200_000, 1_000_000, float("inf")]
BTC_SIZE_LABELS = ["<1k", "1k-10k", "10k-50k", "50k-200k", "200k-1M", "1M+"]


def add_size_bucket(df: pl.DataFrame) -> pl.DataFrame:
    return df.with_columns(
        pl.when(pl.col("size_usd") < 1_000)
        .then(pl.lit("<1k"))
        .when(pl.col("size_usd") < 10_000)
        .then(pl.lit("1k-10k"))
        .when(pl.col("size_usd") < 50_000)
        .then(pl.lit("10k-50k"))
        .when(pl.col("size_usd") < 200_000)
        .then(pl.lit("50k-200k"))
        .when(pl.col("size_usd") < 1_000_000)
        .then(pl.lit("200k-1M"))
        .otherwise(pl.lit("1M+"))
        .alias("size_bucket")
    )


def add_vol_regime(df: pl.DataFrame) -> pl.DataFrame:
    df = df.sort("ts").with_columns(
        pl.col("mid_t").log().diff().alias("log_ret"),
    )
    rv = (
        df.group_by_dynamic("ts", every="1s", period="1s", closed="right")
        .agg(pl.last("log_ret").alias("log_ret"))
        .with_columns(
            (pl.col("log_ret").rolling_std(window_size=300) * (300 ** 0.5) * 1e4).alias("rv_5m_bps")
        )
    )
    q = rv.select(
        [
            pl.col("rv_5m_bps").quantile(0.33).alias("q1"),
            pl.col("rv_5m_bps").quantile(0.67).alias("q2"),
        ]
    ).row(0)
    q1, q2 = q
    rv = rv.with_columns(
        pl.when(pl.col("rv_5m_bps") <= q1)
        .then(pl.lit("low"))
        .when(pl.col("rv_5m_bps") <= q2)
        .then(pl.lit("medium"))
        .otherwise(pl.lit("high"))
        .alias("vol_regime")
    )
    return df.join_asof(rv.select(["ts", "rv_5m_bps", "vol_regime"]), on="ts", strategy="backward")


def add_time_features(df: pl.DataFrame) -> pl.DataFrame:
    return df.with_columns(pl.col("ts").dt.hour().alias("hour_utc"))

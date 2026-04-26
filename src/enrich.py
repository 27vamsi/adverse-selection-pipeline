from __future__ import annotations

import argparse

import polars as pl

from .config import DATA_ENRICHED, DATA_PROCESSED, HORIZONS_SECONDS
from .reference_price import (
    build_mid_1s,
    build_mid_from_bookticker,
    build_smoothed_mid,
    load_bookticker_parquet,
    load_trades_parquet,
)


def compute_adverse(raw_move_bps: pl.Expr, is_buyer_maker: pl.Expr) -> pl.Expr:
    return pl.when(is_buyer_maker).then(-raw_move_bps).otherwise(raw_move_bps)


def is_valid_future_lookup(target_col: str, future_col: str, max_lag_ms: int = 1_000) -> pl.Expr:
    return (
        pl.col(future_col).is_not_null()
        & ((pl.col(target_col) - pl.col(future_col)).dt.total_milliseconds() <= max_lag_ms)
        & ((pl.col(target_col) - pl.col(future_col)).dt.total_milliseconds() >= 0)
    )


def _build_reference_table(
    symbol: str, year: int, month: int, reference_mode: str
) -> pl.DataFrame:
    trades_path = DATA_PROCESSED / symbol / f"{year}-{month:02d}.parquet"
    trades = load_trades_parquet(trades_path)
    if reference_mode == "trade":
        mid_100ms = build_smoothed_mid(trades)
        return mid_100ms.select(["ts", "mid"]).rename({"mid": "mid_ref"})

    book_path = DATA_PROCESSED / symbol / f"{year}-{month:02d}-bookticker.parquet"
    if not book_path.exists():
        raise FileNotFoundError(
            f"Missing bookTicker parquet at {book_path}. Run download with --include-bookticker."
        )
    book = load_bookticker_parquet(book_path)
    return build_mid_from_bookticker(book).select(["ts", "mid"]).rename({"mid": "mid_ref"})


def enrich_adverse(symbol: str, year: int, month: int, reference_mode: str) -> pl.DataFrame:
    trades_path = DATA_PROCESSED / symbol / f"{year}-{month:02d}.parquet"
    trades = load_trades_parquet(trades_path)
    ref = _build_reference_table(symbol, year, month, reference_mode)
    mid_1s = build_mid_1s(ref.rename({"mid_ref": "mid"}))

    base = trades.join_asof(
        ref.select([pl.col("ts").alias("mid_ts"), pl.col("mid_ref").alias("mid_t")]),
        left_on="ts",
        right_on="mid_ts",
        strategy="backward",
    ).with_columns(
        ((pl.col("ts") - pl.col("mid_ts")).dt.total_milliseconds()).alias("mid_age_ms")
    )
    base = base.with_columns((pl.col("mid_age_ms") <= 1000).alias("is_fresh_mid"))
    base = base.filter(pl.col("is_fresh_mid") & pl.col("mid_t").is_not_null() & (pl.col("mid_t") > 0))

    for h in HORIZONS_SECONDS:
        target_col = f"target_ts_{h}s"
        # Drop transient columns from prior horizon joins to avoid duplicate suffix columns.
        transient_cols = [c for c in base.columns if c.startswith("future_mid_ts")]
        if transient_cols:
            base = base.drop(transient_cols)
        base = base.with_columns((pl.col("ts") + pl.duration(seconds=h)).alias(target_col))

        future_mid = mid_1s.select(
            [pl.col("ts").alias("future_mid_ts"), pl.col("mid").alias(f"mid_{h}s")]
        )

        base = base.join_asof(
            future_mid,
            left_on=target_col,
            right_on="future_mid_ts",
            strategy="backward",
            tolerance=f"{h + 1}s",
        ).with_columns(
            (
                (pl.col(f"mid_{h}s") - pl.col("mid_t")) / pl.col("mid_t") * 1e4
            ).alias(f"raw_move_{h}s")
        )
        base = base.with_columns(
            compute_adverse(pl.col(f"raw_move_{h}s"), pl.col("is_buyer_maker")).alias(
                f"adverse_{h}s"
            )
        )
        base = base.with_columns(
            is_valid_future_lookup(f"target_ts_{h}s", "future_mid_ts", max_lag_ms=1_000).alias(
                f"is_valid_{h}s"
            )
        )
        base = base.with_columns(
            pl.when(pl.col(f"is_valid_{h}s"))
            .then(pl.col(f"adverse_{h}s"))
            .otherwise(None)
            .alias(f"adverse_{h}s")
        )

    max_h = max(HORIZONS_SECONDS)
    base = base.filter(pl.col("ts") <= (pl.col("ts").max() - pl.duration(seconds=max_h)))
    return base


def main() -> None:
    parser = argparse.ArgumentParser(description="Enrich aggTrades with adverse selection horizons.")
    parser.add_argument("--symbol", required=True)
    parser.add_argument("--year", type=int, required=True)
    parser.add_argument("--month", type=int, required=True)
    parser.add_argument(
        "--reference-mode",
        choices=["trade", "book"],
        default="trade",
        help="Reference price mode: smoothed trades or bookTicker mid.",
    )
    args = parser.parse_args()

    symbol = args.symbol.upper()
    df = enrich_adverse(symbol, args.year, args.month, args.reference_mode)
    out = DATA_ENRICHED / symbol / f"{args.year}-{args.month:02d}.parquet"
    out.parent.mkdir(parents=True, exist_ok=True)
    df.write_parquet(out, compression="zstd")
    print(f"Saved enriched parquet: {out}")


if __name__ == "__main__":
    main()

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import polars as pl

from .conditioning import add_size_bucket, add_time_features, add_vol_regime
from .config import DATA_ENRICHED, TABLES

MIN_CELL_COUNT = 100


def _bootstrap_ci(
    values: np.ndarray, rng: np.random.Generator, n_boot: int = 1_000, alpha: float = 0.05
) -> tuple[float, float]:
    values = values[~np.isnan(values)]
    if len(values) == 0:
        return (np.nan, np.nan)
    boots = rng.choice(values, size=(n_boot, len(values)), replace=True).mean(axis=1)
    return (
        float(np.quantile(boots, alpha / 2)),
        float(np.quantile(boots, 1 - alpha / 2)),
    )


def build_basic_table(df: pl.DataFrame) -> pl.DataFrame:
    return df.group_by("size_bucket").agg(
        [
            pl.mean("adverse_1s").alias("adverse_1s_mean"),
            pl.mean("adverse_5s").alias("adverse_5s_mean"),
            pl.mean("adverse_10s").alias("adverse_10s_mean"),
            pl.mean("adverse_30s").alias("adverse_30s_mean"),
            pl.mean("adverse_60s").alias("adverse_60s_mean"),
            pl.mean("adverse_300s").alias("adverse_300s_mean"),
            pl.len().alias("n"),
        ]
    )


def build_heatmap_table(df: pl.DataFrame) -> pl.DataFrame:
    return (
        df.group_by(["size_bucket", "vol_regime"]).agg(
        [pl.mean("adverse_60s").alias("adverse_60s_mean"), pl.len().alias("n")]
    )
    ).with_columns((pl.col("n") >= MIN_CELL_COUNT).alias("is_reliable_cell"))


def build_data_quality_table(df: pl.DataFrame) -> pl.DataFrame:
    rows = []
    total = df.height
    rows.append(("rows_total", float(total)))
    rows.append(("rows_with_mid_t", float(df.filter(pl.col("mid_t").is_not_null()).height)))
    for h in [1, 5, 10, 30, 60, 300]:
        rows.append((f"rows_with_adverse_{h}s", float(df.filter(pl.col(f"adverse_{h}s").is_not_null()).height)))
    return pl.DataFrame(rows, schema=["metric", "value"])


def write_markdown(df: pl.DataFrame, out_path: Path, title: str) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as f:
        f.write(f"# {title}\n\n")
        f.write(df.sort(df.columns[0]).to_pandas().to_markdown(index=False))
        f.write("\n")


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate analysis tables.")
    parser.add_argument("--symbol", required=True)
    parser.add_argument("--year", type=int, required=True)
    parser.add_argument("--month", type=int, required=True)
    args = parser.parse_args()

    symbol = args.symbol.upper()
    in_path = DATA_ENRICHED / symbol / f"{args.year}-{args.month:02d}.parquet"
    df = pl.read_parquet(in_path)
    df = add_size_bucket(df)
    df = add_vol_regime(df)
    df = add_time_features(df)

    basic = build_basic_table(df)
    heatmap = build_heatmap_table(df)
    quality = build_data_quality_table(df)

    write_markdown(basic, TABLES / f"{symbol}-{args.year}-{args.month:02d}-basic.md", "Basic Table")
    write_markdown(
        heatmap, TABLES / f"{symbol}-{args.year}-{args.month:02d}-heatmap.md", "Size x Vol Heatmap"
    )
    write_markdown(
        quality,
        TABLES / f"{symbol}-{args.year}-{args.month:02d}-data-quality.md",
        "Data Quality",
    )

    # Optional CI export for the heatmap headline metric.
    rng = np.random.default_rng(42)
    rows = []
    for sb, vr in heatmap.select(["size_bucket", "vol_regime"]).iter_rows():
        arr = (
            df.filter((pl.col("size_bucket") == sb) & (pl.col("vol_regime") == vr))
            .select("adverse_60s")
            .to_numpy()
            .flatten()
        )
        lo, hi = _bootstrap_ci(arr, rng=rng)
        n = int(np.sum(~np.isnan(arr)))
        rows.append((sb, vr, float(np.nanmean(arr)), lo, hi, n, n >= MIN_CELL_COUNT))
    ci = pl.DataFrame(
        rows,
        schema=[
            "size_bucket",
            "vol_regime",
            "mean_adverse_60s",
            "ci_low",
            "ci_high",
            "n",
            "is_reliable_cell",
        ],
    )
    write_markdown(ci, TABLES / f"{symbol}-{args.year}-{args.month:02d}-ci.md", "Bootstrap CI")
    print("Wrote tables to tables/")


if __name__ == "__main__":
    main()

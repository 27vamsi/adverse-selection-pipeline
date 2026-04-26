from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib.pyplot as plt
import polars as pl
import seaborn as sns

from .conditioning import add_size_bucket, add_vol_regime
from .config import DATA_ENRICHED, FIGURES


PALETTE = {"low": "#1f77b4", "medium": "#ff7f0e", "high": "#d62728"}
MIN_CELL_COUNT = 100


def parse_bucket_midpoint(label: str) -> float:
    if label == "<1k":
        return 500.0
    if label == "1k-10k":
        return 5_500.0
    if label == "10k-50k":
        return 30_000.0
    if label == "50k-200k":
        return 125_000.0
    if label == "200k-1M":
        return 600_000.0
    return 2_000_000.0


def make_headline_chart(df: pl.DataFrame, out_png: Path, out_svg: Path, title: str) -> None:
    stats = df.group_by(["size_bucket", "vol_regime"]).agg(
        [
            pl.mean("adverse_60s").alias("mean"),
            pl.std("adverse_60s").alias("std"),
            pl.len().alias("n"),
        ]
    ).with_columns(
        [
            (pl.col("std") / pl.col("n").sqrt() * 1.96).alias("ci"),
            pl.col("size_bucket").map_elements(parse_bucket_midpoint, return_dtype=pl.Float64).alias(
                "size_mid"
            ),
            (pl.col("n") >= MIN_CELL_COUNT).alias("is_reliable_cell"),
        ]
    )

    sns.set_theme(style="whitegrid")
    fig, ax = plt.subplots(figsize=(11, 6))
    for regime in ["low", "medium", "high"]:
        sub = stats.filter(pl.col("vol_regime") == regime).sort("size_mid")
        sub = sub.filter(pl.col("is_reliable_cell"))
        x = sub["size_mid"].to_list()
        y = sub["mean"].to_list()
        ci = sub["ci"].fill_null(0).to_list()
        if not x:
            continue
        ax.plot(x, y, label=f"{regime} vol", color=PALETTE[regime], linewidth=2.5)
        ax.fill_between(
            x,
            [a - b for a, b in zip(y, ci)],
            [a + b for a, b in zip(y, ci)],
            alpha=0.2,
            color=PALETTE[regime],
        )

    for spread in [2, 5, 10]:
        ax.axhline(spread, color="gray", linestyle="--", linewidth=1)
    ax.set_xscale("log")
    ax.set_xlabel("Trade size (USD, log scale)")
    ax.set_ylabel("Adverse selection at +60s (bps)")
    ax.set_title(f"{title}\n(reliable cells only: n >= {MIN_CELL_COUNT})")
    ax.legend(frameon=False)
    fig.tight_layout()

    out_png.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_png, dpi=220)
    fig.savefig(out_svg)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate publication-ready plots.")
    parser.add_argument("--symbol", required=True)
    parser.add_argument("--year", type=int, required=True)
    parser.add_argument("--month", type=int, required=True)
    parser.add_argument(
        "--output-dir",
        default=None,
        help="Optional output directory for figures (defaults to figures/).",
    )
    args = parser.parse_args()

    symbol = args.symbol.upper()
    in_path = DATA_ENRICHED / symbol / f"{args.year}-{args.month:02d}.parquet"
    df = pl.read_parquet(in_path)
    df = add_size_bucket(df)
    df = add_vol_regime(df)

    base = f"{symbol}-{args.year}-{args.month:02d}-headline"
    out_dir = FIGURES if args.output_dir is None else Path(args.output_dir)
    make_headline_chart(
        df=df,
        out_png=out_dir / f"{base}.png",
        out_svg=out_dir / f"{base}.svg",
        title=f"Adverse selection on Binance {symbol}, {args.year}-{args.month:02d}",
    )
    print(f"Wrote figures to {out_dir}/")


if __name__ == "__main__":
    main()

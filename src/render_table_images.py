from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns

from .config import FIGURES, TABLES

SIZE_ORDER = ["<1k", "1k-10k", "10k-50k", "50k-200k", "200k-1M", "1M+"]
VOL_ORDER = ["low", "medium", "high"]


def _parse_markdown_table(path: Path) -> pd.DataFrame:
    lines = [line.strip() for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    table_lines = [line for line in lines if line.startswith("|")]
    if len(table_lines) < 3:
        raise ValueError(f"No markdown table found in {path}")
    header = [x.strip() for x in table_lines[0].strip("|").split("|")]
    rows = []
    for line in table_lines[2:]:
        vals = [x.strip() for x in line.strip("|").split("|")]
        if len(vals) == len(header):
            rows.append(vals)
    return pd.DataFrame(rows, columns=header)


def _to_numeric(df: pd.DataFrame, cols: list[str]) -> pd.DataFrame:
    out = df.copy()
    for col in cols:
        out[col] = pd.to_numeric(out[col], errors="coerce")
    return out


def plot_basic_table(basic_df: pd.DataFrame, out_path: Path) -> None:
    sns.set_theme(style="whitegrid")
    horizons = ["adverse_1s_mean", "adverse_5s_mean", "adverse_10s_mean", "adverse_30s_mean", "adverse_60s_mean"]
    plot_df = basic_df.copy()
    plot_df["size_bucket"] = pd.Categorical(plot_df["size_bucket"], categories=SIZE_ORDER, ordered=True)
    plot_df = plot_df.sort_values("size_bucket")
    fig, ax = plt.subplots(figsize=(11, 6))
    for h in horizons:
        ax.plot(plot_df["size_bucket"], plot_df[h], marker="o", linewidth=2, label=h.replace("_mean", ""))
    ax.set_title("Adverse Selection by Size Bucket (Sample)")
    ax.set_xlabel("Size bucket")
    ax.set_ylabel("Mean adverse (bps)")
    ax.legend(frameon=False, ncol=3)
    fig.tight_layout()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=220)
    plt.close(fig)


def plot_heatmap(heatmap_df: pd.DataFrame, out_path: Path) -> None:
    sns.set_theme(style="white")
    plot_df = heatmap_df.copy()
    plot_df["size_bucket"] = pd.Categorical(plot_df["size_bucket"], categories=SIZE_ORDER, ordered=True)
    plot_df["vol_regime"] = pd.Categorical(plot_df["vol_regime"], categories=VOL_ORDER, ordered=True)
    pivot = plot_df.pivot(index="size_bucket", columns="vol_regime", values="adverse_60s_mean")
    fig, ax = plt.subplots(figsize=(8, 5))
    sns.heatmap(pivot, annot=True, fmt=".2f", cmap="RdYlBu_r", center=0, ax=ax)
    ax.set_title("Adverse +60s Heatmap (Size x Vol, Sample)")
    ax.set_xlabel("Volatility regime")
    ax.set_ylabel("Size bucket")
    fig.tight_layout()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=220)
    plt.close(fig)


def plot_data_quality(quality_df: pd.DataFrame, out_path: Path) -> None:
    sns.set_theme(style="whitegrid")
    q = quality_df.copy()
    q = q[~q["metric"].isin(["rows_total", "rows_with_mid_t"])]
    q["coverage_pct"] = q["value"] / quality_df.loc[quality_df["metric"] == "rows_total", "value"].iloc[0] * 100.0
    q = q.sort_values("coverage_pct", ascending=False)
    fig, ax = plt.subplots(figsize=(10, 5))
    ax.barh(q["metric"], q["coverage_pct"])
    ax.invert_yaxis()
    ax.set_title("Coverage by Horizon (Sample)")
    ax.set_xlabel("Coverage of total rows (%)")
    fig.tight_layout()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=220)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description="Render PNG images from generated markdown tables.")
    parser.add_argument("--symbol", required=True)
    parser.add_argument("--year", type=int, required=True)
    parser.add_argument("--month", type=int, required=True)
    args = parser.parse_args()

    symbol = args.symbol.upper()
    stem = f"{symbol}-{args.year}-{args.month:02d}"
    basic_path = TABLES / f"{stem}-basic.md"
    heatmap_path = TABLES / f"{stem}-heatmap.md"
    quality_path = TABLES / f"{stem}-data-quality.md"

    basic = _to_numeric(
        _parse_markdown_table(basic_path),
        ["adverse_1s_mean", "adverse_5s_mean", "adverse_10s_mean", "adverse_30s_mean", "adverse_60s_mean", "n"],
    )
    heatmap = _to_numeric(_parse_markdown_table(heatmap_path), ["adverse_60s_mean", "n"])
    quality = _to_numeric(_parse_markdown_table(quality_path), ["value"])

    out_dir = FIGURES / "results"
    plot_basic_table(basic, out_dir / f"{stem}-basic.png")
    plot_heatmap(heatmap, out_dir / f"{stem}-heatmap.png")
    plot_data_quality(quality, out_dir / f"{stem}-data-quality.png")
    print(f"Wrote images to {out_dir}")


if __name__ == "__main__":
    main()

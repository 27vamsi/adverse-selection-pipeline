from __future__ import annotations

import argparse
import hashlib
import io
import zipfile
from pathlib import Path

import polars as pl
import requests

from .config import DATA_PROCESSED, DATA_RAW


BASE_URL = "https://data.binance.vision/data/spot/monthly"


def _download_file(url: str, out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    response = requests.get(url, timeout=120)
    response.raise_for_status()
    out_path.write_bytes(response.content)


def _verify_checksum(file_path: Path, checksum_path: Path) -> None:
    checksum_line = checksum_path.read_text(encoding="utf-8").strip().splitlines()[0]
    expected = checksum_line.split()[0].lower()
    actual = hashlib.sha256(file_path.read_bytes()).hexdigest().lower()
    if expected != actual:
        raise ValueError(
            f"Checksum mismatch for {file_path.name}: expected {expected}, got {actual}"
        )


def _zip_to_parquet_aggtrades(zip_path: Path, parquet_path: Path) -> None:
    with zipfile.ZipFile(zip_path, "r") as zf:
        csv_names = [name for name in zf.namelist() if name.endswith(".csv")]
        if not csv_names:
            raise FileNotFoundError(f"No CSV found in zip: {zip_path}")
        csv_name = csv_names[0]
        with zf.open(csv_name) as fh:
            csv_bytes = fh.read()

    df = pl.read_csv(
        io.BytesIO(csv_bytes),
        has_header=False,
        new_columns=[
            "agg_trade_id",
            "price",
            "quantity",
            "first_trade_id",
            "last_trade_id",
            "transact_time",
            "is_buyer_maker",
            "is_best_match",
        ],
        schema_overrides={
            "agg_trade_id": pl.Int64,
            "price": pl.Float64,
            "quantity": pl.Float64,
            "first_trade_id": pl.Int64,
            "last_trade_id": pl.Int64,
            "transact_time": pl.Int64,
            "is_buyer_maker": pl.Boolean,
            "is_best_match": pl.Boolean,
        },
    ).with_columns(
        [
            (pl.col("price") * pl.col("quantity")).alias("size_usd"),
            pl.from_epoch(pl.col("transact_time"), time_unit="ms").alias("ts"),
        ]
    )
    parquet_path.parent.mkdir(parents=True, exist_ok=True)
    df.write_parquet(parquet_path, compression="zstd")


def _zip_to_parquet_bookticker(zip_path: Path, parquet_path: Path) -> None:
    with zipfile.ZipFile(zip_path, "r") as zf:
        csv_names = [name for name in zf.namelist() if name.endswith(".csv")]
        if not csv_names:
            raise FileNotFoundError(f"No CSV found in zip: {zip_path}")
        csv_name = csv_names[0]
        with zf.open(csv_name) as fh:
            csv_bytes = fh.read()

    df = pl.read_csv(
        io.BytesIO(csv_bytes),
        has_header=False,
        new_columns=[
            "update_id",
            "bid_price",
            "bid_qty",
            "ask_price",
            "ask_qty",
            "transaction_time",
            "event_time",
        ],
        schema_overrides={
            "update_id": pl.Int64,
            "bid_price": pl.Float64,
            "bid_qty": pl.Float64,
            "ask_price": pl.Float64,
            "ask_qty": pl.Float64,
            "transaction_time": pl.Int64,
            "event_time": pl.Int64,
        },
    ).with_columns(
        [
            pl.when(pl.col("event_time").is_not_null())
            .then(pl.col("event_time"))
            .otherwise(pl.col("transaction_time"))
            .alias("ts_ms"),
            ((pl.col("bid_price") + pl.col("ask_price")) / 2.0).alias("mid"),
            ((pl.col("ask_price") - pl.col("bid_price")) / ((pl.col("ask_price") + pl.col("bid_price")) / 2.0) * 1e4).alias(
                "spread_bps"
            ),
        ]
    ).with_columns(
        [
            pl.from_epoch(pl.col("ts_ms"), time_unit="ms").alias("ts"),
            (pl.col("bid_price") <= pl.col("ask_price")).alias("is_non_crossed"),
            (pl.col("spread_bps") <= 10.0).alias("is_reasonable_spread"),
        ]
    )
    parquet_path.parent.mkdir(parents=True, exist_ok=True)
    df.write_parquet(parquet_path, compression="zstd")


def _download_monthly_zip(dataset: str, symbol: str, year: int, month: int) -> Path:
    zip_name = f"{symbol}-{dataset}-{year}-{month:02d}.zip"
    zip_url = f"{BASE_URL}/{dataset}/{symbol}/{zip_name}"
    checksum_url = f"{zip_url}.CHECKSUM"
    zip_path = DATA_RAW / zip_name
    checksum_path = DATA_RAW / f"{zip_name}.CHECKSUM"

    _download_file(zip_url, zip_path)
    _download_file(checksum_url, checksum_path)
    _verify_checksum(zip_path, checksum_path)
    return zip_path


def download_aggtrades(symbol: str, year: int, month: int) -> Path:
    zip_path = _download_monthly_zip("aggTrades", symbol, year, month)
    parquet_path = DATA_PROCESSED / symbol / f"{year}-{month:02d}.parquet"
    _zip_to_parquet_aggtrades(zip_path, parquet_path)
    return parquet_path


def download_bookticker(symbol: str, year: int, month: int) -> Path:
    zip_path = _download_monthly_zip("bookTicker", symbol, year, month)
    parquet_path = DATA_PROCESSED / symbol / f"{year}-{month:02d}-bookticker.parquet"
    _zip_to_parquet_bookticker(zip_path, parquet_path)
    return parquet_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Download Binance aggTrades data with checksum.")
    parser.add_argument("--symbol", required=True)
    parser.add_argument("--year", type=int, required=True)
    parser.add_argument("--month", type=int, required=True)
    parser.add_argument(
        "--include-bookticker",
        action="store_true",
        help="Also download monthly bookTicker and convert to parquet.",
    )
    args = parser.parse_args()

    symbol = args.symbol.upper()
    out = download_aggtrades(symbol, args.year, args.month)
    print(f"Saved processed aggTrades parquet: {out}")
    if args.include_bookticker:
        out_book = download_bookticker(symbol, args.year, args.month)
        print(f"Saved processed bookTicker parquet: {out_book}")


if __name__ == "__main__":
    main()

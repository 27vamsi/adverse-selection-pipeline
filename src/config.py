from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_RAW = ROOT / "data" / "raw"
DATA_PROCESSED = ROOT / "data" / "processed"
DATA_ENRICHED = ROOT / "data" / "enriched"
FIGURES = ROOT / "figures"
TABLES = ROOT / "tables"

HORIZONS_SECONDS = [1, 5, 10, 30, 60, 300]

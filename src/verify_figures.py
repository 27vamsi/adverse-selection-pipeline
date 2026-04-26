from __future__ import annotations

import argparse
import hashlib
from pathlib import Path

from .config import FIGURES


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_figure_pair(expected: Path, candidate: Path) -> tuple[bool, str]:
    if not expected.exists():
        return (False, f"Missing expected figure: {expected}")
    if not candidate.exists():
        return (False, f"Missing candidate figure: {candidate}")
    h_expected = sha256_file(expected)
    h_candidate = sha256_file(candidate)
    if h_expected != h_candidate:
        return (
            False,
            f"Figure hash mismatch: expected={h_expected[:12]} candidate={h_candidate[:12]}",
        )
    return (True, f"Figure hash match: {expected.name}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify deterministic figure hashes.")
    parser.add_argument("--symbol", required=True)
    parser.add_argument("--year", type=int, required=True)
    parser.add_argument("--month", type=int, required=True)
    parser.add_argument(
        "--candidate-dir",
        default=str(FIGURES / "candidate"),
        help="Directory containing regenerated candidate figures.",
    )
    args = parser.parse_args()

    symbol = args.symbol.upper()
    base = f"{symbol}-{args.year}-{args.month:02d}-headline"
    expected_png = FIGURES / f"{base}.png"
    expected_svg = FIGURES / f"{base}.svg"
    candidate_dir = Path(args.candidate_dir)
    candidate_png = candidate_dir / f"{base}.png"
    candidate_svg = candidate_dir / f"{base}.svg"

    results = [
        verify_figure_pair(expected_png, candidate_png),
        verify_figure_pair(expected_svg, candidate_svg),
    ]
    for ok, msg in results:
        print(msg)
        if not ok:
            raise SystemExit(1)
    print("Figure verification passed.")


if __name__ == "__main__":
    main()

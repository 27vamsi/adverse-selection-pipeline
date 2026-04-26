from __future__ import annotations

from hypothesis import given
from hypothesis import settings
from hypothesis import strategies as st

from src.enrich import compute_adverse
import polars as pl


@given(
    st.floats(min_value=-500, max_value=500, allow_nan=False, allow_infinity=False),
    st.floats(min_value=-500, max_value=500, allow_nan=False, allow_infinity=False),
)
@settings(deadline=None)
def test_monotonic_in_adverse_direction(raw1: float, raw2: float) -> None:
    # For non-buyer-maker rows, adverse increases with raw move.
    if raw1 <= raw2:
        out = pl.DataFrame({"raw": [raw1, raw2], "is_buyer_maker": [False, False]}).with_columns(
            compute_adverse(pl.col("raw"), pl.col("is_buyer_maker")).alias("adverse")
        )["adverse"].to_list()
        assert out[0] <= out[1]


@given(st.floats(min_value=-500, max_value=500, allow_nan=False, allow_infinity=False))
@settings(deadline=None)
def test_sign_symmetry(raw: float) -> None:
    # Flipping side and raw move should preserve adverse value.
    df = pl.DataFrame(
        {
            "raw": [raw, -raw],
            "is_buyer_maker": [False, True],
        }
    ).with_columns(compute_adverse(pl.col("raw"), pl.col("is_buyer_maker")).alias("adverse"))
    a0, a1 = df["adverse"].to_list()
    assert abs(a0 - a1) < 1e-12

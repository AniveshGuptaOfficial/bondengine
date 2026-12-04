"""Edge-case tests for vectorised batch pricing."""

from datetime import date
from decimal import Decimal

import numpy as np
import pytest

from bondengine.batch import (
    BatchPricer,
    price_batch_from_curve,
    price_batch_from_yields,
    price_batch_scenarios,
)
from bondengine.curve import (
    InterpolationMethod,
    ZeroCurve,
)
from bondengine.models import DayCount, Frequency
from bondengine.pricing import Compounding, FixedRateBond
from bondengine.validation import (
    InvalidDateRangeError,
    UnknownConventionError,
)


def make_bond(
    *,
    issue_date: date = date(2022, 1, 1),
    maturity_date: date = date(2024, 1, 1),
    face_value: Decimal = Decimal("100"),
) -> FixedRateBond:
    return FixedRateBond(
        issue_date=issue_date,
        maturity_date=maturity_date,
        coupon_rate=Decimal("0.05"),
        frequency=Frequency.SEMIANNUAL,
        day_count=DayCount.THIRTY_360_BOND,
        face_value=face_value,
    )


def make_curve(reference_date: date = date(2021, 1, 1)) -> ZeroCurve:
    return ZeroCurve.from_rates(
        reference_date,
        [(1, "0.04"), (2, "0.05"), (5, "0.06")],
        interpolation=InterpolationMethod.LOG_LINEAR_DISCOUNT,
    )


def test_empty_batch_returns_empty_arrays() -> None:
    result = price_batch_from_yields([], [], 0.05)

    assert result.shape == (0,)
    assert result.clean_prices.size == 0
    assert result.yields is not None
    assert result.yields.size == 0


def test_empty_scenario_batch_returns_empty_matrix() -> None:
    result = price_batch_scenarios([], [], [0.03, 0.05])

    assert result.shape == (0, 2)


def test_empty_curve_batch_returns_empty_arrays() -> None:
    result = price_batch_from_curve([], [], make_curve())

    assert result.shape == (0,)
    assert result.yields is None


def test_mismatched_settlement_count_is_rejected() -> None:
    with pytest.raises(ValueError):
        BatchPricer(
            [make_bond()], [date(2022, 1, 1), date(2022, 1, 2)]
        )


def test_non_bond_input_is_rejected() -> None:
    with pytest.raises(TypeError):
        BatchPricer(["not a bond"], date(2022, 1, 1))


def test_settlement_before_issue_is_rejected() -> None:
    with pytest.raises(InvalidDateRangeError):
        BatchPricer([make_bond()], date(2021, 12, 31))


def test_settlement_at_or_after_maturity_is_rejected() -> None:
    with pytest.raises(InvalidDateRangeError):
        BatchPricer([make_bond()], date(2024, 1, 1))
    with pytest.raises(InvalidDateRangeError):
        BatchPricer([make_bond()], date(2024, 1, 2))


def test_compounding_sequence_length_is_checked() -> None:
    with pytest.raises(ValueError):
        BatchPricer(
            [make_bond()],
            date(2022, 1, 1),
            compounding=[Compounding.ANNUAL, Compounding.SEMIANNUAL],
        )


def test_unknown_compounding_is_rejected() -> None:
    with pytest.raises(UnknownConventionError):
        BatchPricer(
            [make_bond()],
            date(2022, 1, 1),
            compounding="Simple",
        )


@pytest.mark.parametrize(
    "yields",
    [
        [0.03, 0.05, 0.07],
        np.zeros((3, 2)),
        np.zeros((1, 1, 1)),
    ],
)
def test_invalid_yield_shapes_are_rejected(yields: object) -> None:
    with pytest.raises(ValueError):
        BatchPricer(
            [make_bond(), make_bond()], date(2022, 1, 1)
        ).price_from_yields(yields)


@pytest.mark.parametrize(
    "yields",
    [
        [0.03, float("nan")],
        [0.03, float("inf")],
        [0.03, Decimal("NaN")],
        None,
    ],
)
def test_non_finite_yields_are_rejected(yields: object) -> None:
    with pytest.raises(ValueError):
        BatchPricer(
            [make_bond(), make_bond()], date(2022, 1, 1)
        ).price_from_yields(yields)


def test_yield_at_compounding_domain_limit_is_rejected() -> None:
    with pytest.raises(ValueError):
        price_batch_from_yields(
            [make_bond()], date(2022, 1, 1), Decimal("-2")
        )


def test_negative_continuous_yield_is_allowed() -> None:
    result = price_batch_from_yields(
        [make_bond()],
        date(2022, 1, 1),
        Decimal("-0.05"),
        compounding=Compounding.CONTINUOUS,
    )

    assert result.clean_prices[0] > 100


def test_curve_type_is_checked() -> None:
    with pytest.raises(TypeError):
        BatchPricer(
            [make_bond()], date(2022, 1, 1)
        ).price_from_curve("not a curve")


def test_curve_reference_after_settlement_is_rejected() -> None:
    with pytest.raises(InvalidDateRangeError):
        price_batch_from_curve(
            [make_bond()],
            date(2022, 1, 1),
            make_curve(date(2022, 1, 2)),
        )


def test_curve_reference_equal_to_settlement_is_allowed() -> None:
    result = price_batch_from_curve(
        [make_bond()],
        date(2022, 1, 1),
        make_curve(date(2022, 1, 1)),
    )

    assert result.clean_prices.shape == (1,)
    assert np.isfinite(result.clean_prices[0])


def test_large_face_value_batch_is_finite() -> None:
    result = price_batch_from_yields(
        [make_bond(face_value=Decimal("1000000000000"))],
        date(2022, 1, 1),
        Decimal("0.05"),
    )

    assert np.isfinite(result.clean_prices[0])
    assert result.clean_prices[0] == pytest.approx(1e12)


def test_empty_scenario_vector_is_allowed() -> None:
    result = BatchPricer(
        [make_bond()], date(2022, 1, 1)
    ).price_scenarios([])

    assert result.shape == (1, 0)

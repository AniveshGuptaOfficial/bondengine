"""Edge-case tests for vectorised batch pricing."""

from datetime import date
from decimal import Decimal

import numpy as np
import pytest

from bondengine.batch import (
    BatchPriceResult,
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


def test_scalar_scenario_yield_is_broadcast() -> None:
    result = price_batch_scenarios(
        [make_bond()], date(2022, 1, 1), Decimal("0.05")
    )

    assert result.shape == (1, 1)
    assert result.yields is not None
    assert result.yields[0, 0] == 0.05


def test_generator_yields_are_accepted() -> None:
    result = price_batch_from_yields(
        [make_bond()],
        date(2022, 1, 1),
        (value for value in [Decimal("0.05")]),
    )

    assert result.shape == (1,)
    assert result.yields is not None
    assert result.yields[0] == 0.05


def valid_batch_result_kwargs() -> dict[str, object]:
    return {
        "clean_prices": np.array([100.0]),
        "dirty_prices": np.array([100.0]),
        "accrued_interest": np.array([0.0]),
        "present_value_coupons": np.array([100.0]),
        "present_value_principal": np.array([0.0]),
        "yields": np.array([0.05]),
        "settlements": (date(2022, 1, 1),),
        "face_values": np.array([100.0]),
        "compounding": (Compounding.SEMIANNUAL,),
    }


def test_batch_result_converts_list_inputs() -> None:
    kwargs = valid_batch_result_kwargs()
    for key in (
        "clean_prices",
        "dirty_prices",
        "accrued_interest",
        "present_value_coupons",
        "present_value_principal",
        "yields",
        "face_values",
    ):
        kwargs[key] = list(kwargs[key])  # type: ignore[arg-type]
    result = BatchPriceResult(**kwargs)  # type: ignore[arg-type]

    assert result.clean_prices.shape == (1,)
    assert result.yields is not None
    assert result.yields.shape == (1,)


@pytest.mark.parametrize(
    "field",
    [
        "clean_prices",
        "dirty_prices",
        "present_value_coupons",
        "present_value_principal",
        "yields",
    ],
)
def test_batch_result_price_shape_mismatch_is_rejected(
    field: str,
) -> None:
    kwargs = valid_batch_result_kwargs()
    kwargs[field] = np.array([100.0, 101.0])
    with pytest.raises(ValueError):
        BatchPriceResult(**kwargs)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("clean_prices", np.zeros((1, 1, 1))),
        ("accrued_interest", np.zeros(2)),
        ("face_values", np.zeros(2)),
        ("settlements", (date(2022, 1, 1), date(2022, 1, 2))),
        (
            "compounding",
            (Compounding.ANNUAL, Compounding.SEMIANNUAL),
        ),
    ],
)
def test_batch_result_metadata_shape_mismatch_is_rejected(
    field: str, value: object
) -> None:
    kwargs = valid_batch_result_kwargs()
    kwargs[field] = value
    with pytest.raises(ValueError):
        BatchPriceResult(**kwargs)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("bad_spread", "expected_error"),
    [
        (True, TypeError),
        ([False, True], TypeError),
        ("not-a-number", TypeError),
        ([0.01], ValueError),
        ([0.01, 0.02, 0.03], ValueError),
        ([[0.01, 0.02]], ValueError),
        (float("nan"), ValueError),
        ([0.01, float("inf")], ValueError),
    ],
)
def test_batch_curve_rejects_invalid_spread(
    bad_spread: object, expected_error: type[Exception]
) -> None:
    bonds = (make_bond(), make_bond(face_value=Decimal("200")))
    curve = ZeroCurve.flat(date(2022, 1, 1), "0.05")
    pricer = BatchPricer(bonds, date(2022, 4, 1))

    with pytest.raises(expected_error):
        pricer.price_from_curve(curve, spread=bad_spread)


"""Unit tests for vectorised batch pricing."""

from datetime import date
from decimal import Decimal

import numpy as np

from bondengine.batch import (
    BatchPricer,
    price_batch_from_curve,
    price_batch_from_yields,
    price_batch_scenarios,
)
from bondengine.curve import (
    InterpolationMethod,
    ZeroCurve,
    price_from_curve,
)
from bondengine.models import DayCount, Frequency
from bondengine.pricing import (
    Compounding,
    FixedRateBond,
    price_from_yield,
)


def make_bonds() -> tuple[FixedRateBond, ...]:
    return (
        FixedRateBond(
            issue_date=date(2022, 1, 1),
            maturity_date=date(2024, 1, 1),
            coupon_rate=Decimal("0.05"),
            frequency=Frequency.SEMIANNUAL,
            day_count=DayCount.THIRTY_360_BOND,
        ),
        FixedRateBond(
            issue_date=date(2021, 3, 15),
            maturity_date=date(2025, 3, 15),
            coupon_rate=Decimal("0.03"),
            frequency=Frequency.ANNUAL,
            day_count=DayCount.ACT_365F,
        ),
        FixedRateBond(
            issue_date=date(2020, 6, 30),
            maturity_date=date(2023, 6, 30),
            coupon_rate=Decimal("0.08"),
            frequency=Frequency.QUARTERLY,
            day_count=DayCount.ACT_360,
            face_value=Decimal("1000"),
        ),
    )


SETTLEMENTS = (
    date(2022, 4, 1),
    date(2022, 6, 15),
    date(2021, 8, 1),
)
YIELDS = (Decimal("0.05"), Decimal("0.04"), Decimal("0.06"))


def test_batch_prices_match_decimal_reference() -> None:
    bonds = make_bonds()
    result = price_batch_from_yields(bonds, SETTLEMENTS, YIELDS)

    assert result.shape == (3,)
    assert result.bond_count == 3
    assert result.scenario_count == 1
    assert len(result) == 3
    assert result.settlements == SETTLEMENTS

    for index, (bond, settlement, yield_rate) in enumerate(
        zip(bonds, SETTLEMENTS, YIELDS)
    ):
        exact = price_from_yield(bond, settlement, yield_rate)
        assert abs(
            result.clean_prices[index] - float(exact.clean_price)
        ) < 1e-10
        assert abs(
            result.dirty_prices[index] - float(exact.dirty_price)
        ) < 1e-10
        assert abs(
            result.accrued_interest[index]
            - float(exact.accrued_interest)
        ) < 1e-12
        assert abs(
            result.present_value_coupons[index]
            - float(exact.present_value_coupons)
        ) < 1e-10
        assert abs(
            result.present_value_principal[index]
            - float(exact.present_value_principal)
        ) < 1e-10


def test_price_components_and_clean_dirty_identity() -> None:
    result = price_batch_from_yields(
        make_bonds(), SETTLEMENTS, YIELDS
    )

    np.testing.assert_allclose(
        result.clean_prices,
        result.dirty_prices - result.accrued_interest,
        rtol=0.0,
        atol=1e-13,
    )
    np.testing.assert_allclose(
        result.dirty_prices,
        result.present_value_coupons
        + result.present_value_principal,
        rtol=0.0,
        atol=1e-13,
    )
    assert result.price is result.clean_prices


def test_scalar_yield_is_broadcast() -> None:
    result = price_batch_from_yields(
        make_bonds(), SETTLEMENTS, Decimal("0.05")
    )

    assert result.shape == (3,)
    assert result.yields.shape == (3,)
    assert np.all(result.yields == 0.05)
    for index, bond in enumerate(make_bonds()):
        exact = price_from_yield(
            bond, SETTLEMENTS[index], Decimal("0.05")
        )
        assert abs(
            result.clean_prices[index] - float(exact.clean_price)
        ) < 1e-10


def test_scenario_matrix_preserves_second_dimension() -> None:
    result = price_batch_scenarios(
        make_bonds(), SETTLEMENTS, [0.03, 0.05, 0.07]
    )

    assert result.shape == (3, 3)
    assert result.scenario_count == 3
    assert result.yields.shape == (3, 3)
    for scenario, yield_rate in enumerate([0.03, 0.05, 0.07]):
        expected = price_batch_from_yields(
            make_bonds(), SETTLEMENTS, yield_rate
        )
        np.testing.assert_allclose(
            result.clean_prices[:, scenario],
            expected.clean_prices,
            rtol=0.0,
            atol=1e-12,
        )


def test_scenario_broadcast_from_one_row() -> None:
    scenarios = np.array([[0.03, 0.05, 0.07]])
    result = BatchPricer(
        make_bonds(), SETTLEMENTS
    ).price_scenarios(scenarios)

    assert result.shape == (3, 3)
    expected = price_batch_scenarios(
        make_bonds(), SETTLEMENTS, [0.03, 0.05, 0.07]
    )
    np.testing.assert_allclose(
        result.clean_prices,
        expected.clean_prices,
        rtol=0.0,
        atol=1e-12,
    )


def test_two_dimensional_per_bond_yields_are_supported() -> None:
    yields = np.array(
        [
            [0.03, 0.05],
            [0.04, 0.06],
            [0.02, 0.08],
        ]
    )
    result = BatchPricer(
        make_bonds(), SETTLEMENTS
    ).price_from_yields(yields)

    assert result.shape == (3, 2)
    for row in range(3):
        for scenario in range(2):
            exact = price_from_yield(
                make_bonds()[row],
                SETTLEMENTS[row],
                Decimal(str(yields[row, scenario])),
            )
            assert abs(
                result.clean_prices[row, scenario]
                - float(exact.clean_price)
            ) < 1e-10


def test_mixed_compounding_is_supported() -> None:
    conventions = (
        Compounding.CONTINUOUS,
        Compounding.ANNUAL,
        Compounding.QUARTERLY,
    )
    result = BatchPricer(
        make_bonds(), SETTLEMENTS, compounding=conventions
    ).price_from_yields(YIELDS)

    assert result.compounding == conventions
    for index, (bond, settlement, yield_rate, convention) in enumerate(
        zip(make_bonds(), SETTLEMENTS, YIELDS, conventions)
    ):
        exact = price_from_yield(
            bond,
            settlement,
            yield_rate,
            compounding=convention,
        )
        assert abs(
            result.clean_prices[index] - float(exact.clean_price)
        ) < 1e-10


def test_curve_batch_prices_match_decimal_reference() -> None:
    curve = ZeroCurve.from_rates(
        date(2021, 1, 1),
        [(1, "0.04"), (2, "0.05"), (5, "0.06")],
        interpolation=InterpolationMethod.LOG_LINEAR_DISCOUNT,
        compounding=Compounding.SEMIANNUAL,
    )
    result = price_batch_from_curve(make_bonds(), SETTLEMENTS, curve)

    assert result.shape == (3,)
    assert result.yields is None
    assert result.curve_reference_date == curve.reference_date
    for index, (bond, settlement) in enumerate(
        zip(make_bonds(), SETTLEMENTS)
    ):
        exact = price_from_curve(bond, settlement, curve)
        assert abs(
            result.clean_prices[index] - float(exact.clean_price)
        ) < 1e-10
        assert abs(
            result.dirty_prices[index] - float(exact.dirty_price)
        ) < 1e-10


def test_curve_batch_supports_linear_zero_interpolation() -> None:
    curve = ZeroCurve.from_rates(
        date(2021, 1, 1),
        [(1, "0.04"), (2, "0.05"), (5, "0.06")],
        interpolation=InterpolationMethod.LINEAR_ZERO,
        compounding=Compounding.SEMIANNUAL,
    )
    result = price_batch_from_curve(make_bonds(), SETTLEMENTS, curve)

    for index, (bond, settlement) in enumerate(
        zip(make_bonds(), SETTLEMENTS)
    ):
        exact = price_from_curve(bond, settlement, curve)
        assert abs(
            result.clean_prices[index] - float(exact.clean_price)
        ) < 1e-10


def test_per_100_properties() -> None:
    result = price_batch_from_yields(
        make_bonds(), SETTLEMENTS, YIELDS
    )

    expected = result.clean_prices / result.face_values * 100.0
    np.testing.assert_allclose(
        result.clean_prices_per_100, expected, rtol=0.0, atol=1e-12
    )
    np.testing.assert_allclose(
        result.accrued_interest_per_100,
        result.accrued_interest / result.face_values * 100.0,
        rtol=0.0,
        atol=1e-12,
    )
    np.testing.assert_allclose(
        result.dirty_prices_per_100,
        result.dirty_prices / result.face_values * 100.0,
        rtol=0.0,
        atol=1e-12,
    )


def test_batch_pricer_exposes_inputs() -> None:
    bonds = make_bonds()
    pricer = BatchPricer(bonds, SETTLEMENTS)

    assert pricer.bonds == bonds
    assert pricer.settlements == SETTLEMENTS
    assert len(pricer) == 3
    assert pricer.max_cash_flows >= 4
    assert all(
        convention is Compounding.SEMIANNUAL
        or convention is Compounding.ANNUAL
        or convention is Compounding.QUARTERLY
        for convention in pricer.compounding
    )


def test_curve_batch_scalar_and_vector_spread_match_decimal() -> None:
    curve = ZeroCurve.from_rates(
        date(2021, 1, 1),
        [(1, "0.04"), (2, "0.05"), (5, "0.06")],
        interpolation=InterpolationMethod.LOG_LINEAR_DISCOUNT,
    )
    bonds = make_bonds()

    scalar_result = price_batch_from_curve(
        bonds, SETTLEMENTS, curve, spread="0.0125"
    )
    for index, (bond, settlement) in enumerate(zip(bonds, SETTLEMENTS)):
        exact = price_from_curve(
            bond, settlement, curve, spread=Decimal("0.0125")
        )
        assert abs(
            scalar_result.clean_prices[index] - float(exact.clean_price)
        ) < 1e-10

    per_bond_spreads = [Decimal("-0.005"), Decimal("0"), Decimal("0.02")]
    vector_result = price_batch_from_curve(
        bonds, SETTLEMENTS, curve, spread=per_bond_spreads
    )
    for index, (bond, settlement, spread) in enumerate(
        zip(bonds, SETTLEMENTS, per_bond_spreads)
    ):
        exact = price_from_curve(bond, settlement, curve, spread=spread)
        assert abs(
            vector_result.clean_prices[index] - float(exact.clean_price)
        ) < 1e-10
        assert abs(
            vector_result.dirty_prices[index] - float(exact.dirty_price)
        ) < 1e-10

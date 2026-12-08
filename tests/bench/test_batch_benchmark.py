"""Performance benchmarks for single-bond and vectorised batch pricing.

Run with:

    pytest -m benchmark --benchmark-only -q tests/bench

The normal test suite excludes this module via ``pytest.ini``.
"""

from datetime import date
from decimal import Decimal

import numpy as np
import pytest

from bondengine.batch import BatchPricer
from bondengine.curve import InterpolationMethod, ZeroCurve
from bondengine.models import DayCount, Frequency
from bondengine.pricing import FixedRateBond, price_from_yield
from bondengine.yieldsolver import yield_from_price

pytestmark = pytest.mark.benchmark

BOND_COUNT = 1_000
BOND_COUNT_10K = 10_000
BOND_COUNT_100K = 100_000
SETTLEMENT = date(2022, 4, 1)
BOND = FixedRateBond(
    issue_date=date(2022, 1, 1),
    maturity_date=date(2032, 1, 1),
    coupon_rate=Decimal("0.06"),
    frequency=Frequency.SEMIANNUAL,
    day_count=DayCount.THIRTY_360_BOND,
)
BONDS = (BOND,) * BOND_COUNT
BONDS_10K = (BOND,) * BOND_COUNT_10K
BONDS_100K = (BOND,) * BOND_COUNT_100K
YIELDS = np.linspace(-0.01, 0.15, BOND_COUNT)
YIELDS_10K = np.linspace(-0.01, 0.15, BOND_COUNT_10K)
YIELDS_100K = np.linspace(-0.01, 0.15, BOND_COUNT_100K)
SCENARIOS = np.linspace(0.01, 0.12, 25)
CURVE = ZeroCurve.from_rates(
    date(2021, 1, 1),
    [(1, "0.04"), (5, "0.05"), (10, "0.06")],
    interpolation=InterpolationMethod.LOG_LINEAR_DISCOUNT,
)
PRICER = BatchPricer(BONDS, SETTLEMENT)
PRICER_10K = BatchPricer(BONDS_10K, SETTLEMENT)
PRICER_100K = BatchPricer(BONDS_100K, SETTLEMENT)
TARGET_CLEAN_PRICE = price_from_yield(
    BOND, SETTLEMENT, Decimal("0.055")
).clean_price


def test_single_bond_decimal_price_from_yield(benchmark) -> None:
    result = benchmark(
        price_from_yield, BOND, SETTLEMENT, Decimal("0.055")
    )

    assert result.clean_price > 0


def test_single_bond_yield_from_price(benchmark) -> None:
    result = benchmark(
        yield_from_price, BOND, SETTLEMENT, TARGET_CLEAN_PRICE
    )

    assert result.converged


def test_batch_compilation_1000_bonds(benchmark) -> None:
    pricer = benchmark(BatchPricer, BONDS, SETTLEMENT)

    assert len(pricer) == BOND_COUNT


def test_batch_yield_pricing_1000_bonds(benchmark) -> None:
    result = benchmark(PRICER.price_from_yields, YIELDS)

    assert result.shape == (BOND_COUNT,)


def test_batch_yield_pricing_10000_bonds(benchmark) -> None:
    result = benchmark(PRICER_10K.price_from_yields, YIELDS_10K)

    assert result.shape == (BOND_COUNT_10K,)


def test_batch_yield_pricing_100000_bonds(benchmark) -> None:
    result = benchmark(PRICER_100K.price_from_yields, YIELDS_100K)

    assert result.shape == (BOND_COUNT_100K,)


def test_batch_scenario_pricing_1000_bonds_25_scenarios(
    benchmark,
) -> None:
    result = benchmark(PRICER.price_scenarios, SCENARIOS)

    assert result.shape == (BOND_COUNT, len(SCENARIOS))


def test_batch_curve_pricing_1000_bonds(benchmark) -> None:
    result = benchmark(PRICER.price_from_curve, CURVE)

    assert result.shape == (BOND_COUNT,)


def test_batch_curve_pricing_with_spread_1000_bonds(benchmark) -> None:
    result = benchmark(PRICER.price_from_curve, CURVE, spread=0.015)

    assert result.shape == (BOND_COUNT,)


def test_decimal_reference_pricing_100_bonds(benchmark) -> None:
    def run_reference() -> list[object]:
        return [
            price_from_yield(BOND, SETTLEMENT, Decimal("0.05"))
            for _ in range(100)
        ]

    results = benchmark(run_reference)

    assert len(results) == 100

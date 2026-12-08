#!/usr/bin/env python3
"""End-to-end evaluation for the bond-pricing engine.

Run from the repository root:

    python run_eval.py
    python run_eval.py --quick
    python run_eval.py --json
    python run_eval.py --output reports/eval.json
"""

from __future__ import annotations

import argparse
import json
import platform
import sys
import time
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from bondengine.batch import BatchPricer
from bondengine.curve import (
    InterpolationMethod,
    ZeroCurve,
    price_from_curve,
)
from bondengine.daycount import DECIMAL_PRECISION, day_count, year_fraction
from bondengine.demand import LogLinearDemand, fit_log_linear_demand
from bondengine.models import DayCount, Frequency
from bondengine.pricing import Compounding, FixedRateBond, price_from_yield
from bondengine.risk import risk_metrics
from bondengine.yieldsolver import yield_from_price


@dataclass(frozen=True, slots=True)
class Check:
    """One pass/fail evaluation check."""

    name: str
    passed: bool
    detail: str


def _record(
    checks: list[Check],
    name: str,
    condition: bool,
    detail: str,
) -> None:
    checks.append(Check(name=name, passed=bool(condition), detail=detail))


def _jsonable(value: Any) -> Any:
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, dict):
        return {key: _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    return value


def _make_templates() -> tuple[FixedRateBond, ...]:
    return (
        FixedRateBond(
            issue_date=date(2022, 1, 1),
            maturity_date=date(2032, 1, 1),
            coupon_rate=Decimal("0.06"),
            frequency=Frequency.SEMIANNUAL,
            day_count=DayCount.THIRTY_360_BOND,
        ),
        FixedRateBond(
            issue_date=date(2021, 3, 15),
            maturity_date=date(2029, 3, 15),
            coupon_rate=Decimal("0.04"),
            frequency=Frequency.ANNUAL,
            day_count=DayCount.ACT_365F,
        ),
        FixedRateBond(
            issue_date=date(2022, 6, 30),
            maturity_date=date(2027, 6, 30),
            coupon_rate=Decimal("0.08"),
            frequency=Frequency.QUARTERLY,
            day_count=DayCount.ACT_360,
        ),
        FixedRateBond(
            issue_date=date(2020, 1, 31),
            maturity_date=date(2030, 1, 31),
            coupon_rate=Decimal("0.05"),
            frequency=Frequency.SEMIANNUAL,
            day_count=DayCount.THIRTY_E_360,
            face_value=Decimal("1000"),
        ),
    )


def run_eval(*, quick: bool = False) -> dict[str, Any]:
    """Run the deterministic evaluation suite and return a report."""
    checks: list[Check] = []
    metrics: dict[str, Any] = {}

    # Hand-worked day-count example.
    day_count_start = date(2023, 1, 31)
    day_count_end = date(2023, 3, 31)
    thirty_360_days = day_count(
        day_count_start,
        day_count_end,
        DayCount.THIRTY_360_BOND,
    )
    actual_days = (day_count_end - day_count_start).days
    _record(
        checks,
        "30/360 hand-worked example",
        thirty_360_days == 60,
        f"{thirty_360_days} days from 2023-01-31 to 2023-03-31",
    )
    _record(
        checks,
        "ACT hand-worked example",
        actual_days == 59,
        f"{actual_days} actual days from 2023-01-31 to 2023-03-31",
    )
    _record(
        checks,
        "30/360 year fraction",
        year_fraction(
            day_count_start,
            day_count_end,
            DayCount.THIRTY_360_BOND,
        )
        == Decimal(60) / Decimal(360),
        "60 / 360",
    )

    # Additivity is meaningful for the ACT conventions, not 30/360.
    first, middle, last = (
        date(2023, 1, 15),
        date(2023, 6, 30),
        date(2024, 2, 15),
    )
    for convention in (
        DayCount.ACT_360,
        DayCount.ACT_365F,
        DayCount.ACT_ACT_ISDA,
    ):
        split = year_fraction(
            first, middle, convention
        ) + year_fraction(middle, last, convention)
        whole = year_fraction(first, last, convention)
        difference = abs(split - whole)
        _record(
            checks,
            f"{convention.value} additivity",
            difference < Decimal("1e-25"),
            f"split/whole difference {difference}",
        )

    # Schedule and exact pricing.
    bond = FixedRateBond(
        issue_date=date(2022, 1, 1),
        maturity_date=date(2024, 1, 1),
        coupon_rate=Decimal("0.05"),
        frequency=Frequency.SEMIANNUAL,
        day_count=DayCount.THIRTY_360_BOND,
    )
    _record(
        checks,
        "coupon schedule",
        len(bond.schedule.periods) == 4
        and not any(period.is_stub for period in bond.schedule.periods),
        f"{len(bond.schedule.periods)} regular periods",
    )
    par = price_from_yield(bond, date(2022, 1, 1), Decimal("0.05"))
    _record(
        checks,
        "par bond at coupon date",
        par.clean_price == Decimal(100)
        and par.dirty_price == Decimal(100)
        and par.accrued_interest == Decimal(0),
        f"clean={par.clean_price}, dirty={par.dirty_price}",
    )
    mid_period = price_from_yield(
        bond, date(2022, 4, 1), Decimal("0.05")
    )
    _record(
        checks,
        "clean/dirty/accrued identity",
        mid_period.clean_price
        == mid_period.dirty_price - mid_period.accrued_interest,
        f"accrued={mid_period.accrued_interest}",
    )

    # Yield solving.
    true_yield = Decimal("0.06123")
    target = price_from_yield(
        bond, date(2022, 4, 1), true_yield
    ).clean_price
    solved = yield_from_price(
        bond,
        date(2022, 4, 1),
        target,
        initial_guess=Decimal("0.05"),
    )
    yield_error = abs(solved.yield_rate - true_yield)
    _record(
        checks,
        "yield solver round trip",
        yield_error < Decimal("1e-16"),
        f"error={yield_error}, iterations={solved.iterations}",
    )
    metrics["yield_solver_iterations"] = solved.iterations
    metrics["yield_solver_error"] = str(yield_error)

    # Risk metrics.
    risk = risk_metrics(bond, date(2022, 4, 1), Decimal("0.05"))
    _record(
        checks,
        "risk metrics are positive",
        risk.modified_duration > 0
        and risk.convexity > 0
        and risk.dv01 > 0,
        f"modified duration={risk.modified_duration}, "
        f"convexity={risk.convexity}, DV01={risk.dv01}",
    )
    metrics["modified_duration"] = str(risk.modified_duration)
    metrics["convexity"] = str(risk.convexity)
    metrics["dv01"] = str(risk.dv01)

    # A flat continuous curve must reproduce continuous-yield pricing.
    curve = ZeroCurve.flat(
        date(2022, 4, 1),
        Decimal("0.05"),
        compounding=Compounding.CONTINUOUS,
        day_count=bond.day_count,
    )
    curve_price = price_from_curve(bond, date(2022, 4, 1), curve)
    continuous_price = price_from_yield(
        bond,
        date(2022, 4, 1),
        Decimal("0.05"),
        compounding=Compounding.CONTINUOUS,
    )
    curve_error = abs(curve_price.clean_price - continuous_price.clean_price)
    _record(
        checks,
        "flat curve matches continuous yield",
        curve_error < Decimal("1e-20"),
        f"price difference={curve_error}",
    )

    spread_curve_price = price_from_curve(
        bond, date(2022, 4, 1), curve, spread=Decimal("0.01")
    )
    spread_yield_price = price_from_yield(
        bond,
        date(2022, 4, 1),
        Decimal("0.06"),
        compounding=Compounding.CONTINUOUS,
    )
    spread_error = abs(
        spread_curve_price.clean_price - spread_yield_price.clean_price
    )
    _record(
        checks,
        "curve with spread matches shifted yield",
        spread_error < Decimal("1e-20"),
        f"price difference={spread_error}",
    )

    # Log-linear demand calibration.
    demand = LogLinearDemand.from_point_elasticity(
        Decimal(100), Decimal(100), Decimal("1.5")
    )
    prices = [80, 90, 100, 110, 120]
    quantities = [demand.quantity(price) for price in prices]
    fitted = fit_log_linear_demand(prices, quantities)
    _record(
        checks,
        "demand elasticity recovery",
        abs(fitted.elasticity - Decimal("1.5")) < Decimal("1e-20"),
        f"elasticity={fitted.elasticity}",
    )
    _record(
        checks,
        "demand R-squared",
        fitted.r_squared is not None
        and abs(fitted.r_squared - 1) < Decimal("1e-20"),
        f"R-squared={fitted.r_squared}",
    )
    demand_round_trip = demand.price(demand.quantity(Decimal(100)))
    _record(
        checks,
        "demand price/quantity round trip",
        abs(demand_round_trip - Decimal(100)) < Decimal("1e-20"),
        f"round-trip price={demand_round_trip}",
    )

    # Vectorised batch pricing against the Decimal reference.
    templates = _make_templates()
    bond_count = 100 if quick else 1000
    bonds = tuple(templates[index % len(templates)] for index in range(bond_count))
    settlement = date(2022, 8, 15)
    batch_yields = np.linspace(0.01, 0.10, bond_count)
    exact_count = min(25 if not quick else 10, bond_count)

    setup_start = time.perf_counter()
    pricer = BatchPricer(bonds, settlement)
    setup_seconds = time.perf_counter() - setup_start

    pricing_start = time.perf_counter()
    batch = pricer.price_from_yields(batch_yields)
    pricing_seconds = time.perf_counter() - pricing_start

    exact_start = time.perf_counter()
    exact_prices = [
        price_from_yield(
            bonds[index],
            settlement,
            Decimal(str(batch_yields[index])),
        )
        for index in range(exact_count)
    ]
    exact_seconds = time.perf_counter() - exact_start
    max_batch_error = max(
        abs(batch.clean_prices[index] - float(exact_prices[index].clean_price))
        for index in range(exact_count)
    )

    _record(
        checks,
        "batch result shape",
        batch.shape == (bond_count,),
        f"shape={batch.shape}",
    )
    _record(
        checks,
        "batch matches Decimal reference",
        max_batch_error < 1e-9,
        f"max clean-price error={max_batch_error:.3e} over {exact_count} bonds",
    )

    scenario_start = time.perf_counter()
    scenario = pricer.price_scenarios(np.linspace(0.01, 0.10, 10))
    scenario_seconds = time.perf_counter() - scenario_start
    _record(
        checks,
        "scenario matrix shape",
        scenario.shape == (bond_count, 10),
        f"shape={scenario.shape}",
    )

    batch_curve = ZeroCurve.from_rates(
        date(2021, 1, 1),
        [(1, "0.03"), (5, "0.05"), (10, "0.06")],
        interpolation=InterpolationMethod.LOG_LINEAR_DISCOUNT,
        compounding=Compounding.CONTINUOUS,
    )
    curve_start = time.perf_counter()
    curve_batch = pricer.price_from_curve(batch_curve, spread=0.01)
    curve_seconds = time.perf_counter() - curve_start
    max_curve_error = max(
        abs(
            curve_batch.clean_prices[index]
            - float(
                price_from_curve(
                    bonds[index],
                    settlement,
                    batch_curve,
                    spread=Decimal("0.01"),
                ).clean_price
            )
        )
        for index in range(exact_count)
    )
    _record(
        checks,
        "batch curve matches Decimal reference",
        max_curve_error < 1e-9,
        f"max clean-price error={max_curve_error:.3e}",
    )

    per_bond_batch = pricing_seconds / bond_count
    per_bond_exact = exact_seconds / exact_count
    metrics.update(
        {
            "batch_bonds": bond_count,
            "batch_setup_seconds": round(setup_seconds, 6),
            "batch_pricing_seconds": round(pricing_seconds, 6),
            "batch_bonds_per_second": round(bond_count / pricing_seconds, 1),
            "batch_max_abs_error": max_batch_error,
            "scenario_pricing_seconds": round(scenario_seconds, 6),
            "curve_pricing_seconds": round(curve_seconds, 6),
            "curve_max_abs_error": max_curve_error,
            "decimal_reference_bonds": exact_count,
            "decimal_reference_seconds": round(exact_seconds, 6),
            "batch_speedup_vs_decimal": round(
                per_bond_exact / per_bond_batch, 1
            ),
        }
    )

    return {
        "engine": "bondengine",
        "python": platform.python_version(),
        "numpy": np.__version__,
        "decimal_precision": DECIMAL_PRECISION,
        "quick": quick,
        "checks": [
            {
                "name": check.name,
                "passed": check.passed,
                "detail": check.detail,
            }
            for check in checks
        ],
        "metrics": metrics,
        "passed": all(check.passed for check in checks),
    }


def print_report(report: dict[str, Any]) -> None:
    print("BondEngine end-to-end evaluation")
    print(
        f"Python {report['python']} | NumPy {report['numpy']} | "
        f"Decimal precision {report['decimal_precision']}"
    )
    print()

    for check in report["checks"]:
        status = "PASS" if check["passed"] else "FAIL"
        print(f"[{status}] {check['name']}: {check['detail']}")

    metrics = report["metrics"]
    print()
    print(
        f"Batch: {metrics['batch_bonds']} bonds in "
        f"{metrics['batch_pricing_seconds']:.6f}s "
        f"({metrics['batch_bonds_per_second']:.1f} bonds/s)"
    )
    print(
        f"Scenario batch: {metrics['scenario_pricing_seconds']:.6f}s | "
        f"Curve batch: {metrics['curve_pricing_seconds']:.6f}s"
    )
    print(
        f"Decimal reference: {metrics['decimal_reference_bonds']} bonds in "
        f"{metrics['decimal_reference_seconds']:.6f}s | "
        f"batch speedup ~{metrics['batch_speedup_vs_decimal']:.1f}x"
    )
    passed = sum(1 for check in report["checks"] if check["passed"])
    total = len(report["checks"])
    print()
    print(f"Result: {passed}/{total} checks passed")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run the bond-pricing engine evaluation suite."
    )
    parser.add_argument(
        "--quick",
        action="store_true",
        help="use a smaller batch and fewer reference comparisons",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="print the report as JSON",
    )
    parser.add_argument(
        "--output",
        type=Path,
        help="write the JSON report to this path",
    )
    args = parser.parse_args(argv)

    report = run_eval(quick=args.quick)
    payload = json.dumps(_jsonable(report), indent=2)

    if args.output is not None:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(payload + "\n", encoding="utf-8")

    if args.as_json:
        print(payload)
    else:
        print_report(report)

    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

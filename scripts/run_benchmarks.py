#!/usr/bin/env python3
"""Latency percentile (p50/p95/p99) and throughput benchmark report."""

from __future__ import annotations

import os
import platform
import sys
import time
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from bondengine.batch import BatchPricer
from bondengine.curve import InterpolationMethod, ZeroCurve
from bondengine.models import DayCount, Frequency
from bondengine.pricing import FixedRateBond, price_from_yield
from bondengine.risk import risk_metrics
from bondengine.yieldsolver import yield_from_price


def _measure_percentiles_ms(
    fn,
    *,
    warmup: int = 10,
    runs: int = 200,
) -> dict[str, float]:
    for _ in range(warmup):
        fn()
    samples_ms = np.empty(runs, dtype=np.float64)
    for idx in range(runs):
        t0 = time.perf_counter()
        fn()
        samples_ms[idx] = (time.perf_counter() - t0) * 1000.0
    return {
        "p50_ms": float(np.percentile(samples_ms, 50)),
        "p95_ms": float(np.percentile(samples_ms, 95)),
        "p99_ms": float(np.percentile(samples_ms, 99)),
        "mean_ms": float(np.mean(samples_ms)),
    }


def _cpu_name() -> str:
    try:
        import cpuinfo

        return str(cpuinfo.get_cpu_info().get("brand_raw", platform.processor()))
    except Exception:
        return platform.processor() or "unknown"


def main() -> int:
    settlement = date(2022, 4, 1)
    bond = FixedRateBond(
        issue_date=date(2022, 1, 1),
        maturity_date=date(2032, 1, 1),
        coupon_rate=Decimal("0.06"),
        frequency=Frequency.SEMIANNUAL,
        day_count=DayCount.THIRTY_360_BOND,
    )
    target_price = price_from_yield(bond, settlement, Decimal("0.055")).clean_price
    curve = ZeroCurve.from_rates(
        date(2021, 1, 1),
        [(1, "0.04"), (5, "0.05"), (10, "0.06")],
        interpolation=InterpolationMethod.LOG_LINEAR_DISCOUNT,
    )

    print("Environment")
    print(f"  OS: {platform.platform()}")
    print(f"  CPU: {_cpu_name()} ({os.cpu_count()} logical cores)")
    print(f"  Python: {platform.python_version()} | NumPy: {np.__version__}")
    print()

    single_price = _measure_percentiles_ms(
        lambda: price_from_yield(bond, settlement, Decimal("0.055")),
        runs=300,
    )
    single_yield = _measure_percentiles_ms(
        lambda: yield_from_price(bond, settlement, target_price),
        runs=150,
    )
    single_risk = _measure_percentiles_ms(
        lambda: risk_metrics(bond, settlement, Decimal("0.055")),
        runs=300,
    )

    print("Single-bond Decimal latency (ms)")
    for label, stats in (
        ("price_from_yield", single_price),
        ("yield_from_price", single_yield),
        ("risk_metrics", single_risk),
    ):
        print(
            f"  {label:<18} p50={stats['p50_ms']:.3f}  "
            f"p95={stats['p95_ms']:.3f}  p99={stats['p99_ms']:.3f}  "
            f"mean={stats['mean_ms']:.3f}"
        )
    print()

    print("Batch throughput (cached template compilation vs vectorised pricing)")
    for size in (1_000, 10_000, 100_000):
        bonds = (bond,) * size
        yields = np.linspace(-0.01, 0.15, size)
        t0 = time.perf_counter()
        pricer = BatchPricer(bonds, settlement)
        compile_ms = (time.perf_counter() - t0) * 1000.0
        runs = 100 if size <= 10_000 else 25
        stats = _measure_percentiles_ms(
            lambda: pricer.price_from_yields(yields),
            warmup=5,
            runs=runs,
        )
        bonds_per_sec = size / (stats["p50_ms"] / 1000.0)
        print(
            f"  {size:>7,d} bonds  compile={compile_ms:>7.2f} ms  "
            f"p50={stats['p50_ms']:>6.3f} ms  p95={stats['p95_ms']:>6.3f} ms  "
            f"p99={stats['p99_ms']:>6.3f} ms  throughput={bonds_per_sec:>10,.0f} bonds/s"
        )

    print()
    distinct_bonds = tuple(
        FixedRateBond(
            issue_date=date(2022, 1, 1) + timedelta(days=i % 28),
            maturity_date=date(2030 + (i % 5), 1, 1) + timedelta(days=i % 28),
            coupon_rate=Decimal("0.04") + Decimal(i % 40) * Decimal("0.001"),
            frequency=Frequency.SEMIANNUAL,
            day_count=DayCount.THIRTY_360_BOND,
        )
        for i in range(1_000)
    )
    t0 = time.perf_counter()
    distinct_pricer = BatchPricer(distinct_bonds, settlement)
    distinct_compile_ms = (time.perf_counter() - t0) * 1000.0
    curve_stats = _measure_percentiles_ms(
        lambda: distinct_pricer.price_from_curve(curve, spread=0.015),
        warmup=5,
        runs=50,
    )
    print(
        f"  1,000 distinct bonds  compile={distinct_compile_ms:.2f} ms  "
        f"curve+spread p50={curve_stats['p50_ms']:.3f} ms  "
        f"p95={curve_stats['p95_ms']:.3f} ms"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


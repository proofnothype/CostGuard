
import sqlite3
import pytest

from decimal import Decimal
from contextlib import closing

from src.reporting import (
    DB_PATH,
    get_latest_run,
    validate_claims,
    load_rates,
    to_gbp_minor,
    regional_savings,
    regional_benchmark
)


@pytest.fixture
def report_db():

    with closing(
        sqlite3.connect(DB_PATH)
    ) as source:

        with closing(
            sqlite3.connect(":memory:")
        ) as connection:

            source.backup(connection)

            connection.execute(
                "PRAGMA foreign_keys = ON"
            )

            yield connection


def test_currency_conversion():

    rates = {

        ("2025-01", "GBP"): Decimal("1"),
        ("2025-01", "EUR"): Decimal("0.85"),
        ("2025-01", "USD"): Decimal("0.79"),
        ("2025-01", "AUD"): Decimal("0.51")

    }

    assert to_gbp_minor(
        80000, "2025-01", "GBP", rates
    ) == 80000

    assert to_gbp_minor(
        80000, "2025-01", "EUR", rates
    ) == 68000

    assert to_gbp_minor(
        80000, "2025-01", "USD", rates
    ) == 63200

    assert to_gbp_minor(
        80000, "2025-01", "AUD", rates
    ) == 40800

    # Verify rounding: 10 cents x 0.85
    # equals 8.5 pence, rounded to 9 pence.

    assert to_gbp_minor(
        10, "2025-01", "EUR", rates
    ) == 9


def test_regional_savings(report_db):

    run_id = get_latest_run(report_db)

    results = validate_claims(
        report_db, run_id
    )

    rates = load_rates(
        report_db, run_id
    )

    summary = regional_savings(
        report_db,
        run_id,
        results,
        rates
    )

    assert len(summary) == 4

    assert sum(
        row["submitted_claims"]
        for row in summary
    ) == 1200

    assert sum(
        row["validated_claims"]
        for row in summary
    ) == 1194

    assert sum(
        row["exceptions"]
        for row in summary
    ) == 6

    # £777,600 expressed in GBP pence.

    assert sum(
        row["validated_gbp_minor"]
        for row in summary
    ) == 77760000

    actual = {

        row["region"]: row["validated_gbp_minor"]

        for row in summary

    }

    assert actual["UK"] == 28320000

    assert actual["Europe"] == 24480000

    assert actual["North America"] == 15168000

    assert actual["Asia Pacific"] == 9792000


def test_missing_exchange_rate(report_db):

    run_id = get_latest_run(report_db)

    results = validate_claims(
        report_db, run_id
    )

    rates = load_rates(
        report_db, run_id
    )

    claim = next(

        row for row in results

        if row["status"] == "PASS"

    )

    # Deliberately remove a required FX rate.

    rates.pop(
        (claim["period"], claim["currency"])
    )

    with pytest.raises(
        ValueError,
        match="Missing exchange rate"
    ):

        regional_savings(
            report_db,
            run_id,
            results,
            rates
        )


def test_benchmark_workload(report_db):

    run_id = get_latest_run(report_db)

    results = validate_claims(
        report_db, run_id
    )

    assert results is not None

    rates = load_rates(
        report_db, run_id
    )

    benchmarks = regional_benchmark(
        report_db,
        run_id,
        rates
    )

    # Four regions x five categories.

    assert len(benchmarks) == 20

    # 600 workload records x 100 units,
    # minus the seeded 20-unit reduction.

    assert sum(

        row["workload_units"]

        for row in benchmarks

    ) == 59980

    uk_maintenance = next(

        row for row in benchmarks

        if row["region"] == "UK"

        and row["category"] == "Maintenance"

    )

    assert (
        uk_maintenance["workload_units"]
        == 3580
    )

    expected_unit_cost = (

        Decimal(
            uk_maintenance["operating_gbp_minor"]
        )

        / 100

        / 3580

    ).quantize(Decimal("0.01"))

    assert (

        uk_maintenance["cost_per_unit_gbp"]

        == expected_unit_cost

    )


import sqlite3
import pandas as pd

from decimal import Decimal, ROUND_HALF_UP, InvalidOperation
from collections import defaultdict
from contextlib import closing

from src.validate import (
    DB_PATH,
    get_latest_run,
    validate_claims
)


def load_rates(connection, run_id):

    rows = connection.execute("""

        SELECT r.period, r.currency, r.gbp_rate

        FROM stg_exchange_rates r

        JOIN ingested_files f
            ON r.file_id = f.file_id

        WHERE f.run_id = ?

    """, (run_id,))

    rates = {}

    for period, currency, raw_rate in rows:

        key = (period, currency)

        if key in rates:

            raise ValueError(
                f"Duplicate exchange rate: {key}"
            )

        try:

            rate = Decimal(str(raw_rate))

        except InvalidOperation:

            raise ValueError(
                f"Invalid exchange rate: {key}"
            )

        if not rate.is_finite() or rate <= 0:

            raise ValueError(
                f"Invalid exchange rate: {key}"
            )

        if currency == "GBP" and rate != 1:

            raise ValueError(
                "GBP exchange rate must equal 1."
            )

        rates[key] = rate

    return rates


def to_gbp_minor(
    amount_minor, period, currency, rates
):

    key = (period, currency)

    if key not in rates:

        raise ValueError(
            f"Missing exchange rate: {key}"
        )

    converted = (
        Decimal(amount_minor) * rates[key]
    )

    return int(
        converted.quantize(
            Decimal("1"),
            rounding=ROUND_HALF_UP
        )
    )


def format_gbp(amount_minor):

    amount = Decimal(amount_minor) / 100

    return f"£{amount:,.2f}"

def regional_savings(
    connection, run_id, results, rates
):

    site_rows = connection.execute("""

        SELECT s.site_id, s.region

        FROM stg_sites s

        JOIN ingested_files f
            ON s.file_id = f.file_id

        WHERE f.run_id = ?

    """, (run_id,))

    sites = dict(site_rows)

    summary = defaultdict(lambda: {

        "submitted_claims": 0,
        "validated_claims": 0,
        "exceptions": 0,
        "validated_gbp_minor": 0

    })

    for claim in results:

        region = sites.get(
            claim["site_id"], "UNMAPPED"
        )

        entry = summary[region]

        entry["submitted_claims"] += 1

        if claim["status"] != "PASS":

            entry["exceptions"] += 1

            continue

        entry["validated_claims"] += 1

        entry["validated_gbp_minor"] += (
            to_gbp_minor(
                claim["net_saving_minor"],
                claim["period"],
                claim["currency"],
                rates
            )
        )

    return [

        {"region": region, **values}

        for region, values
        in sorted(summary.items())

    ]

def regional_benchmark(
    connection, run_id, rates
):

    rows = connection.execute("""

        WITH run_files AS (

            SELECT file_id
            FROM ingested_files
            WHERE run_id = :run_id

        ),

        baselines AS (

            SELECT b.*
            FROM stg_baselines b
            JOIN run_files f
                ON b.file_id = f.file_id

        ),

        metrics AS (

            SELECT m.*
            FROM stg_operational_metrics m
            JOIN run_files f
                ON m.file_id = f.file_id

        ),

        sites AS (

            SELECT s.*
            FROM stg_sites s
            JOIN run_files f
                ON s.file_id = f.file_id

        )

        SELECT

            l.site_id,
            l.period,
            b.category,
            l.currency,
            s.region,
            m.current_units,

            SUM(CASE

                WHEN l.cost_type = 'operating'

                THEN CAST(l.amount_minor AS INTEGER)

                ELSE 0

            END) AS operating_minor,

            SUM(CASE

                WHEN b.benefit_id IS NULL
                  OR m.site_id IS NULL
                  OR s.site_id IS NULL
                  OR b.site_id IS NOT l.site_id
                  OR b.period IS NOT l.period
                  OR b.currency IS NOT l.currency
                  OR s.currency IS NOT l.currency
                  OR l.cost_type IS NULL
                  OR l.cost_type NOT IN (
                      'operating', 'implementation'
                  )

                THEN 1 ELSE 0

            END) AS invalid_rows

        FROM stg_ledger l

        JOIN run_files f
            ON l.file_id = f.file_id

        LEFT JOIN baselines b
            ON l.benefit_id = b.benefit_id

        LEFT JOIN metrics m
            ON l.site_id = m.site_id
            AND l.period = m.period
            AND b.category = m.category

        LEFT JOIN sites s
            ON l.site_id = s.site_id

        GROUP BY

            l.site_id,
            l.period,
            b.category,
            l.currency,
            s.region,
            m.current_units

    """, {"run_id": run_id})

    summary = defaultdict(lambda: {

        "operating_gbp_minor": 0,
        "workload_units": 0,
        "zero_workload_groups": 0

    })

    for row in rows:

        (
            site_id,
            period,
            category,
            currency,
            region,
            current_units,
            operating_minor,
            invalid_rows
        ) = row

        if invalid_rows:

            raise ValueError(
                f"Invalid benchmarking evidence: "
                f"{site_id}, {period}, {category}"
            )

        units = int(current_units)

        gbp_minor = to_gbp_minor(
            operating_minor,
            period,
            currency,
            rates
        )

        entry = summary[(region, category)]

        entry["operating_gbp_minor"] += gbp_minor

        entry["workload_units"] += units

        if units == 0:

            entry["zero_workload_groups"] += 1

    output = []

    for (region, category), entry in sorted(
        summary.items()
    ):

        units = entry["workload_units"]

        if units > 0 and not entry["zero_workload_groups"]:

            unit_cost = (

                Decimal(entry["operating_gbp_minor"])

                / Decimal(100)

                / Decimal(units)

            ).quantize(
                Decimal("0.01"),
                rounding=ROUND_HALF_UP
            )

        else:

            unit_cost = None

        output.append({

            "region": region,
            "category": category,

            **entry,

            "cost_per_unit_gbp": unit_cost

        })

    return output

def main():

    with closing(
        sqlite3.connect(DB_PATH)
    ) as connection:

        connection.execute(
            "PRAGMA foreign_keys = ON"
        )

        with connection:

            connection.execute("BEGIN IMMEDIATE")

            run_id = get_latest_run(connection)

            results = validate_claims(
                connection, run_id
            )

            if results is None:

                print(
                    "Reporting blocked: "
                    "financial reconciliation failed."
                )

                return 1

            rates = load_rates(
                connection, run_id
            )

            savings = regional_savings(
                connection,
                run_id,
                results,
                rates
            )

            benchmarks = regional_benchmark(
                connection,
                run_id,
                rates
            )

    savings_df = pd.DataFrame(savings)

    total_minor = int(
        savings_df["validated_gbp_minor"].sum()
    )

    savings_df["validated_savings"] = (

        savings_df["validated_gbp_minor"]
        .map(format_gbp)

    )

    savings_df = savings_df.drop(
        columns=["validated_gbp_minor"]
    )

    print("\nCOSTGUARD - REGIONAL SAVINGS")
    print("=" * 90)

    print(savings_df.to_string(index=False))

    print(
        "\nGlobal validated savings:",
        format_gbp(total_minor)
    )

    benchmark_df = pd.DataFrame(benchmarks)

    benchmark_df["operating_cost_gbp"] = (

        benchmark_df["operating_gbp_minor"]
        .map(format_gbp)

    )

    benchmark_df = benchmark_df.drop(
        columns=["operating_gbp_minor"]
    )

    print("\nCOSTGUARD - COST BENCHMARKING")
    print("=" * 90)

    print(benchmark_df.to_string(index=False))

    return 0


if __name__ == "__main__":

    raise SystemExit(main())

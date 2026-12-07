
import sqlite3
import re

from pathlib import Path
from contextlib import closing

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "data" / "costguard.db"
SQL_PATH = ROOT / "sql" / "reconciliation.sql"


def get_latest_run(connection):

    result = connection.execute("""
        SELECT run_id
        FROM ingestion_runs
        WHERE status = 'COMPLETED'
        ORDER BY run_id DESC
        LIMIT 1
    """).fetchone()

    if result is None:
        raise ValueError("No completed ingestion run found.")

    return result[0]


def validate_integer(value, field):

    if not re.fullmatch(r"-?[0-9]+", value or ""):
        raise ValueError(
            f"Invalid integer in {field}: {value}"
        )

    number = int(value)

    if not -(2**63) <= number < 2**63:
        raise ValueError(
            f"Integer outside SQLite range: {field}"
        )

    return number


def validate_source_values(connection, run_id):

    ledger = connection.execute("""
        SELECT
            l.transaction_id,
            l.period,
            l.currency,
            l.amount_minor

        FROM stg_ledger l

        JOIN ingested_files f
            ON l.file_id = f.file_id

        WHERE f.run_id = ?
    """, (run_id,))

    for transaction_id, period, currency, amount in ledger:

        if not all(
            value and value.strip()
            for value in (transaction_id, period, currency)
        ):
            raise ValueError("Missing ledger identifier.")

        validate_integer(amount, "amount_minor")

    controls = connection.execute("""
        SELECT
            c.period,
            c.currency,
            c.expected_count,
            c.expected_amount_minor

        FROM stg_control_totals c

        JOIN ingested_files f
            ON c.file_id = f.file_id

        WHERE f.run_id = ?
    """, (run_id,))

    seen_keys = set()

    for period, currency, count, amount in controls:

        if not all(
            value and value.strip()
            for value in (period, currency)
        ):
            raise ValueError("Missing control identifier.")

        key = (period, currency)

        if key in seen_keys:
            raise ValueError(
                f"Duplicate control-total key: {key}"
            )

        seen_keys.add(key)

        if validate_integer(count, "expected_count") < 0:
            raise ValueError("Negative expected count.")

        validate_integer(amount, "expected_amount_minor")

    if not seen_keys:
        raise ValueError("No source control totals found.")


def reconcile(connection, run_id):

    validate_source_values(connection, run_id)

    sql = SQL_PATH.read_text(encoding="utf-8")

    results = connection.execute(
        sql,
        {"run_id": run_id}
    ).fetchall()

    # Replace previous reconciliation results for this run.
    connection.execute("""
        DELETE FROM reconciliation_results
        WHERE run_id = ?
    """, (run_id,))

    connection.executemany("""
        INSERT INTO reconciliation_results (
            run_id,
            period,
            currency,
            expected_count,
            loaded_count,
            expected_amount_minor,
            loaded_amount_minor,
            duplicate_rows,
            status
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, [
        (run_id, *row)
        for row in results
    ])

    return results


def main():

    with closing(sqlite3.connect(DB_PATH)) as connection:

        connection.execute("PRAGMA foreign_keys = ON")

        with connection:

            connection.execute("BEGIN IMMEDIATE")

            run_id = get_latest_run(connection)

            results = reconcile(connection, run_id)

    passed = sum(
        row[-1] == "PASS" for row in results
    )

    failed = len(results) - passed

    print("\nCOSTGUARD - FINANCIAL RECONCILIATION")
    print("=" * 45)

    print(f"Ingestion run: {run_id}")
    print(f"Reconciliation groups: {len(results)}")
    print(f"Passed: {passed}")
    print(f"Failed: {failed}")

    print(
        f"Ledger records reconciled: "
        f"{sum(row[3] for row in results):,}"
    )

    if failed:

        print("\nExceptions:")

        for row in results:

            if row[-1] != "PASS":
                print(row)

        print("\nGATE: FAILED")
        print("Financial validation must not proceed.")

        return 1

    print("\nGATE: PASSED")
    print("Ready for savings validation.")

    return 0


if __name__ == "__main__":

    raise SystemExit(main())


import sqlite3

from pathlib import Path
from contextlib import closing

from src.reconcile import (
    get_latest_run,
    reconcile,
    validate_integer
)

ROOT = Path(__file__).resolve().parents[1]

DB_PATH = ROOT / "data" / "costguard.db"

SQL_PATH = ROOT / "sql" / "validation_rules.sql"


def check_business_inputs(connection, run_id):

    # Check uniqueness of business keys.

    key_checks = {

        "stg_sites": ["site_id"],

        "stg_baselines": ["benefit_id"],

        "stg_claims": ["claim_id"],

        "stg_operational_metrics": [
            "site_id",
            "period",
            "category"
        ]
    }

    for table, keys in key_checks.items():

        columns = ", ".join(
            f"t.{key}" for key in keys
        )

        duplicate = connection.execute(f"""

            SELECT {columns}, COUNT(*)

            FROM {table} t

            JOIN ingested_files f
                ON t.file_id = f.file_id

            WHERE f.run_id = ?

            GROUP BY {columns}

            HAVING COUNT(*) > 1

            LIMIT 1

        """, (run_id,)).fetchone()

        if duplicate:

            raise ValueError(
                f"Duplicate business key in "
                f"{table}: {duplicate}"
            )

        missing_condition = " OR ".join(

            f"t.{key} IS NULL OR TRIM(t.{key}) = ''"

            for key in keys

        )

        missing = connection.execute(f"""

            SELECT 1

            FROM {table} t

            JOIN ingested_files f
                ON t.file_id = f.file_id

            WHERE f.run_id = ?
              AND ({missing_condition})

            LIMIT 1

        """, (run_id,)).fetchone()

        if missing:

            raise ValueError(
                f"Missing business key in {table}"
            )

    # Check numeric values before SQL conversion.

    numeric_checks = {

        "stg_baselines": [
            ("baseline_minor", 0, 10**12)
        ],

        "stg_claims": [
            ("claimed_minor", 0, 10**12),
            ("hours_saved", 0, 10**6)
        ],

        "stg_operational_metrics": [
            ("baseline_units", 1, 10**6),
            ("current_units", 0, 10**6)
        ]
    }

    for table, fields in numeric_checks.items():

        for field, minimum, maximum in fields:

            rows = connection.execute(f"""

                SELECT t.{field}

                FROM {table} t

                JOIN ingested_files f
                    ON t.file_id = f.file_id

                WHERE f.run_id = ?

            """, (run_id,))

            for (value,) in rows:

                number = validate_integer(
                    value, field
                )

                if not minimum <= number <= maximum:

                    raise ValueError(
                        f"Invalid range for {field}: "
                        f"{number}"
                    )


def validate_claims(connection, run_id):

    # Reconcile source financial data first.

    reconciliation = reconcile(
        connection, run_id
    )

    # Replace results for this run only.

    connection.execute("""

        DELETE FROM claim_validation
        WHERE run_id = ?

    """, (run_id,))

    # Enforce financial reconciliation gate.

    if not reconciliation or any(

        row[-1] != "PASS"
        for row in reconciliation

    ):

        return None

    # Validate business keys and data types.

    check_business_inputs(connection, run_id)

    # Execute SQL financial calculations.

    sql = SQL_PATH.read_text(encoding="utf-8")

    cursor = connection.execute(
        sql,
        {"run_id": run_id}
    )

    columns = [
        column[0]
        for column in cursor.description
    ]

    rows = cursor.fetchall()

    if not rows:

        raise ValueError(
            "No savings claims found."
        )

    placeholders = ", ".join(
        ["?"] * len(columns)
    )

    # Persist the financial results.

    connection.executemany(f"""

        INSERT INTO claim_validation (
            {", ".join(columns)}
        )

        VALUES ({placeholders})

    """, rows)

    return [

        dict(zip(columns, row))

        for row in rows
    ]


def main():

    with closing(
        sqlite3.connect(DB_PATH)
    ) as connection:

        connection.execute(
            "PRAGMA foreign_keys = ON"
        )

        with connection:

            connection.execute(
                "BEGIN IMMEDIATE"
            )

            run_id = get_latest_run(connection)

            results = validate_claims(
                connection, run_id
            )

    if results is None:

        print("\nRECONCILIATION GATE FAILED")
        print("Savings validation blocked.")

        return 1

    passed = [

        row for row in results

        if row["status"] == "PASS"

    ]

    exceptions = [

        row for row in results

        if row["status"] != "PASS"

    ]

    print("\nCOSTGUARD - SAVINGS VALIDATION")
    print("=" * 70)

    print(f"Ingestion run: {run_id}")
    print(f"Claims processed: {len(results):,}")
    print(f"Validated claims: {len(passed):,}")
    print(f"Exceptions: {len(exceptions):,}")

    print("\nFINANCIAL EXCEPTIONS")
    print("=" * 70)

    for row in exceptions:

        print(

            f"{row['claim_id']} | "

            f"{row['currency']} | "

            f"{row['status']}"

        )

    return 0


if __name__ == "__main__":

    raise SystemExit(main())

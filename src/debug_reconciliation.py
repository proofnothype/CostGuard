
import sqlite3
import pandas as pd

from contextlib import closing

from src.reconcile import (
    DB_PATH,
    get_latest_run,
    reconcile
)


with closing(sqlite3.connect(DB_PATH)) as source:

    with closing(sqlite3.connect(":memory:")) as test_db:

        # Copy original database into temporary memory.
        source.backup(test_db)

        run_id = get_latest_run(test_db)

        print("\n1. RECORD SELECTED FOR DELETION")
        print("=" * 70)

        record = pd.read_sql_query("""
            SELECT
                l.rowid AS internal_rowid,
                l.*
            FROM stg_ledger l
            JOIN ingested_files f
                ON l.file_id = f.file_id
            WHERE f.run_id = ?
            ORDER BY l.transaction_id
            LIMIT 1
        """, test_db, params=(run_id,))

        print(record.to_string(index=False))

        row_id = int(record.iloc[0]["internal_rowid"])
        transaction_id = record.iloc[0]["transaction_id"]

        print("\n2. RECONCILIATION BEFORE DELETION")
        print("=" * 70)

        before = reconcile(test_db, run_id)

        print(f"Total records: {sum(r[3] for r in before)}")
        print(f"Passed groups: {sum(r[-1] == 'PASS' for r in before)}")

        # Delete the selected record from temporary DB.
        test_db.execute("""
            DELETE FROM stg_ledger
            WHERE rowid = ?
        """, (row_id,))

        print(f"\nDeleted transaction: {transaction_id}")

        print("\n3. RECONCILIATION AFTER DELETION")
        print("=" * 70)

        after = reconcile(test_db, run_id)

        print(f"Total records: {sum(r[3] for r in after)}")
        print(f"Passed groups: {sum(r[-1] == 'PASS' for r in after)}")
        print(f"Failed groups: {sum(r[-1] != 'PASS' for r in after)}")

        print("\n4. FAILED RECONCILIATION DETAILS")
        print("=" * 70)

        failures = pd.read_sql_query("""
            SELECT
                period,
                currency,
                expected_count,
                loaded_count,
                expected_amount_minor,
                loaded_amount_minor,
                expected_amount_minor -
                    loaded_amount_minor AS difference_minor,
                status
            FROM reconciliation_results
            WHERE run_id = ?
              AND status <> 'PASS'
        """, test_db, params=(run_id,))

        print(failures.to_string(index=False))

    print("\n5. VERIFY ORIGINAL DATABASE")
    print("=" * 70)

    count = source.execute("""
        SELECT COUNT(*)
        FROM stg_ledger l
        JOIN ingested_files f
            ON l.file_id = f.file_id
        WHERE f.run_id = ?
    """, (run_id,)).fetchone()[0]

    print(f"Original database records: {count}")

    original_record = source.execute("""
        SELECT l.transaction_id
        FROM stg_ledger l
        JOIN ingested_files f
            ON l.file_id = f.file_id
        WHERE f.run_id = ?
          AND l.transaction_id = ?
    """, (run_id, transaction_id)).fetchone()

    print(f"Original transaction still exists: {original_record is not None}")

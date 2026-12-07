
import sqlite3

from contextlib import closing

from src.reconcile import (
    DB_PATH,
    get_latest_run,
    reconcile
)


def test_original_ledger_reconciliation():

    with closing(sqlite3.connect(DB_PATH)) as source:

        with closing(sqlite3.connect(":memory:")) as test_db:

            source.backup(test_db)

            run_id = get_latest_run(test_db)

            results = reconcile(test_db, run_id)

            assert len(results) == 48

            assert all(
                row[-1] == "PASS"
                for row in results
            )

            assert sum(
                row[3] for row in results
            ) == 12000


def test_missing_ledger_transaction():

    with closing(sqlite3.connect(DB_PATH)) as source:

        with closing(sqlite3.connect(":memory:")) as test_db:

            source.backup(test_db)

            run_id = get_latest_run(test_db)

            # Deliberately remove one financial record.
            test_db.execute("""
                DELETE FROM stg_ledger

                WHERE rowid = (

                    SELECT l.rowid

                    FROM stg_ledger l

                    JOIN ingested_files f
                        ON l.file_id = f.file_id

                    WHERE f.run_id = ?

                    ORDER BY l.transaction_id

                    LIMIT 1
                )
            """, (run_id,))

            results = reconcile(test_db, run_id)

            failures = [
                row for row in results
                if row[-1] != "PASS"
            ]

            assert len(failures) == 1

            assert failures[0][-1] == "COUNT_MISMATCH"

            assert sum(
                row[3] for row in results
            ) == 11999

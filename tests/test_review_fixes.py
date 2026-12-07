import sqlite3
from contextlib import closing

import pytest

from src.validate import DB_PATH, get_latest_run, validate_claims


@pytest.fixture
def review_db():
    with closing(sqlite3.connect(DB_PATH)) as source:
        with closing(sqlite3.connect(":memory:")) as connection:
            source.backup(connection)
            connection.execute("PRAGMA foreign_keys = ON")
            yield connection


def test_no_implementation_cost_line(review_db):
    # Simulate a complete alternative source snapshot, not a lost row.
    run_id = get_latest_run(review_db)
    run_files = "SELECT file_id FROM ingested_files WHERE run_id = ?"
    rows = review_db.execute(f"""
        SELECT period, currency, CAST(amount_minor AS INTEGER)
        FROM stg_ledger
        WHERE benefit_id = 'B0001' AND cost_type = 'implementation'
          AND file_id IN ({run_files})
    """, (run_id,)).fetchall()
    assert rows == [("2025-01", "GBP", 20000)]
    period, currency, amount = rows[0]

    # The alternative source audit totals reflect the legitimate absence.
    review_db.execute(f"""
        UPDATE stg_control_totals
        SET expected_count = CAST(expected_count AS INTEGER) - 1,
            expected_amount_minor = CAST(expected_amount_minor AS INTEGER) - ?
        WHERE period = ? AND currency = ?
          AND file_id IN ({run_files})
    """, (amount, period, currency, run_id))
    review_db.execute(f"""
        DELETE FROM stg_ledger
        WHERE benefit_id = 'B0001' AND cost_type = 'implementation'
          AND file_id IN ({run_files})
    """, (run_id,))
    review_db.execute(f"""
        UPDATE stg_claims SET claimed_minor = '100000'
        WHERE claim_id = 'C0001' AND file_id IN ({run_files})
    """, (run_id,))

    results = validate_claims(review_db, run_id)
    assert results is not None
    claim = next(row for row in results if row['claim_id'] == 'C0001')
    assert claim['implementation_minor'] == 0
    assert claim['net_saving_minor'] == 100000
    assert claim['variance_minor'] == 0
    assert claim['status'] == 'PASS'


def test_overclaim_after_workload_adjustment(review_db):
    run_id = get_latest_run(review_db)
    review_db.execute("""
        UPDATE stg_claims SET claimed_minor = '90000'
        WHERE claim_id = 'C0008' AND file_id IN (
            SELECT file_id FROM ingested_files WHERE run_id = ?
        )
    """, (run_id,))
    results = validate_claims(review_db, run_id)
    assert results is not None
    claim = next(row for row in results if row['claim_id'] == 'C0008')
    assert claim['current_units'] == 80
    assert claim['net_saving_minor'] == 80000
    assert claim['variance_minor'] == 10000
    assert claim['status'] == 'INFLATED_CLAIM'


def test_underclaim_requires_review(review_db):
    run_id = get_latest_run(review_db)
    review_db.execute("""
        UPDATE stg_claims SET claimed_minor = '79999'
        WHERE claim_id = 'C0001' AND file_id IN (
            SELECT file_id FROM ingested_files WHERE run_id = ?
        )
    """, (run_id,))
    results = validate_claims(review_db, run_id)
    assert results is not None
    claim = next(row for row in results if row['claim_id'] == 'C0001')
    assert claim['net_saving_minor'] == 80000
    assert claim['variance_minor'] == -1
    assert claim['status'] == 'AMOUNT_MISMATCH'

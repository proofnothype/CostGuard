
import csv
import sqlite3
import pytest

from contextlib import closing

from src.validate import (
    DB_PATH,
    ROOT,
    get_latest_run,
    validate_claims
)


@pytest.fixture
def test_db():

    # Create an isolated copy for each test.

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


def test_seeded_claims(test_db):

    run_id = get_latest_run(test_db)

    results = validate_claims(
        test_db, run_id
    )

    actual = {

        row["claim_id"]: row["status"]

        for row in results

    }

    expected_path = (

        ROOT / "data" / "expected"
        / "expected_results.csv"

    )

    with expected_path.open(
        encoding="utf-8"
    ) as file:

        expected = {

            row["claim_id"]: row["expected"]

            for row in csv.DictReader(file)

        }

    for claim_id, expected_status in expected.items():

        assert actual[claim_id] == expected_status, (

            f"{claim_id}: "

            f"Expected {expected_status}, "

            f"got {actual[claim_id]}"

        )

    assert len(actual) == 1200

    assert sum(

        status == "PASS"

        for status in actual.values()

    ) == 1194

    assert all(

        status == "PASS"

        for claim_id, status in actual.items()

        if claim_id not in expected

    )


def test_financial_arithmetic(test_db):

    run_id = get_latest_run(test_db)

    results = validate_claims(
        test_db, run_id
    )

    claims = {

        row["claim_id"]: row

        for row in results

    }

    # C0001 - Genuine saving.

    assert claims["C0001"]["baseline_minor"] == 1002000

    assert claims["C0001"]["operating_minor"] == 902000

    assert claims["C0001"]["implementation_minor"] == 20000

    assert claims["C0001"]["gross_saving_minor"] == 100000

    assert claims["C0001"]["net_saving_minor"] == 80000

    assert claims["C0001"]["variance_minor"] == 0

    # C0002 - Inflated saving.

    assert claims["C0002"]["net_saving_minor"] == 80000

    assert claims["C0002"]["claimed_minor"] == 150000

    assert claims["C0002"]["variance_minor"] == 70000

    # C0007 - Workload adjustment.

    assert claims["C0007"]["baseline_minor"] == 1032000

    assert claims["C0007"]["adjusted_baseline_minor"] == 825600

    assert claims["C0007"]["net_saving_minor"] == 0

    assert claims["C0007"]["variance_minor"] == 206400


def test_repeated_validation(test_db):

    run_id = get_latest_run(test_db)

    first = validate_claims(test_db, run_id)

    second = validate_claims(test_db, run_id)

    assert first == second

    count = test_db.execute("""

        SELECT COUNT(*)

        FROM claim_validation

        WHERE run_id = ?

    """, (run_id,)).fetchone()[0]

    assert count == 1200


def test_reconciliation_failure_blocks_validation(test_db):

    run_id = get_latest_run(test_db)

    # Deliberately remove a source transaction.

    test_db.execute("""

        DELETE FROM stg_ledger

        WHERE transaction_id = 'T000001'

          AND file_id IN (

              SELECT file_id

              FROM ingested_files

              WHERE run_id = ?

          )

    """, (run_id,))

    results = validate_claims(
        test_db, run_id
    )

    assert results is None

    count = test_db.execute("""

        SELECT COUNT(*)

        FROM claim_validation

        WHERE run_id = ?

    """, (run_id,)).fetchone()[0]

    assert count == 0


def test_missing_baseline(test_db):

    run_id = get_latest_run(test_db)

    # Deliberately remove supporting evidence.

    test_db.execute("""

        DELETE FROM stg_baselines

        WHERE benefit_id = 'B0001'

          AND file_id IN (

              SELECT file_id

              FROM ingested_files

              WHERE run_id = ?

          )

    """, (run_id,))

    results = validate_claims(
        test_db, run_id
    )

    claims = {

        row["claim_id"]: row

        for row in results

    }

    assert claims["C0001"]["status"] == "MISSING_EVIDENCE"


def test_invalid_numeric_value(test_db):

    run_id = get_latest_run(test_db)

    # Introduce a malformed financial value.

    test_db.execute("""

        UPDATE stg_claims

        SET claimed_minor = 'ABC'

        WHERE claim_id = 'C0001'

          AND file_id IN (

              SELECT file_id

              FROM ingested_files

              WHERE run_id = ?

          )

    """, (run_id,))

    with pytest.raises(

        ValueError,

        match="Invalid integer"

    ):

        validate_claims(test_db, run_id)

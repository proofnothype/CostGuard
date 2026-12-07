
import sqlite3
import pandas as pd

from pathlib import Path
from contextlib import closing

ROOT = Path(__file__).resolve().parents[1]

DB_PATH = ROOT / "data" / "costguard.db"

with closing(
    sqlite3.connect(DB_PATH)
) as connection:

    results = pd.read_sql_query("""

        SELECT

            claim_id,
            benefit_id,
            currency,

            baseline_minor / 100.0
                AS baseline,

            adjusted_baseline_minor / 100.0
                AS adjusted_baseline,

            operating_minor / 100.0
                AS operating_cost,

            implementation_minor / 100.0
                AS implementation_cost,

            gross_saving_minor / 100.0
                AS gross_saving,

            net_saving_minor / 100.0
                AS net_saving,

            claimed_minor / 100.0
                AS claimed,

            variance_minor / 100.0
                AS variance,

            status

        FROM claim_validation

        WHERE run_id = (

            SELECT MAX(run_id)
            FROM ingestion_runs
            WHERE status = 'COMPLETED'

        )

        ORDER BY claim_id

        LIMIT 8

    """, connection)

    print("\nCOSTGUARD - VALIDATION DETAILS")
    print("=" * 100)

    print(results.to_string(index=False))

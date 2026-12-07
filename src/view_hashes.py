import sqlite3
import pandas as pd
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "data" / "costguard.db"

connection = sqlite3.connect(DB_PATH)

try:
    pd.set_option("display.max_colwidth", None)
    pd.set_option("display.width", 200)

    print("\nINGESTION RUNS - SNAPSHOT HASH")
    print("=" * 100)

    runs = pd.read_sql_query("""
        SELECT
            run_id,
            snapshot_hash,
            started_at,
            completed_at,
            status
        FROM ingestion_runs
        ORDER BY run_id
    """, connection)

    print(runs.to_string(index=False))

    print("\nSOURCE FILES - INDIVIDUAL HASHES")
    print("=" * 100)

    files = pd.read_sql_query("""
        SELECT
            file_id,
            run_id,
            file_name,
            file_hash,
            row_count
        FROM ingested_files
        ORDER BY run_id, file_id
    """, connection)

    print(files.to_string(index=False))

finally:
    connection.close()
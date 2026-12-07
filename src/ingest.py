
import sqlite3
import hashlib
import pandas as pd
import csv
import io
import json

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
DB_PATH = ROOT / "data" / "costguard.db"


# Map source files to staging tables and expected columns.

FILE_MAPPING = {
    "sites.csv": (
        "stg_sites",
        ["site_id", "region", "currency"]
    ),

    "operational_metrics.csv": (
        "stg_operational_metrics",
        ["site_id", "period", "category",
         "baseline_units", "current_units"]
    ),

    "baselines.csv": (
        "stg_baselines",
        ["benefit_id", "site_id", "period",
         "category", "currency", "baseline_minor",
         "baseline_type"]
    ),

    "claims.csv": (
        "stg_claims",
        ["claim_id", "benefit_id", "site_id",
         "period", "category", "currency",
         "benefit_type", "claimed_minor",
         "hours_saved"]
    ),

    "ledger.csv": (
        "stg_ledger",
        ["transaction_id", "benefit_id", "site_id",
         "period", "currency", "cost_type",
         "amount_minor"]
    ),

    "exchange_rates.csv": (
        "stg_exchange_rates",
        ["period", "currency", "gbp_rate"]
    ),

    "control_totals.csv": (
        "stg_control_totals",
        ["period", "currency", "expected_count",
         "expected_amount_minor"]
    )
}


def generate_hash(content):

    return hashlib.sha256(content).hexdigest()


def read_source_files():

    files = {}

    for filename in FILE_MAPPING:

        path = RAW / filename

        if not path.exists():
            raise FileNotFoundError(
                f"Missing source file: {filename}"
            )

        content = path.read_bytes()

        files[filename] = {
            "content": content,
            "hash": generate_hash(content)
        }

    return files


def generate_snapshot_hash(files):

    manifest = {
        name: details["hash"]
        for name, details in files.items()
    }

    manifest_bytes = json.dumps(
        manifest,
        sort_keys=True
    ).encode("utf-8")

    return generate_hash(manifest_bytes)


def read_dataframe(content, expected_columns):

    # Check CSV structure before Pandas ingestion.
    text = content.decode("utf-8-sig")

    reader = csv.reader(
        io.StringIO(text, newline=""),
        strict=True
    )

    header = next(reader, [])

    if header != expected_columns:
        raise ValueError(
            f"Unexpected columns: {header}"
        )

    for row_number, row in enumerate(reader, start=2):

        if len(row) != len(expected_columns):
            raise ValueError(
                f"Invalid structure at record {row_number}"
            )

    # Preserve source values as text.
    df = pd.read_csv(
        io.BytesIO(content),
        dtype=str,
        keep_default_na=False,
        na_filter=False,
        skip_blank_lines=False,
        encoding="utf-8-sig"
    )

    return df


def ingest_data():

    files = read_source_files()
    snapshot_hash = generate_snapshot_hash(files)

    connection = sqlite3.connect(DB_PATH)

    total_records = 0

    try:

        connection.execute("PRAGMA foreign_keys = ON")

        # Acquire write access before checking and loading.
        connection.execute("BEGIN IMMEDIATE")

        existing_run = connection.execute("""
            SELECT run_id
            FROM ingestion_runs
            WHERE snapshot_hash = ?
              AND status = 'COMPLETED'
        """, (snapshot_hash,)).fetchone()

        if existing_run:

            print(
                f"Snapshot already processed "
                f"in run {existing_run[0]}."
            )

            print("No duplicate data loaded.")

            connection.rollback()
            return

        cursor = connection.execute("""
            INSERT INTO ingestion_runs (
                snapshot_hash, status
            )
            VALUES (?, 'STARTED')
        """, (snapshot_hash,))

        run_id = cursor.lastrowid

        print(f"Starting ingestion run: {run_id}\n")

        for filename, mapping in FILE_MAPPING.items():

            table_name, columns = mapping
            file_details = files[filename]

            df = read_dataframe(
                file_details["content"],
                columns
            )

            row_count = len(df)

            cursor = connection.execute("""
                INSERT INTO ingested_files (
                    run_id,
                    file_name,
                    file_hash,
                    row_count
                )
                VALUES (?, ?, ?, ?)
            """, (
                run_id,
                filename,
                file_details["hash"],
                row_count
            ))

            file_id = cursor.lastrowid

            insert_columns = [
                "file_id",
                "source_row"
            ] + columns

            placeholders = ", ".join(
                ["?"] * len(insert_columns)
            )

            sql = f"""
                INSERT INTO {table_name}
                ({", ".join(insert_columns)})
                VALUES ({placeholders})
            """

            records = (
                (file_id, row_number, *row)
                for row_number, row in enumerate(
                    df.itertuples(index=False, name=None),
                    start=2
                )
            )

            connection.executemany(sql, records)

            total_records += row_count

            print(
                f"{filename:28} "
                f"-> {table_name:28} "
                f"{row_count:>7,} rows"
            )

        connection.execute("""
            UPDATE ingestion_runs
            SET status = 'COMPLETED',
                completed_at = CURRENT_TIMESTAMP
            WHERE run_id = ?
        """, (run_id,))

        connection.commit()

        print("\nIngestion completed successfully.")
        print(f"Run ID: {run_id}")
        print(f"Total records loaded: {total_records:,}")

    except Exception as error:

        # Undo partial ingestion.
        connection.rollback()

        # Record failed execution separately.
        connection.execute("""
            INSERT INTO ingestion_runs (
                snapshot_hash,
                status,
                completed_at
            )
            VALUES (?, 'FAILED', CURRENT_TIMESTAMP)
        """, (snapshot_hash,))

        connection.commit()

        print(f"\nIngestion failed: {error}")
        raise

    finally:

        connection.close()


if __name__ == "__main__":

    ingest_data()

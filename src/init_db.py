
import sqlite3
from pathlib import Path

# Project root directory.
ROOT = Path(__file__).resolve().parents[1]

# Database and schema locations.
DB_PATH = ROOT / "data" / "costguard.db"
SCHEMA_PATH = ROOT / "sql" / "schema.sql"


def initialise_database():

    # Ensure the database directory exists.
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)

    # Open a connection to SQLite.
    # The database file is created if it does not exist.
    connection = sqlite3.connect(DB_PATH)

    try:

        # Enable foreign-key enforcement.
        connection.execute("PRAGMA foreign_keys = ON")

        # Read the SQL schema file.
        schema = SCHEMA_PATH.read_text(encoding="utf-8")

        # Execute all CREATE TABLE statements.
        connection.executescript(schema)

        connection.commit()

        # Retrieve the database table names.
        tables = connection.execute("""
            SELECT name
            FROM sqlite_master
            WHERE type = 'table'
            ORDER BY name
        """).fetchall()

        print("CostGuard database initialised successfully.")
        print(f"\nDatabase location: {DB_PATH}")
        print(f"\nTotal tables: {len(tables)}")

        for table in tables:
            print(f"  - {table[0]}")

    finally:

        # Always close the database connection.
        connection.close()


if __name__ == "__main__":
    initialise_database()

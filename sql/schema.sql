
PRAGMA foreign_keys = ON;

-- ==========================================
-- 1. INGESTION RUN HISTORY
-- ==========================================

CREATE TABLE IF NOT EXISTS ingestion_runs (
    run_id INTEGER PRIMARY KEY,
    snapshot_hash TEXT NOT NULL,
    started_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    completed_at TEXT,
    status TEXT NOT NULL DEFAULT 'STARTED'
        CHECK (status IN ('STARTED', 'COMPLETED', 'FAILED'))
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_completed_snapshot
ON ingestion_runs(snapshot_hash)
WHERE status = 'COMPLETED';


-- ==========================================
-- 2. SOURCE FILE REGISTRY
-- ==========================================

CREATE TABLE IF NOT EXISTS ingested_files (
    file_id INTEGER PRIMARY KEY,
    run_id INTEGER NOT NULL
        REFERENCES ingestion_runs(run_id),
    file_name TEXT NOT NULL,
    file_hash TEXT NOT NULL,
    row_count INTEGER NOT NULL CHECK (row_count >= 0),
    UNIQUE (run_id, file_name)
);


-- ==========================================
-- 3. SITE MASTER
-- ==========================================

CREATE TABLE IF NOT EXISTS stg_sites (
    file_id INTEGER NOT NULL
        REFERENCES ingested_files(file_id),
    source_row INTEGER NOT NULL CHECK (source_row >= 2),
    site_id TEXT,
    region TEXT,
    currency TEXT,
    PRIMARY KEY (file_id, source_row)
);


-- ==========================================
-- 4. OPERATIONAL METRICS
-- ==========================================

CREATE TABLE IF NOT EXISTS stg_operational_metrics (
    file_id INTEGER NOT NULL
        REFERENCES ingested_files(file_id),
    source_row INTEGER NOT NULL CHECK (source_row >= 2),
    site_id TEXT,
    period TEXT,
    category TEXT,
    baseline_units TEXT,
    current_units TEXT,
    PRIMARY KEY (file_id, source_row)
);


-- ==========================================
-- 5. FINANCIAL BASELINES
-- ==========================================

CREATE TABLE IF NOT EXISTS stg_baselines (
    file_id INTEGER NOT NULL
        REFERENCES ingested_files(file_id),
    source_row INTEGER NOT NULL CHECK (source_row >= 2),
    benefit_id TEXT,
    site_id TEXT,
    period TEXT,
    category TEXT,
    currency TEXT,
    baseline_minor TEXT,
    baseline_type TEXT,
    PRIMARY KEY (file_id, source_row)
);


-- ==========================================
-- 6. SUBMITTED SAVINGS CLAIMS
-- ==========================================

CREATE TABLE IF NOT EXISTS stg_claims (
    file_id INTEGER NOT NULL
        REFERENCES ingested_files(file_id),
    source_row INTEGER NOT NULL CHECK (source_row >= 2),
    claim_id TEXT,
    benefit_id TEXT,
    site_id TEXT,
    period TEXT,
    category TEXT,
    currency TEXT,
    benefit_type TEXT,
    claimed_minor TEXT,
    hours_saved TEXT,
    PRIMARY KEY (file_id, source_row)
);


-- ==========================================
-- 7. FINANCIAL LEDGER
-- ==========================================

CREATE TABLE IF NOT EXISTS stg_ledger (
    file_id INTEGER NOT NULL
        REFERENCES ingested_files(file_id),
    source_row INTEGER NOT NULL CHECK (source_row >= 2),
    transaction_id TEXT,
    benefit_id TEXT,
    site_id TEXT,
    period TEXT,
    currency TEXT,
    cost_type TEXT,
    amount_minor TEXT,
    PRIMARY KEY (file_id, source_row)
);


-- ==========================================
-- 8. EXCHANGE RATES
-- ==========================================

CREATE TABLE IF NOT EXISTS stg_exchange_rates (
    file_id INTEGER NOT NULL
        REFERENCES ingested_files(file_id),
    source_row INTEGER NOT NULL CHECK (source_row >= 2),
    period TEXT,
    currency TEXT,
    gbp_rate TEXT,
    PRIMARY KEY (file_id, source_row)
);


-- ==========================================
-- 9. SOURCE CONTROL TOTALS
-- ==========================================

CREATE TABLE IF NOT EXISTS stg_control_totals (
    file_id INTEGER NOT NULL
        REFERENCES ingested_files(file_id),
    source_row INTEGER NOT NULL CHECK (source_row >= 2),
    period TEXT,
    currency TEXT,
    expected_count TEXT,
    expected_amount_minor TEXT,
    PRIMARY KEY (file_id, source_row)
);
-- ==========================================
-- 10. FINANCIAL RECONCILIATION RESULTS
-- ==========================================

CREATE TABLE IF NOT EXISTS reconciliation_results (
    run_id INTEGER NOT NULL
        REFERENCES ingestion_runs(run_id),
    period TEXT NOT NULL,
    currency TEXT NOT NULL,
    expected_count INTEGER,
    loaded_count INTEGER NOT NULL,
    expected_amount_minor INTEGER,
    loaded_amount_minor INTEGER NOT NULL,
    duplicate_rows INTEGER NOT NULL,
    status TEXT NOT NULL,
    PRIMARY KEY (run_id, period, currency)
);


-- ==========================================
-- 11. FINANCIAL CLAIM VALIDATION
-- ==========================================

CREATE TABLE IF NOT EXISTS claim_validation (

    run_id INTEGER NOT NULL
        REFERENCES ingestion_runs(run_id),

    claim_id TEXT NOT NULL,
    benefit_id TEXT NOT NULL,
    site_id TEXT,
    period TEXT,
    category TEXT,
    currency TEXT,
    benefit_type TEXT,

    claim_file_id INTEGER NOT NULL,
    claim_source_row INTEGER NOT NULL,

    baseline_file_id INTEGER,
    baseline_source_row INTEGER,

    baseline_minor INTEGER,
    baseline_units INTEGER,
    current_units INTEGER,
    adjusted_baseline_minor INTEGER,

    operating_minor INTEGER,
    implementation_minor INTEGER,

    gross_saving_minor INTEGER,
    net_saving_minor INTEGER,

    claimed_minor INTEGER,
    variance_minor INTEGER,

    hours_saved INTEGER,
    ledger_count INTEGER,
    claim_frequency INTEGER,

    status TEXT NOT NULL,

    PRIMARY KEY (run_id, claim_id)
);

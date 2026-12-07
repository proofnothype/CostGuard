
-- ==========================================
-- COSTGUARD FINANCIAL VALIDATION ENGINE
-- ==========================================

WITH run_files AS (

    SELECT file_id
    FROM ingested_files
    WHERE run_id = :run_id

),

claims AS (

    SELECT c.*,

        COUNT(*) OVER (
            PARTITION BY benefit_id
        ) AS claim_frequency

    FROM stg_claims c
    JOIN run_files f
        ON c.file_id = f.file_id

),

baselines AS (

    SELECT b.*
    FROM stg_baselines b
    JOIN run_files f
        ON b.file_id = f.file_id

),

metrics AS (

    SELECT m.*
    FROM stg_operational_metrics m
    JOIN run_files f
        ON m.file_id = f.file_id

),

sites AS (

    SELECT s.*
    FROM stg_sites s
    JOIN run_files f
        ON s.file_id = f.file_id

),

-- Aggregate financial transactions by benefit.

ledger_summary AS (

    SELECT

        l.benefit_id,

        SUM(CASE
            WHEN l.cost_type = 'operating'
            THEN CAST(l.amount_minor AS INTEGER)
            ELSE 0
        END) AS operating_minor,

        SUM(CASE
            WHEN l.cost_type = 'implementation'
            THEN CAST(l.amount_minor AS INTEGER)
            ELSE 0
        END) AS implementation_minor,

        COUNT(*) AS ledger_count,

        SUM(CASE
            WHEN l.cost_type = 'operating'
            THEN 1 ELSE 0
        END) AS operating_count,

        SUM(CASE
            WHEN l.cost_type = 'implementation'
            THEN 1 ELSE 0
        END) AS implementation_count,

        SUM(CASE

            WHEN l.site_id IS NOT b.site_id
              OR l.period IS NOT b.period
              OR l.currency IS NOT b.currency
              OR l.cost_type IS NULL
              OR l.cost_type NOT IN (
                  'operating', 'implementation'
              )

            THEN 1 ELSE 0

        END) AS bad_rows

    FROM stg_ledger l

    JOIN run_files f
        ON l.file_id = f.file_id

    LEFT JOIN baselines b
        ON l.benefit_id = b.benefit_id

    GROUP BY l.benefit_id

),

-- Combine claims and their supporting evidence.

inputs AS (

    SELECT

        c.claim_id,
        c.benefit_id,
        c.site_id,
        c.period,
        c.category,
        c.currency,
        c.benefit_type,

        c.file_id AS claim_file_id,
        c.source_row AS claim_source_row,

        b.file_id AS baseline_file_id,
        b.source_row AS baseline_source_row,

        b.baseline_type,

        CAST(b.baseline_minor AS INTEGER)
            AS baseline_minor,

        CAST(m.baseline_units AS INTEGER)
            AS baseline_units,

        CAST(m.current_units AS INTEGER)
            AS current_units,

        l.operating_minor,
        l.implementation_minor,

        CAST(c.claimed_minor AS INTEGER)
            AS claimed_minor,

        CAST(c.hours_saved AS INTEGER)
            AS hours_saved,

        l.ledger_count,
        c.claim_frequency,

        CASE

            WHEN b.benefit_id IS NULL
              OR s.site_id IS NULL
              OR m.site_id IS NULL
              OR l.benefit_id IS NULL
              OR l.operating_count = 0
              

            THEN 1 ELSE 0

        END AS missing_evidence,

        CASE

            WHEN c.site_id IS NOT b.site_id
              OR c.period IS NOT b.period
              OR c.category IS NOT b.category
              OR c.currency IS NOT b.currency
              OR b.currency IS NOT s.currency
              OR l.bad_rows > 0

            THEN 1 ELSE 0

        END AS source_mismatch

    FROM claims c

    LEFT JOIN baselines b
        ON c.benefit_id = b.benefit_id

    LEFT JOIN metrics m
        ON b.site_id = m.site_id
        AND b.period = m.period
        AND b.category = m.category

    LEFT JOIN sites s
        ON b.site_id = s.site_id

    LEFT JOIN ledger_summary l
        ON c.benefit_id = l.benefit_id

),

-- Adjust baseline for operational workload.

normalised AS (

    SELECT *,

        baseline_minor * current_units
            / NULLIF(baseline_units, 0)
            AS adjusted_baseline_minor

    FROM inputs

),

-- Calculate gross savings.

gross AS (

    SELECT *,

        adjusted_baseline_minor
            - operating_minor
            AS gross_saving_minor

    FROM normalised

),

-- Calculate net savings.

net AS (

    SELECT *,

        gross_saving_minor
        - COALESCE(implementation_minor, 0)
        AS net_saving_minor

    FROM gross

),

-- Compare calculated saving with submitted claim.

variance AS (

    SELECT *,

        claimed_minor
            - net_saving_minor
            AS variance_minor

    FROM net

)

-- Apply business validation rules.

SELECT

    :run_id AS run_id,

    claim_id,
    benefit_id,
    site_id,
    period,
    category,
    currency,
    benefit_type,

    claim_file_id,
    claim_source_row,
    baseline_file_id,
    baseline_source_row,

    baseline_minor,
    baseline_units,
    current_units,
    adjusted_baseline_minor,

    operating_minor,
    implementation_minor,

    gross_saving_minor,
    net_saving_minor,

    claimed_minor,
    variance_minor,

    hours_saved,
    ledger_count,
    claim_frequency,

    CASE

        WHEN missing_evidence = 1
            THEN 'MISSING_EVIDENCE'

        WHEN source_mismatch = 1
            THEN 'SOURCE_MISMATCH'

        WHEN claim_frequency > 1
            THEN 'OVERLAPPING_BENEFIT'

        WHEN benefit_type IS NOT 'realised_saving'
          OR baseline_type IS NOT 'historical'
            THEN 'CLASSIFICATION_REVIEW'

        WHEN hours_saved > 0
         AND net_saving_minor <= 0
            THEN 'PRODUCTIVITY_NOT_SAVING'

        WHEN current_units < baseline_units
         AND variance_minor > 0
         AND net_saving_minor <= 0
            THEN 'WORKLOAD_ADJUSTMENT'

        WHEN variance_minor > 0
            THEN 'INFLATED_CLAIM'

        WHEN variance_minor <> 0
            THEN 'AMOUNT_MISMATCH'

        WHEN net_saving_minor <= 0
            THEN 'CLASSIFICATION_REVIEW'

        ELSE 'PASS'

    END AS status

FROM variance

ORDER BY claim_id;

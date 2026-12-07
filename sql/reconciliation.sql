
WITH ledger_rows AS (

    SELECT
        l.period,
        l.currency,
        l.transaction_id,
        CAST(l.amount_minor AS INTEGER) AS amount_minor,

        COUNT(*) OVER (
            PARTITION BY l.transaction_id
        ) AS transaction_frequency

    FROM stg_ledger l

    JOIN ingested_files f
        ON l.file_id = f.file_id

    WHERE f.run_id = :run_id

),

actual AS (

    SELECT
        period,
        currency,
        COUNT(*) AS loaded_count,
        SUM(amount_minor) AS loaded_amount_minor,

        SUM(
            CASE
                WHEN transaction_frequency > 1 THEN 1
                ELSE 0
            END
        ) AS duplicate_rows

    FROM ledger_rows

    GROUP BY period, currency

),

expected AS (

    SELECT
        c.period,
        c.currency,
        CAST(c.expected_count AS INTEGER) AS expected_count,
        CAST(c.expected_amount_minor AS INTEGER)
            AS expected_amount_minor

    FROM stg_control_totals c

    JOIN ingested_files f
        ON c.file_id = f.file_id

    WHERE f.run_id = :run_id

),

group_keys AS (

    SELECT period, currency FROM actual

    UNION

    SELECT period, currency FROM expected

)

SELECT
    k.period,
    k.currency,

    e.expected_count,
    COALESCE(a.loaded_count, 0) AS loaded_count,

    e.expected_amount_minor,
    COALESCE(a.loaded_amount_minor, 0)
        AS loaded_amount_minor,

    COALESCE(a.duplicate_rows, 0) AS duplicate_rows,

    CASE

        WHEN e.period IS NULL
            THEN 'MISSING_CONTROL'

        WHEN COALESCE(a.duplicate_rows, 0) > 0
            THEN 'DUPLICATE_TRANSACTION'

        WHEN e.expected_count <> COALESCE(a.loaded_count, 0)
            THEN 'COUNT_MISMATCH'

        WHEN e.expected_amount_minor <>
             COALESCE(a.loaded_amount_minor, 0)
            THEN 'AMOUNT_MISMATCH'

        ELSE 'PASS'

    END AS status

FROM group_keys k

LEFT JOIN expected e
    ON k.period = e.period
    AND k.currency = e.currency

LEFT JOIN actual a
    ON k.period = a.period
    AND k.currency = a.currency

ORDER BY k.period, k.currency;

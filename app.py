
import sqlite3
import pandas as pd
import streamlit as st

from contextlib import closing

from src.reporting import (
    DB_PATH,
    get_latest_run,
    validate_claims,
    load_rates,
    regional_savings,
    regional_benchmark,
    format_gbp
)
from src.ai_analyst import (
    build_catalog,
    ask_ai
)

# ==========================================
# PAGE CONFIGURATION
# ==========================================

st.set_page_config(
    page_title="CostGuard",
    page_icon="📊",
    layout="wide"
)


# ==========================================
# LOAD DATA FROM EXISTING PROCESSING ENGINE
# ==========================================

def load_dashboard():

    # Open the original database in read-only mode.

    with closing(sqlite3.connect(
        DB_PATH.as_uri() + "?mode=ro",
        uri=True
    )) as source:

        # Create an isolated working copy.

        with closing(
            sqlite3.connect(":memory:")
        ) as connection:

            source.backup(connection)

            connection.execute(
                "PRAGMA foreign_keys = ON"
            )

            run_id = get_latest_run(connection)

            results = validate_claims(
                connection, run_id
            )

            if results is None:

                raise ValueError(
                    "Financial reconciliation failed. "
                    "Reporting has been blocked."
                )

            rates = load_rates(
                connection, run_id
            )

            savings = regional_savings(
                connection,
                run_id,
                results,
                rates
            )

            benchmarks = regional_benchmark(
                connection,
                run_id,
                rates
            )

            # Retrieve source evidence for investigation.

            evidence = {}

            for table in [
                "stg_sites",
                "stg_claims",
                "stg_baselines",
                "stg_ledger",
                "stg_operational_metrics"
            ]:

                evidence[table] = pd.read_sql_query(
                    f"""
                    SELECT t.*, f.file_name

                    FROM {table} t

                    JOIN ingested_files f
                        ON t.file_id = f.file_id

                    WHERE f.run_id = ?
                    """,
                    connection,
                    params=(run_id,)
                )

            files = pd.read_sql_query(
                """
                SELECT file_id, file_name,
                       file_hash, row_count

                FROM ingested_files

                WHERE run_id = ?
                """,
                connection,
                params=(run_id,)
            )

    claims = pd.DataFrame(results)

    sites = evidence["stg_sites"]

    site_regions = dict(
        zip(sites["site_id"], sites["region"])
    )

    claims["region"] = (
        claims["site_id"]
        .map(site_regions)
        .fillna("UNMAPPED")
    )

    return (
        run_id,
        claims,
        pd.DataFrame(savings),
        pd.DataFrame(benchmarks),
        evidence,
        files
    )


def local_money(value, currency):

    if pd.isna(value):
        return "Unavailable"

    return f"{currency} {value / 100:,.2f}"


# ==========================================
# APPLICATION HEADER
# ==========================================

st.title("CostGuard")

st.subheader(
    "IT Operations Cost & Savings Assurance"
)

st.caption(
    "Financial validation and regional cost intelligence "
    "using synthetic operational data."
)

try:

    (
        run_id,
        claims,
        savings,
        benchmarks,
        evidence,
        files
    ) = load_dashboard()

except Exception as exc:

    st.error(f"Reporting unavailable: {exc}")

    st.stop()


# ==========================================
# SIDEBAR FILTERS
# ==========================================

st.sidebar.header("Reporting filters")

regions = ["All regions"] + sorted(
    savings["region"].unique().tolist()
)

selected_region = st.sidebar.selectbox(
    "Region",
    regions
)

st.sidebar.markdown("---")

st.sidebar.write(f"Ingestion run: {run_id}")

st.sidebar.write("Reporting currency: GBP")

st.sidebar.write(
    f"Period: {claims['period'].min()} to "
    f"{claims['period'].max()}"
)

st.sidebar.success("Reconciliation passed")

st.sidebar.info(
    "Prototype using synthetic data and "
    "fictional exchange rates."
)


# Apply the same regional filter throughout.

if selected_region == "All regions":

    filtered_claims = claims.copy()
    filtered_savings = savings.copy()
    filtered_benchmarks = benchmarks.copy()

else:

    filtered_claims = claims[
        claims["region"] == selected_region
    ].copy()

    filtered_savings = savings[
        savings["region"] == selected_region
    ].copy()

    filtered_benchmarks = benchmarks[
        benchmarks["region"] == selected_region
    ].copy()


# ==========================================
# EXECUTIVE KPI CARDS
# ==========================================

total_savings = int(
    filtered_savings["validated_gbp_minor"].sum()
)

total_claims = len(filtered_claims)

passed_claims = int(
    (filtered_claims["status"] == "PASS").sum()
)

exception_count = total_claims - passed_claims

c1, c2, c3, c4 = st.columns(4)

c1.metric(
    "Validated savings",
    format_gbp(total_savings)
)

c2.metric(
    "Submitted claims",
    f"{total_claims:,}"
)

c3.metric(
    "Validated claims",
    f"{passed_claims:,}"
)

c4.metric(
    "Exceptions",
    f"{exception_count:,}"
)

st.caption(
    "Validated savings have passed the prototype's "
    "automated rules. They are not formally approved "
    "or audited cash savings."
)

st.divider()


# ==========================================
# APPLICATION TABS
# ==========================================

overview, benchmarking, exceptions, audit, ai = st.tabs([
    "Financial Overview",
    "Cost Benchmarking",
    "Exception Investigation",
    "Data Lineage",
    "AI Analyst"
])


# ==========================================
# TAB 1: FINANCIAL OVERVIEW
# ==========================================

with overview:

    st.header("Regional savings")

    regional_display = filtered_savings.copy()

    regional_display["Savings (GBP)"] = (
        regional_display["validated_gbp_minor"]
        / 100
    )

    regional_display = regional_display.rename(
        columns={
            "region": "Region",
            "submitted_claims": "Submitted claims",
            "validated_claims": "Validated claims",
            "exceptions": "Exceptions"
        }
    )

    regional_display = regional_display[[
        "Region",
        "Submitted claims",
        "Validated claims",
        "Exceptions",
        "Savings (GBP)"
    ]]

    st.bar_chart(
        regional_display.set_index("Region")[
            "Savings (GBP)"
        ]
    )

    st.dataframe(
        regional_display,
        hide_index=True
    )

    st.download_button(
        "Download regional financial report",
        data=regional_display.to_csv(index=False),
        file_name="costguard_regional_savings.csv",
        mime="text/csv"
    )

    st.subheader("Exception distribution")

    failed = filtered_claims[
        filtered_claims["status"] != "PASS"
    ]

    if failed.empty:

        st.success(
            "No financial exceptions in this selection."
        )

    else:

        distribution = (
            failed["status"]
            .value_counts()
            .rename_axis("Exception")
            .reset_index(name="Claims")
        )

        st.bar_chart(
            distribution.set_index("Exception")
        )

        st.dataframe(
            distribution,
            hide_index=True
        )


# ==========================================
# TAB 2: COST BENCHMARKING
# ==========================================

with benchmarking:

    st.header("Operational cost benchmarking")

    st.write(
        "Compare operating expenditure relative "
        "to operational workload."
    )

    if filtered_benchmarks.empty:

        st.info("No benchmark data available.")

    else:

        categories = sorted(
            filtered_benchmarks[
                "category"
            ].unique().tolist()
        )

        selected_category = st.selectbox(
            "Expenditure category",
            categories
        )

        benchmark_display = filtered_benchmarks[
            filtered_benchmarks["category"]
            == selected_category
        ].copy()

        benchmark_display["Operating cost (GBP)"] = (
            benchmark_display["operating_gbp_minor"]
            / 100
        )

        benchmark_display["Cost per unit (GBP)"] = (
            benchmark_display[
                "cost_per_unit_gbp"
            ].map(
                lambda value:
                float(value)
                if pd.notna(value)
                else None
            )
        )

        benchmark_display = benchmark_display.rename(
            columns={
                "region": "Region",
                "category": "Category",
                "workload_units": "Workload",
                "zero_workload_groups":
                    "Zero workload groups"
            }
        )

        benchmark_display = benchmark_display[[
            "Region",
            "Category",
            "Operating cost (GBP)",
            "Workload",
            "Cost per unit (GBP)",
            "Zero workload groups"
        ]]

        st.bar_chart(
            benchmark_display.set_index("Region")[
                "Cost per unit (GBP)"
            ]
        )

        st.dataframe(
            benchmark_display,
            hide_index=True
        )

        st.info(
            "Lower cost per unit does not necessarily "
            "mean higher efficiency. Labour costs, "
            "service complexity, workload definitions "
            "and service quality require investigation."
        )

        st.download_button(
            "Download selected benchmark report",
            data=benchmark_display.to_csv(index=False),
            file_name="costguard_benchmark.csv",
            mime="text/csv"
        )


# ==========================================
# TAB 3: EXCEPTION INVESTIGATION
# ==========================================

with exceptions:

    st.header("Financial exceptions")

    failed_claims = filtered_claims[
        filtered_claims["status"] != "PASS"
    ].copy()

    if failed_claims.empty:

        st.success(
            "No exceptions requiring investigation."
        )

    else:

        statuses = ["All exceptions"] + sorted(
            failed_claims["status"].unique().tolist()
        )

        selected_status = st.selectbox(
            "Exception type",
            statuses
        )

        if selected_status != "All exceptions":

            failed_claims = failed_claims[
                failed_claims["status"]
                == selected_status
            ]

        exception_display = failed_claims[[
            "claim_id",
            "benefit_id",
            "region",
            "category",
            "period",
            "currency",
            "claimed_minor",
            "net_saving_minor",
            "variance_minor",
            "status"
        ]].copy()

        for col in [
            "claimed_minor",
            "net_saving_minor",
            "variance_minor"
        ]:

            exception_display[col] = (
                exception_display[col] / 100
            )

        exception_display = exception_display.rename(
            columns={
                "claimed_minor": "Claimed (local)",
                "net_saving_minor": "Calculated (local)",
                "variance_minor": "Variance (local)"
            }
        )

        st.dataframe(
            exception_display,
            hide_index=True
        )

        st.download_button(
            "Download exception report",
            data=exception_display.to_csv(index=False),
            file_name="costguard_exceptions.csv",
            mime="text/csv"
        )

        st.divider()

        st.subheader("Investigate individual claim")

        selected_claim = st.selectbox(
            "Claim ID",
            failed_claims["claim_id"].tolist()
        )

        claim = failed_claims[
            failed_claims["claim_id"]
            == selected_claim
        ].iloc[0]

        currency = claim["currency"]

        a, b, c = st.columns(3)

        a.metric(
            "Claimed saving",
            local_money(
                claim["claimed_minor"],
                currency
            )
        )

        b.metric(
            "Calculated saving",
            local_money(
                claim["net_saving_minor"],
                currency
            )
        )

        c.metric(
            "Variance",
            local_money(
                claim["variance_minor"],
                currency
            )
        )

        reasons = {

            "INFLATED_CLAIM":
                "The submitted saving exceeds "
                "the calculated net saving.",

            "OVERLAPPING_BENEFIT":
                "Multiple claims reference the "
                "same underlying benefit ID.",

            "PRODUCTIVITY_NOT_SAVING":
                "Productivity improvement has not "
                "produced a positive financial saving.",

            "CLASSIFICATION_REVIEW":
                "The benefit or baseline classification "
                "requires financial review.",

            "WORKLOAD_ADJUSTMENT":
                "Reduced workload affects the "
                "calculated efficiency saving.",

            "MISSING_EVIDENCE":
                "Supporting financial or operational "
                "evidence is missing.",

            "SOURCE_MISMATCH":
                "Supporting source records contain "
                "inconsistent business attributes.",

            "AMOUNT_MISMATCH":
                "The submitted amount does not match "
                "the calculated net saving."
        }

        st.warning(
            reasons.get(
                claim["status"],
                "Financial investigation required."
            )
        )

        # Display the financial calculation.

        components = [

            ("Original baseline", "baseline_minor"),

            ("Adjusted baseline",
             "adjusted_baseline_minor"),

            ("Operating expenditure",
             "operating_minor"),

            ("Implementation expenditure",
             "implementation_minor"),

            ("Gross saving",
             "gross_saving_minor"),

            ("Net saving",
             "net_saving_minor")

        ]

        calculation = pd.DataFrame([

            {
                "Financial component": label,

                "Amount": local_money(
                    claim[column], currency
                )
            }

            for label, column in components

        ])

        st.dataframe(
            calculation,
            hide_index=True
        )

        # Retrieve source evidence for this claim.

        benefit_id = claim["benefit_id"]

        source_claims = evidence["stg_claims"]

        source_baselines = evidence["stg_baselines"]

        source_ledger = evidence["stg_ledger"]

        source_metrics = evidence[
            "stg_operational_metrics"
        ]

        with st.expander("Source claim records"):

            st.dataframe(
                source_claims[
                    source_claims["benefit_id"]
                    == benefit_id
                ],
                hide_index=True
            )

        with st.expander("Original baseline evidence"):

            st.dataframe(
                source_baselines[
                    source_baselines["benefit_id"]
                    == benefit_id
                ],
                hide_index=True
            )

        with st.expander("Supporting ledger transactions"):

            st.dataframe(
                source_ledger[
                    source_ledger["benefit_id"]
                    == benefit_id
                ],
                hide_index=True
            )

        with st.expander("Operational workload evidence"):

            st.dataframe(
                source_metrics[

                    (source_metrics["site_id"]
                     == claim["site_id"])

                    & (source_metrics["period"]
                       == claim["period"])

                    & (source_metrics["category"]
                       == claim["category"])

                ],
                hide_index=True
            )

        st.caption(
            "Exceptions are withheld from validated "
            "savings reporting pending investigation. "
            "Finance approval workflows are outside "
            "the current prototype scope."
        )


# ==========================================
# TAB 4: DATA LINEAGE
# ==========================================

with audit:

    st.header("Source data and audit trail")

    st.metric(
        "Source files",
        len(files)
    )

    st.metric(
        "Ingested source records",
        f"{int(files['row_count'].sum()):,}"
    )

    st.dataframe(
        files,
        hide_index=True
    )

    selected_file = st.selectbox(
        "Inspect source file",
        files["file_name"].tolist()
    )

    selected_file_id = files.loc[
        files["file_name"] == selected_file,
        "file_id"
    ].iloc[0]

    matching_table = None

    for table, frame in evidence.items():

        source_rows = frame[
            frame["file_id"] == selected_file_id
        ]

        if not source_rows.empty:

            matching_table = source_rows

            break

    if matching_table is not None:

        st.write(
            f"Source records: {len(matching_table):,}"
        )

        st.dataframe(
            matching_table.head(100),
            hide_index=True
        )

        st.caption(
            "Showing the first 100 source records."
        )

    else:

        st.info(
            "File metadata is available. Row-level "
            "preview is not enabled for this file."
        )

    st.download_button(
        "Download ingestion audit metadata",
        data=files.to_csv(index=False),
        file_name="costguard_ingestion_audit.csv",
        mime="text/csv"
    )


# ==========================================
# TAB 5: AI ANALYST
# ==========================================

with ai:

    st.header("CostGuard AI Analyst")

    st.write(
        "Ask natural-language questions about "
        "validated savings, financial exceptions "
        "and operational cost benchmarking."
    )

    st.info(
        "The AI uses the complete current "
        "ingestion snapshot across all regions. "
        "It does not use the sidebar region filter."
    )

    catalog = build_catalog(

        claims.to_dict("records"),

        savings.to_dict("records"),

        benchmarks.to_dict("records")

    )

    examples = [

        "What are our global validated savings?",

        "Why were claims excluded from reporting?",

        "Explain why claim C0007 failed.",

        "Are any benefits being counted twice?",

        "Which region has the highest "
        "maintenance cost per unit?",

        "What will our savings be next year?"

    ]

    example = st.selectbox(
        "Example question",
        ["Select an example"] + examples
    )

    question = st.text_area(
        "Or enter your own question"
    )

    final_question = question.strip()

    if not final_question:

        if example != "Select an example":

            final_question = example

    if st.button(
        "Analyse financial evidence",
        key="analyse_ai"
    ):

        if not final_question:

            st.warning(
                "Please enter or select a question."
            )

        else:

            try:

                with st.spinner(
                    "Analysing financial evidence..."
                ):

                    result = ask_ai(
                        final_question,
                        catalog
                    )

                if result["status"] == "ANSWERED":

                    st.success(
                        "Evidence references validated."
                    )

                else:

                    st.warning(
                        "Insufficient supporting evidence."
                    )

                for paragraph in result["answer"]:

                    st.text(paragraph)

                with st.expander(
                    "Supporting evidence references"
                ):

                    for evidence_id in (
                        result["evidence_ids"]
                    ):

                        st.code(evidence_id)

                        st.write(catalog[evidence_id])

                st.caption(

                    "AI-selected evidence from "

                    f"ingestion run {run_id}. "

                    "This is not Finance approval."

                )

            except Exception as exc:

                print(f"AI error type: {type(exc).__name__}")
                print(f"API error code: {getattr(exc, 'code', 'N/A')}")
                print(f"API status: {getattr(exc, 'status', 'N/A')}")

                st.error(
                    "AI analysis could not be completed "
                    "or the response failed validation. "
                    "Use the existing financial "
                    "dashboard to investigate the data."
                )

    with st.expander(
        "View available financial evidence"
    ):

        st.json(catalog)


# ==========================================
# FOOTER
# ==========================================

st.divider()

st.caption(
    "CostGuard | Independent portfolio prototype | "
    "Synthetic financial and operational data | "
    "Not connected to any enterprise production system"
)

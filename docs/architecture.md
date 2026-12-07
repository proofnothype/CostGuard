# CostGuard: architecture and design notes

## Scope

This is a local, synthetic-data prototype, not a production financial system. I kept the design small to explore financial controls, technical trade-offs and AI evaluation without unnecessary infrastructure.

## Processing flow

```mermaid
flowchart TD
    A[Seven synthetic CSV files] --> B[Python ingestion: hash and structural checks]
    B --> C[(SQLite staging and ingestion history)]
    C --> D{Ledger reconciliation}
    D -->|Fail| E[Block savings processing]
    D -->|Pass| F[SQL savings validation]
    F --> G[Claim validation results]
    G --> H[GBP savings reporting]
    C --> I[Operating cost and workload benchmarking]
    D -->|Pass| I
    H --> J[Streamlit dashboard]
    I --> J
    G --> J
    C --> J
    J --> K[Financial evidence catalogue]
    K --> L[Gemini selects evidence IDs]
    L --> M{Python response validation}
    M -->|Valid| N[Display catalogue facts]
    M -->|Invalid or unavailable| O[Withhold AI answer]
```

The benchmarking step also uses validated business keys and source attributes. The dashboard runs processing against an in-memory copy of the database, opened from the original in read-only mode. This avoids modifying the original database through UI interactions. The AI is optional and cannot change financial records.

## Source data and grain

| Source | Role |
| --- | --- |
| `sites.csv` | Site, region and currency mapping |
| `operational_metrics.csv` | Workload at site, month and cost-category level |
| `baselines.csv` | Baseline expenditure at benefit level |
| `claims.csv` | Submitted savings claims |
| `ledger.csv` | Actual operating and implementation transactions |
| `exchange_rates.csv` | Monthly currency-to-GBP conversion rates |
| `control_totals.csv` | Expected ledger counts and amounts by month and currency |

Each synthetic ledger transaction is tagged with the benefit it relates to. Real ledgers typically record cost centres, accounts and suppliers; attributing spend to a savings initiative would require a separate mapping and agreed allocation rules.

The generator produces control totals before ingestion. They simulate a separate source audit file; they are not independently obtained from a real accounting system.

Raw staging preserves source file and row references. The ingestion process uses SHA-256 file hashes and a snapshot hash to skip identical completed inputs. A changed snapshot is treated as a new ingestion run; this is not incremental transaction-level change capture or a complete restatement mechanism.

## Financial controls

The ledger reconciliation compares actual loaded counts and amounts against expected control totals, and checks duplicate transaction IDs. It runs before savings validation. One failed group blocks the entire snapshot in the current prototype. A production design might allow affected partitions to be quarantined, subject to Finance's reporting policy.

Savings are calculated in integer local minor units:

1. Adjusted baseline = original baseline × current workload / baseline workload.
2. Gross saving = adjusted baseline − operating expenditure.
3. Net saving = gross saving − implementation expenditure.
4. Variance = submitted saving − calculated net saving.

The model uses integer division for workload adjustment and a simple proportional cost assumption. SQL aggregates ledger transactions before joining them to claims, preventing one-to-many join multiplication. Business keys and numeric inputs are checked before calculation. Each claim receives one primary exception status. Once the ledger has reconciled, the model treats the absence of an implementation-cost line as zero implementation expenditure. This assumes that the source ledger contains all relevant implementation costs. Claims below the calculated saving are also held for review: the current policy requires an exact match in local minor units, with no tolerance.

| Scenario | Expected treatment |
| --- | --- |
| C0002 | Inflated claim: £1,500 submitted against £800 calculated |
| C0003 and C0004 | Shared benefit B0003; both claims withheld for review |
| C0005 | Reported productivity improvement without positive net saving |
| C0006 | Benefit or baseline classification requires review |
| C0007 | Workload adjustment reduces calculated saving to zero |

A zero variance alone is not enough to pass validation. The system does not approve claims or settle ownership disputes. The current shared-ID check misses overlaps where different teams use different IDs for the same evidence.

## Reporting

Only claims with `PASS` status contribute to the validated savings total. GBP conversion uses Python Decimal and half-up rounding per claim. Benchmark operating costs are converted per site/month/category subtotal, independently of whether the associated savings claim passed. Workload is counted once at its own grain. Regional unit cost is total GBP operating cost divided by total workload, not an average of site unit costs. Zero-workload groups are not given a misleading unit cost.

| Region | Validated savings |
| --- | ---: |
| UK | £283,200 |
| Europe | £244,800 |
| North America | £151,680 |
| Asia Pacific | £97,920 |
| Total | £777,600 |

Cost comparisons identify areas to investigate, not proof of inefficiency. Local labour costs, service quality and workload definitions matter.

## AI design

The application builds a catalogue of calculated facts and identifiers such as `global`, `claim:C0007` and `benchmark:Maintenance`. Gemini receives the catalogue and the question and returns a structured response with `status` and `evidence_ids`. Python rejects unexpected fields, missing or unknown evidence identifiers, duplicate references and inconsistent status/evidence combinations. It displays only the corresponding catalogue facts, or an insufficient-evidence message.

This design reduces the risk of displaying invented amounts. A valid ID can nevertheless be irrelevant to a question. The catalogue covers a limited set of questions; it is not a general financial query engine. It is rebuilt from the current snapshot, and the AI tab uses all regions rather than the sidebar filter. Only synthetic evidence is sent to the external provider.

The prototype uses a configurable model, a request timeout and error handling so core financial reporting remains available when AI requests fail.

## Validation approach

- Offline tests: 24 passed locally on Windows (Python 3.14.5), including three review follow-up tests. Negative cases include missing ledger records, missing baselines, malformed amounts, missing FX rates and invalid AI outputs. A separate AI-assisted review reproduced the original 21 passing tests before the fixes.
- Live evaluation: six locally reported passes against predefined expected evidence IDs and status. The same questions appear as examples in the dashboard. The cases cover global results, exceptions, C0007, overlapping benefits, maintenance benchmarking and an unsupported future forecast.
- Review follow-up: three additional offline regression cases cover zero implementation expenditure, an inflated claim with reduced workload, and a one-penny under-claim. All three passed locally. The original regional savings totals and claim counts were unchanged; the reporting run also returned all 20 regional/category benchmark rows.
- Dashboard: manual checks during development; no automated UI test suite is claimed.
- CI: GitHub Actions rebuilds the synthetic dataset on a clean runner and executes the offline regression suite without API credentials or live model calls. The initial workflow passed successfully. It is not a deployment pipeline.

## Before enterprise use

Review existing systems and financial definitions first. Establish source completeness, baseline approval, benefit ownership, financial sign-off, restatement and reporting requirements. Consider evidence-level overlap detection, role-based access, data minimisation, operational monitoring, performance testing and a larger independent AI evaluation dataset. These are future design decisions, not implemented capabilities.

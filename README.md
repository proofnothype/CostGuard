# CostGuard
[![CI Tests](https://github.com/proofnothype/CostGuard/actions/workflows/tests.yml/badge.svg)](https://github.com/proofnothype/CostGuard/actions/workflows/tests.yml)

A small prototype for checking IT operations savings and comparing costs across regions.

## Why I built it

While preparing for a technical programme management role focused on cost optimisation, I wanted to explore a few practical questions. How can a business tell whether a reported saving is supported by financial evidence? How can it avoid counting the same benefit twice? How can teams compare operating costs when their workloads and currencies differ?

I built CostGuard using Python, SQL and Streamlit, with AI-assisted development. I used synthetic data to recreate these problems and test possible controls. The project is not based on any company's internal systems or confidential data. Before proposing a solution at enterprise scale, I would first understand the existing systems, financial policies, workflows and operational volumes.

## What it does

- Loads CSV files into SQLite and records file hashes, source rows and ingestion history. Reprocessing an identical completed snapshot is skipped.
- Reconciles ledger record counts and amounts against source control totals, and checks for duplicate transaction IDs. A failed reconciliation blocks savings validation for that snapshot.
- Calculates savings using historical baselines, workload, operating costs and implementation costs. Flags claims that require further review.
- Converts validated savings to GBP and compares regional operating cost per workload unit within each expenditure category.
- Provides a Streamlit dashboard with regional filters, exception investigation, source evidence and CSV downloads.
- Uses Gemini to select relevant financial evidence in response to natural-language questions. Python validates the returned references and displays the corresponding facts, rather than allowing the model to generate monetary values freely.

## Example results

The synthetic dataset covers January to December 2025, ten sites, four regions and five cost categories. Exchange rates are fictional.

| Measure | Result |
| --- | ---: |
| Source files | 7 |
| Source records | 15,106 |
| Ledger transactions | 12,000 |
| Savings claims | 1,200 |
| Claims passing automated validation | 1,194 |
| Claims requiring review | 6 |
| Global validated savings (GBP) | £777,600 |

These results were reproduced during local development. The amounts are modelled savings that pass the prototype's rules, not audited or Finance-approved cash savings. The claim pass rate is a property of the synthetic dataset, not an accuracy measure.

### A simple example

Claim C0007 reports a saving of £2,064. The original baseline is £10,320, but workload fell from 100 to 80 units. Under the prototype's proportional cost assumption, the adjusted baseline is £8,256. Actual operating expenditure is also £8,256, so the calculated net saving is zero. The claim is flagged for review rather than included in validated savings.

## Run locally

The project was developed on Windows using Python 3.14.5. From the project root, create and activate a virtual environment in PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Generate the synthetic data and build the database:

```powershell
New-Item -ItemType Directory -Force data/raw, data/expected | Out-Null
python -m src.generate_data
python -m src.init_db
python -m src.ingest
python -m src.validate
python -m src.reporting
```

Start the dashboard:

```powershell
python -m streamlit run app.py
```

Open `http://localhost:8501` if the browser does not open automatically.

### Optional AI Analyst

The financial dashboard works without an AI key. To enable live AI requests, obtain a Gemini API key and choose a model available to your account. In the same PowerShell session, before starting Streamlit:

```powershell
$secureKey = Read-Host "Gemini API key" -AsSecureString
$env:GEMINI_API_KEY = [System.Net.NetworkCredential]::new("", $secureKey).Password
$env:GEMINI_MODEL = Read-Host "Available Gemini model ID"
```

Do not store credentials in source files or commit them. API calls may incur charges. Only use synthetic data with this prototype.

## Testing

```powershell
python -m pytest tests -v
```

The local regression suite passed 24 tests: two reconciliation, six savings validation, four reporting, nine AI response/evidence tests and three follow-up tests. These tests do not call the external AI service. A separate AI-assisted review reproduced the original 21 passing tests and identified financial edge cases. I corrected two validation rules, retained the conservative exact-match policy for under-claims and added three regression tests. All 24 passed locally on Windows (Python 3.14.5), and the original reporting figures were unchanged.

With an API key configured, run the separate live evaluation:

```powershell
python -m src.evaluate_ai
```

Six out of six predefined live evaluation cases passed in the reported local run. The same questions are available as dashboard examples. This measures evidence selection on a small set of questions, including one unsupported forecast request. It does not establish general model accuracy or production readiness. The proposed GitHub Actions workflow runs the offline regression suite only.

## What I would improve next

- Overlapping claims: the current check relies on a shared benefit ID. Teams using separate IDs may report the same underlying saving. I would explore matching evidence such as contract, asset, invoice line or transaction IDs, site and reporting period, with Finance reviewing allocations. AI could flag similar initiative descriptions for review.
- Financial methodology: synthetic ledger transactions already carry a benefit ID. Mapping real accounting transactions to benefits would be a separate step. The workload adjustment assumes proportional costs. The prototype treats absent implementation-cost lines as zero after reconciliation and holds any under-claim for review, even a one-penny difference. A real implementation should distinguish fixed and variable costs, agree FX and rounding policies, and distinguish realised savings, cost avoidance, released capacity and cash impact. Baseline approval and financial sign-off are outside the prototype.
- Data assurance: aggregate control totals cannot detect every offsetting error or identify a missing transaction by themselves. Stronger source-level reconciliation, immutable snapshots and restatement controls would be needed.
- AI and scale: the current model receives a small evidence catalogue in full. At larger scale I would retrieve only authorised, relevant evidence, measure selection quality on a larger evaluation set and strengthen security controls. Existing evidence IDs can still be selected incorrectly.
- Deployment: the dashboard copies the database into memory and recalculates on interaction. An enterprise design would likely separate batch processing and reporting, serve versioned results and add authentication, access controls and monitoring.

See [Architecture and design notes](docs/architecture.md) for more detail.

## Dashboard screenshots

### Financial overview

![Financial overview](docs/screenshots/01-overview.png)

### Cost benchmarking

![Cost benchmarking](docs/screenshots/02-benchmarking.png)

### Exception investigation

![Exception investigation](docs/screenshots/03-exception.png)

### Data lineage

![Data lineage](docs/screenshots/04-lineage.png)

### AI Analyst

![AI Analyst](docs/screenshots/05-ai-analyst.png)

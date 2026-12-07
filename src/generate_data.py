
import csv
from pathlib import Path
from collections import defaultdict

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
EXPECTED = ROOT / "data" / "expected"

RAW.mkdir(parents=True, exist_ok=True)
EXPECTED.mkdir(parents=True, exist_ok=True)

CATEGORIES = [
    "Infrastructure",
    "Software Licensing",
    "Workforce",
    "Maintenance",
    "Procurement"
]

REGIONS = [
    ("UK", "GBP"),
    ("Europe", "EUR"),
    ("North America", "USD"),
    ("Asia Pacific", "AUD")
]

# Fictional exchange rates to GBP.
# These are not real historical market rates.
FX_RATES = {
    "GBP": 1.00,
    "EUR": 0.85,
    "USD": 0.79,
    "AUD": 0.51
}


def write_csv(folder, filename, rows):
    path = folder / filename

    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(
            file,
            fieldnames=list(rows[0].keys())
        )
        writer.writeheader()
        writer.writerows(rows)

    print(f"{filename}: {len(rows):,} records")


sites = []
metrics = []
baselines = []
claims = []
ledger = []
exchange_rates = []

claim_number = 0
transaction_number = 0

for site_index in range(10):

    site_id = f"S{site_index + 1:03}"
    region, currency = REGIONS[site_index % 4]

    sites.append({
        "site_id": site_id,
        "region": region,
        "currency": currency
    })

    for month in range(1, 13):

        period = f"2025-{month:02}"

        for category_index, category in enumerate(CATEGORIES):

            baseline_units = 100
            current_units = 100

            # Lower workload for the maintenance scenario.
            if site_index == 0 and month == 1 and category_index == 3:
                current_units = 80

            metrics.append({
                "site_id": site_id,
                "period": period,
                "category": category,
                "baseline_units": baseline_units,
                "current_units": current_units
            })

            for opportunity in range(1, 3):

                claim_number += 1

                claim_id = f"C{claim_number:04}"
                benefit_id = f"B{claim_number:04}"

                # Monetary values are in integer minor units.
                # For GBP, 100 minor units = £1.
                baseline = (
                    1_000_000
                    + site_index * 10_000
                    + month * 1_000
                    + category_index * 10_000
                    + opportunity * 1_000
                )

                adjusted_baseline = (
                    baseline * current_units // baseline_units
                )

                gross_saving = 100_000
                implementation_cost = 20_000
                baseline_type = "historical"
                hours_saved = 0

                # Seeded scenario: productivity without spend reduction.
                if claim_id == "C0005":
                    gross_saving = 0
                    implementation_cost = 0
                    hours_saved = 500

                # Seeded scenario: planned expenditure avoided.
                if claim_id == "C0006":
                    baseline_type = "planned"

                # Seeded scenario: lower spend caused by lower workload.
                if claim_id == "C0007":
                    gross_saving = 0
                    implementation_cost = 0

                actual_cost = adjusted_baseline - gross_saving

                baselines.append({
                    "benefit_id": benefit_id,
                    "site_id": site_id,
                    "period": period,
                    "category": category,
                    "currency": currency,
                    "baseline_minor": baseline,
                    "baseline_type": baseline_type
                })

                claims.append({
                    "claim_id": claim_id,
                    "benefit_id": benefit_id,
                    "site_id": site_id,
                    "period": period,
                    "category": category,
                    "currency": currency,
                    "benefit_type": "realised_saving",
                    "claimed_minor": gross_saving - implementation_cost,
                    "hours_saved": hours_saved
                })

                # Nine operational expenditure entries.
                for line in range(9):

                    transaction_number += 1

                    amount = actual_cost // 9

                    if line == 8:
                        amount += actual_cost % 9

                    ledger.append({
                        "transaction_id": f"T{transaction_number:06}",
                        "benefit_id": benefit_id,
                        "site_id": site_id,
                        "period": period,
                        "currency": currency,
                        "cost_type": "operating",
                        "amount_minor": amount
                    })

                # One implementation cost entry.
                transaction_number += 1

                ledger.append({
                    "transaction_id": f"T{transaction_number:06}",
                    "benefit_id": benefit_id,
                    "site_id": site_id,
                    "period": period,
                    "currency": currency,
                    "cost_type": "implementation",
                    "amount_minor": implementation_cost
                })


# Introduce deliberately incorrect savings claims.
claims[1]["claimed_minor"] = 150_000

# Two initiatives claim the same underlying benefit.
claims[3]["benefit_id"] = claims[2]["benefit_id"]

# Productivity incorrectly reported as financial savings.
claims[4]["claimed_minor"] = 100_000

# Lower workload incorrectly reported as financial savings.
claims[6]["claimed_minor"] = (
    baselines[6]["baseline_minor"] * 20 // 100
)


# Generate fictional exchange rates.
for month in range(1, 13):
    for currency, rate in FX_RATES.items():
        exchange_rates.append({
            "period": f"2025-{month:02}",
            "currency": currency,
            "gbp_rate": rate
        })


# Source control totals.
totals = defaultdict(lambda: {"count": 0, "amount": 0})

for record in ledger:
    key = (record["period"], record["currency"])
    totals[key]["count"] += 1
    totals[key]["amount"] += record["amount_minor"]

control_totals = [
    {
        "period": period,
        "currency": currency,
        "expected_count": values["count"],
        "expected_amount_minor": values["amount"]
    }
    for (period, currency), values in sorted(totals.items())
]


# Independently specified expected validation outcomes.
expected_results = [
    {"claim_id": "C0001", "expected": "PASS"},
    {"claim_id": "C0002", "expected": "INFLATED_CLAIM"},
    {"claim_id": "C0003", "expected": "OVERLAPPING_BENEFIT"},
    {"claim_id": "C0004", "expected": "OVERLAPPING_BENEFIT"},
    {"claim_id": "C0005", "expected": "PRODUCTIVITY_NOT_SAVING"},
    {"claim_id": "C0006", "expected": "CLASSIFICATION_REVIEW"},
    {"claim_id": "C0007", "expected": "WORKLOAD_ADJUSTMENT"},
    {"claim_id": "C0008", "expected": "PASS"}
]


write_csv(RAW, "sites.csv", sites)
write_csv(RAW, "operational_metrics.csv", metrics)
write_csv(RAW, "baselines.csv", baselines)
write_csv(RAW, "claims.csv", claims)
write_csv(RAW, "ledger.csv", ledger)
write_csv(RAW, "exchange_rates.csv", exchange_rates)
write_csv(RAW, "control_totals.csv", control_totals)
write_csv(EXPECTED, "expected_results.csv", expected_results)

print("\nCostGuard synthetic data generation completed.")

# R1: Exposure Aggregation by District, Agri Sector, and Branch ID

## Purpose

The R1 exposure aggregation module aggregates `balance outstanding` from a synthetic loan portfolio by the dimensions of **(district, agri sector, branch ID)** using a geography master for pincode-to-district mapping. The module applies explicit validation and exclusion rules, produces four output CSVs, and ensures no personally identifiable information (PII) appears in any output.

This is **synthetic portfolio analysis** and is **not validated against real PNB borrower data**. The synthetic portfolio contains 5,000 accounts used for development and testing purposes only.

## Input Files

### Synthetic Portfolio (`SYNTHETIC_not_PNB_data_portfolio_v1.csv`)

- **5,000 rows** of loan account data
- Relevant fields per row:
  - `pincode` — 6-digit postal code used for district lookup
  - `balance outstanding` — exposure measure in rupees (integer, **not** `sanction amount`)
  - `branch ID` — e.g. `BR101`
  - `agri sector` — e.g. `Horticulture`, `Farm Mechanization`, `Crop Production`, `Non-Agri`, `Irrigation`
  - `account number` — used for deterministic pseudonymisation (SHA-256, first 16 hex chars)
  - `customer ID`, `customer name`, `borrowers address` — **excluded from all outputs** (PII)

### Geography Master (`geography_master_v1.csv`)

- **19,300 entries** mapping pincodes to districts
- Columns relevant to R1:
  - `pincode` — 6-digit string
  - `mapping_status` — one of: `mapped`, `outside_project_scope`, `ambiguous_district`, `ambiguous_state`
  - `district_code` — integer 502–523 (may be NaN for non-mapped pincodes)
  - `canonical_district_name` — district name string
  - `state_name`, `state_code`, `cluster_id`, `climate_zone` — not used in aggregation

## Aggregation Dimensions

Output is grouped by the tuple **(district, agri sector, branch ID)** where:

- **district** — derived from pincode via the geography master (`district_code` integer 502–523)
- **agri sector** — the `agri sector` field from the portfolio
- **branch ID** — the `branch ID` field from the portfolio

Rows are aggregated by summing `balance outstanding` within each group and counting the number of accounts.

## Exposure Measure

- **`balance outstanding`** — the rupee amount is the exposure measure
- **`sanction amount`** is **never** used; doing so would produce incorrect results
- Aggregated totals are sums of `balance outstanding` only

## Validation and Exclusion Rules

Accounts are screened in the following order. Accounts failing any check are excluded with a recorded reason and never enter exposure totals.

| Rule | Condition | Exclusion Reason |
|---|---|---|
| Negative balance | `balance outstanding < 0` | `negative_balance` |
| Missing balance (empty) | `balance outstanding` is blank | `missing_balance` |
| Non-numeric balance | `balance outstanding` cannot be parsed as integer | `missing_balance` |
| Missing branch ID | `branch ID` field is blank/empty | `missing_branch` |
| Missing agri sector | `agri sector` field is blank/empty | `missing_sector` |
| Unmapped pincode | Pincode not present in geography master | `outside_project_scope` |
| Ambiguous district | `mapping_status == ambiguous_district` | `ambiguous_district` |
| Ambiguous state | `mapping_status == ambiguous_state` | `ambiguous_state` |
| Duplicate/conflicting pincode | Same pincode maps to >1 district_code in geography master | `ambiguous_district` |

> **Note**: Zero (`0`) balance is treated as valid and included in exposure totals. Only strictly negative values are excluded.

## Account Reference Pseudonymisation

- Each account's `account number` is hashed using **SHA-256**
- The output is the **first 16 hexadecimal characters** of the digest
- The hash is deterministic: the same account number always produces the same reference
- Original account numbers, customer IDs, names, and addresses **never appear** in any output CSV

## Generated Output Files

All CSVs are written to the directory specified by the `output_dir` parameter (default: `risk_layer_test_output/` relative to repo root).

### 1. `exposure_by_district_sector_branch_v1.csv`

- grouped by **(district, agri sector, branch ID)**
- Columns: `district`, `agri sector`, `branch ID`, `exposure_balance_outstanding`, `account_count`
- `exposure_balance_outstanding` is integer rupees; `account_count` is integer count

### 2. `exposure_district_totals_v1.csv`

- grouped by **district** only
- Columns: `district`, `total_exposure`
- `total_exposure` is integer rupees sum across all agri sectors and branch IDs within the district

### 3. `exposure_reconciliation_v1.csv`

- Reconciliation of portfolio total vs aggregated total
- Columns: `metric`, `value`, `status`, `detail`
- Includes:
  - `aggregated_exposure_total` — sum of all valid aggregated exposure
  - `portfolio_total_balance_outstanding` — sum of valid (excluded‑removed) portfolio balances
  - Per-exclusion‑reason breakdown rows (e.g. `excluded_negative_balance`)
  - Status: `pass` when totals match, `fail` otherwise

### 4. `exclusion_report_v1.csv`

- One row per excluded account
- Columns: `pincode`, `account_ref`, `exclusion_reason`
- `account_ref` is the SHA-256 first‑16‑hex pseudonym (not the original account number)
- No PII columns (no customer name, ID, or address)

## How to Run

### On Windows (repo root directory)

```cmd
:: Install dependencies (pandas, pytest)
pip install pandas pytest

:: Run the R1 aggregation module
python -m risk_layer.exposure_aggregation.py

:: Or run from the risk_layer directory:
python exposure_aggregation.py
```

### Running the test suite

```cmd
:: From the repository root (PNB--QWRF)
python -m pytest risk_layer/tests/test_exposure_aggregation.py -v
```

Expected output: **22 tests passed**, reconciliation difference `₹0` for the 5,000‑account synthetic portfolio.

### Custom output directory

```cmd
python -m risk_layer.exposure_aggregation.py --output-dir .\my_output
```

Or via the Python API:

```python
from risk_layer.exposure_aggregation import aggregate_exposure
result = aggregate_exposure(
    portfolio_path="data/private/synthetic/SYNTHETIC_not_PNB_data_portfolio_v1.csv",
    geography_path="geography_master/geography_master_v1.csv",
    output_dir="risk_layer_test_output",
)
print(result)
# {'portfolio_rows': 5000, 'valid_rows': <count>, 'reconciliation_status': 'pass', 'discrepancy_rupees': 0}
```

## Validation Results

- **22 automated tests pass** (as of the current implementation)
- **Reconciliation discrepancy**: `₹0` (portfolio total exactly equals aggregated total) for the 5,000‑account synthetic portfolio
- **No PII** in any output CSV (columns checked: `customer name`, `customer ID`, `account number`, `borrowers address` absent)
- **Exclusion rules** correctly filter negative balances, missing values, non‑numeric balances, missing dimensions, and geography‑mapping issues

---

> **Disclaimer**: This module processes a synthetic dataset generated for development purposes. It does not represent validated financial analysis of actual Punjab National Bank (PNB) customer data. All figures, exclusion counts, and reconciliation results apply solely to the synthetic portfolio.
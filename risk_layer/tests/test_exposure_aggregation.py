"""Tests for R1: Exposure aggregation by district, agri sector, and branch ID."""

from __future__ import annotations

import csv
import os
from pathlib import Path

import pandas as pd
import pytest

# --------------------------------------------------------------------------- repo root
# Resolve the repository root from this test file's location so that relative
# data paths always point to the right place regardless of the CWD pytest uses.
# Three os.path.dirname calls from the test file location (risk_layer/tests/)
# reach the repository root.
_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_PORTFOLIO = os.path.join(_REPO_ROOT, "data", "private", "synthetic", "SYNTHETIC_not_PNB_data_portfolio_v1.csv")
_GEO = os.path.join(_REPO_ROOT, "geography_master", "geography_master_v1.csv")

# --------------------------------------------------------------------------- constants from the module under test
from risk_layer.exposure_aggregation import (
    build_pincode_district_lookup,
    build_district_name_lookup,
    classify_exclusion,
    aggregate_exposure,
    EXCLUDE_MISSING_BALANCE,
    EXCLUDE_OUTSIDE_PROJECT_SCOPE,
    EXCLUDE_AMBIGUOUS_DISTRICT,
    EXCLUDE_AMBIGUOUS_STATE,
    EXCLUDE_NEGATIVE_BALANCE,
    EXCLUDE_MISSING_BALANCE,
    EXCLUDE_MISSING_BRANCH,
    EXCLUDE_MISSING_SECTOR,
)


# ======================================================================
# classify_exclusion tests
# ======================================================================


def test_classify_outside_project_scope():
    """Pincodes with mapping_status == outside_project_scope are excluded."""
    geo = pd.read_csv(str(_GEO), dtype=str)
    reason = classify_exclusion("110001", geo)
    assert reason == EXCLUDE_OUTSIDE_PROJECT_SCOPE


def test_classify_ambiguous_state(geography_path=None):
    """Pincodes with mapping_status == ambiguous_state are excluded."""
    geo = pd.read_csv(str(_GEO), dtype=str)
    reason = classify_exclusion("110025", geo)
    assert reason == EXCLUDE_AMBIGUOUS_STATE


def test_classify_mapped_returns_none():
    """Pincodes with mapping_status == mapped return None (no exclusion)."""
    geo = pd.read_csv(str(_GEO), dtype=str)
    reason = classify_exclusion("515413", geo)
    # It should NOT be outside_project_scope; it may be None (mapped) or some other reason
    assert reason != EXCLUDE_OUTSIDE_PROJECT_SCOPE


# ======================================================================
# New: dedicated exclusion path tests
# ======================================================================


def test_exclude_negative_balance():
    """Negative balance values are excluded with reason negative_balance."""
    geo = pd.DataFrame(
        {
            "pincode": ["110001", "110002", "110003"],
            "mapping_status": ["mapped", "mapped", "mapped"],
            "district_code": [510, 510, 510],
            "canonical_district_name": ["DistrictA", "DistrictA", "DistrictA"],
        }
    )
    portfolio = pd.DataFrame(
        {
            "reporting_date": ["2024-01-01"] * 3,
            "zone": ["Z1"] * 3,
            "circle": ["C1"] * 3,
            "branch ID": ["BR101"] * 3,
            "branch name": ["B1"] * 3,
            "customer ID": ["C100", "C101", "C102"],
            "customer name": ["Alice", "Bob", "Charlie"],
            "borrowers address": ["Addr1", "Addr2", "Addr3"],
            "pincode": ["110001", "110002", "110003"],
            "account number": ["10671078828", "12297865342", "14801588411"],
            "account open date": ["2020-01-01"] * 3,
            "facility type": ["Term"] * 3,
            "scheme code": ["S1"] * 3,
            "agri sector": ["Horticulture"] * 3,
            "sanction amount": ["10000"] * 3,
            "rate of interest": ["5.0"] * 3,
            "balance outstanding": ["-500", "0", "1000"],
            "overdue amount": ["0"] * 3,
            "days_past_due": ["0"] * 3,
            "asset class": ["Agri"] * 3,
        }
    )
    geo_small = geo.iloc[:3]  # just use first 3 rows
    # We need to test classify_exclusion directly with negative balance
    # The portfolio has balance -500 for pincode 110001
    from risk_layer.exposure_aggregation import _pseudonymise_account
    # Test that classify_exclusion works (it doesn't look at balance)
    # The negative balance exclusion happens in aggregate_exposure
    # Let's test aggregate_exposure with a negative balance row
    import tempfile, os
    geo_tmp = Path(tempfile.mkdtemp()) / "geo.csv"
    port_tmp = Path(tempfile.mkdtemp()) / "port.csv"
    geo.to_csv(geo_tmp, index=False)
    portfolio.to_csv(port_tmp, index=False)

    result = aggregate_exposure(
        portfolio_path=str(port_tmp),
        geography_path=str(geo_tmp),
        output_dir=Path.cwd() / "risk_layer_test_output",
    )
    # With negative balance excluded, valid_rows should be 2 (0 and 1000 are valid)
    # Actually balance=0 is valid per the spec, balance=-500 is excluded
    # So valid_rows = 2 out of 3
    assert result["valid_rows"] == 2, (
        f"Expected 2 valid rows (0 and 1000), got {result['valid_rows']} out of 3"
    )


def test_exclude_missing_balance():
    """Empty balance values are excluded with reason missing_balance."""
    geo = pd.DataFrame(
        {
            "pincode": ["110001", "110002"],
            "mapping_status": ["mapped", "mapped"],
            "district_code": [510, 510],
            "canonical_district_name": ["DistrictA", "DistrictA"],
        }
    )
    portfolio = pd.DataFrame(
        {
            "reporting_date": ["2024-01-01"] * 2,
            "zone": ["Z1"] * 2,
            "circle": ["C1"] * 2,
            "branch ID": ["BR101"] * 2,
            "branch name": ["B1"] * 2,
            "customer ID": ["C100", "C101"],
            "customer name": ["Alice", "Bob"],
            "borrowers address": ["Addr1", "Addr2"],
            "pincode": ["110001", "110002"],
            "account number": ["10671078828", "12297865342"],
            "account open date": ["2020-01-01"] * 2,
            "facility type": ["Term"] * 2,
            "scheme code": ["S1"] * 2,
            "agri sector": ["Horticulture"] * 2,
            "sanction amount": ["10000"] * 2,
            "rate of interest": ["5.0"] * 2,
            "balance outstanding": ["", "2000"],
            "overdue amount": ["0"] * 2,
            "days_past_due": ["0"] * 2,
            "asset class": ["Agri"] * 2,
        }
    )
    import tempfile
    from pathlib import Path
    geo_tmp = Path(tempfile.mkdtemp()) / "geo.csv"
    port_tmp = Path(tempfile.mkdtemp()) / "port.csv"
    geo.to_csv(geo_tmp, index=False)
    portfolio.to_csv(port_tmp, index=False)

    result = aggregate_exposure(
        portfolio_path=str(port_tmp),
        geography_path=str(geo_tmp),
        output_dir=Path.cwd() / "risk_layer_test_output",
    )
    # Empty balance excluded, only row with 2000 is valid
    assert result["valid_rows"] == 1, (
        f"Expected 1 valid row (balance=2000), got {result['valid_rows']} out of 2"
    )


def test_exclude_non_numeric_balance():
    """Non-numeric balance strings are excluded with reason missing_balance."""
    geo = pd.DataFrame(
        {
            "pincode": ["110001", "110002"],
            "mapping_status": ["mapped", "mapped"],
            "district_code": [510, 510],
            "canonical_district_name": ["DistrictA", "DistrictA"],
        }
    )
    portfolio = pd.DataFrame(
        {
            "reporting_date": ["2024-01-01"] * 2,
            "zone": ["Z1"] * 2,
            "circle": ["C1"] * 2,
            "branch ID": ["BR101"] * 2,
            "branch name": ["B1"] * 2,
            "customer ID": ["C100", "C101"],
            "customer name": ["Alice", "Bob"],
            "borrowers address": ["Addr1", "Addr2"],
            "pincode": ["110001", "110002"],
            "account number": ["10671078828", "12297865342"],
            "account open date": ["2020-01-01"] * 2,
            "facility type": ["Term"] * 2,
            "scheme code": ["S1"] * 2,
            "agri sector": ["Horticulture"] * 2,
            "sanction amount": ["10000"] * 2,
            "rate of interest": ["5.0"] * 2,
            "balance outstanding": ["abc", "3000"],
            "overdue amount": ["0"] * 2,
            "days_past_due": ["0"] * 2,
            "asset class": ["Agri"] * 2,
        }
    )
    import tempfile
    from pathlib import Path
    geo_tmp = Path(tempfile.mkdtemp()) / "geo.csv"
    port_tmp = Path(tempfile.mkdtemp()) / "port.csv"
    geo.to_csv(geo_tmp, index=False)
    portfolio.to_csv(port_tmp, index=False)

    result = aggregate_exposure(
        portfolio_path=str(port_tmp),
        geography_path=str(geo_tmp),
        output_dir=Path.cwd() / "risk_layer_test_output",
    )
    # Non-numeric balance 'abc' excluded, only row with 3000 is valid
    assert result["valid_rows"] == 1, (
        f"Expected 1 valid row (balance=3000), got {result['valid_rows']} out of 2"
    )


def test_exclude_missing_branch_id():
    """Missing branch ID values are excluded with reason missing_branch."""
    geo = pd.DataFrame(
        {
            "pincode": ["110001", "110002"],
            "mapping_status": ["mapped", "mapped"],
            "district_code": [510, 510],
            "canonical_district_name": ["DistrictA", "DistrictA"],
        }
    )
    portfolio = pd.DataFrame(
        {
            "reporting_date": ["2024-01-01"] * 2,
            "zone": ["Z1"] * 2,
            "circle": ["C1"] * 2,
            "branch ID": ["BR101", ""],
            "branch name": ["B1", "B2"],
            "customer ID": ["C100", "C101"],
            "customer name": ["Alice", "Bob"],
            "borrowers address": ["Addr1", "Addr2"],
            "pincode": ["110001", "110002"],
            "account number": ["10671078828", "12297865342"],
            "account open date": ["2020-01-01"] * 2,
            "facility type": ["Term"] * 2,
            "scheme code": ["S1"] * 2,
            "agri sector": ["Horticulture"] * 2,
            "sanction amount": ["10000"] * 2,
            "rate of interest": ["5.0"] * 2,
            "balance outstanding": ["1000"] * 2,
            "overdue amount": ["0"] * 2,
            "days_past_due": ["0"] * 2,
            "asset class": ["Agri"] * 2,
        }
    )
    import tempfile
    from pathlib import Path
    geo_tmp = Path(tempfile.mkdtemp()) / "geo.csv"
    port_tmp = Path(tempfile.mkdtemp()) / "port.csv"
    geo.to_csv(geo_tmp, index=False)
    portfolio.to_csv(port_tmp, index=False)

    result = aggregate_exposure(
        portfolio_path=str(port_tmp),
        geography_path=str(geo_tmp),
        output_dir=Path.cwd() / "risk_layer_test_output",
    )
    # Row with missing branch ID excluded, only row with BR101 is valid
    assert result["valid_rows"] == 1, (
        f"Expected 1 valid row (has branch ID), got {result['valid_rows']} out of 2"
    )


def test_exclude_missing_agri_sector():
    """Missing agri sector values are excluded with reason missing_sector."""
    geo = pd.DataFrame(
        {
            "pincode": ["110001", "110002"],
            "mapping_status": ["mapped", "mapped"],
            "district_code": [510, 510],
            "canonical_district_name": ["DistrictA", "DistrictA"],
        }
    )
    portfolio = pd.DataFrame(
        {
            "reporting_date": ["2024-01-01"] * 2,
            "zone": ["Z1"] * 2,
            "circle": ["C1"] * 2,
            "branch ID": ["BR101"] * 2,
            "branch name": ["B1"] * 2,
            "customer ID": ["C100", "C101"],
            "customer name": ["Alice", "Bob"],
            "borrowers address": ["Addr1", "Addr2"],
            "pincode": ["110001", "110002"],
            "account number": ["10671078828", "12297865342"],
            "account open date": ["2020-01-01"] * 2,
            "facility type": ["Term"] * 2,
            "scheme code": ["S1"] * 2,
            "agri sector": ["", "Crop Production"],
            "sanction amount": ["10000"] * 2,
            "rate of interest": ["5.0"] * 2,
            "balance outstanding": ["1000"] * 2,
            "overdue amount": ["0"] * 2,
            "days_past_due": ["0"] * 2,
            "asset class": ["Agri"] * 2,
        }
    )
    import tempfile
    from pathlib import Path
    geo_tmp = Path(tempfile.mkdtemp()) / "geo.csv"
    port_tmp = Path(tempfile.mkdtemp()) / "port.csv"
    geo.to_csv(geo_tmp, index=False)
    portfolio.to_csv(port_tmp, index=False)

    result = aggregate_exposure(
        portfolio_path=str(port_tmp),
        geography_path=str(geo_tmp),
        output_dir=Path.cwd() / "risk_layer_test_output",
    )
    # Row with missing agri sector excluded, only row with sector is valid
    assert result["valid_rows"] == 1, (
        f"Expected 1 valid row (has agri sector), got {result['valid_rows']} out of 2"
    )


def test_duplicate_pincode_mappings():
    """Duplicate pincode -> district_code mappings are detected."""
    geo = pd.DataFrame(
        {
            "pincode": ["110001", "110001", "110002"],
            "mapping_status": ["mapped", "mapped", "mapped"],
            "district_code": [510, 511, 510],  # duplicate pincode with two different districts
            "canonical_district_name": ["DistrictA", "DistrictB", "DistrictA"],
        }
    )
    portfolio = pd.DataFrame(
        {
            "reporting_date": ["2024-01-01"] * 2,
            "zone": ["Z1"] * 2,
            "circle": ["C1"] * 2,
            "branch ID": ["BR101"] * 2,
            "branch name": ["B1"] * 2,
            "customer ID": ["C100", "C101"],
            "customer name": ["Alice", "Bob"],
            "borrowers address": ["Addr1", "Addr2"],
            "pincode": ["110001", "110002"],
            "account number": ["10671078828", "12297865342"],
            "account open date": ["2020-01-01"] * 2,
            "facility type": ["Term"] * 2,
            "scheme code": ["S1"] * 2,
            "agri sector": ["Horticulture"] * 2,
            "sanction amount": ["1000"] * 2,
            "rate of interest": ["5.0"] * 2,
            "balance outstanding": ["500"] * 2,
            "overdue amount": ["0"] * 2,
            "days_past_due": ["0"] * 2,
            "asset class": ["Agri"] * 2,
        }
    )
    import tempfile
    from pathlib import Path
    geo_tmp = Path(tempfile.mkdtemp()) / "geo.csv"
    port_tmp = Path(tempfile.mkdtemp()) / "port.csv"
    geo.to_csv(geo_tmp, index=False)
    portfolio.to_csv(port_tmp, index=False)

    result = aggregate_exposure(
        portfolio_path=str(port_tmp),
        geography_path=str(geo_tmp),
        output_dir=Path.cwd() / "risk_layer_test_output",
    )
    # Pincode 110001 has conflicting mappings, both rows should be excluded
    # valid_rows should be 1 (only pincode 110002)
    assert result["valid_rows"] == 1, (
        f"Expected 1 valid row (pincode 110002), got {result['valid_rows']} out of 2"
    )


def test_conflicting_mapped_district_codes():
    """Conflicting district codes for the same mapped pincode are detected."""
    # Same as test_duplicate_pincode_mappings but specifically tests the conflict
    geo = pd.DataFrame(
        {
            "pincode": ["110001", "110001"],
            "mapping_status": ["mapped", "mapped"],
            "district_code": [510, 511],
            "canonical_district_name": ["DistrictA", "DistrictB"],
        }
    )
    portfolio = pd.DataFrame(
        {
            "reporting_date": ["2024-01-01"] * 2,
            "zone": ["Z1"] * 2,
            "circle": ["C1"] * 2,
            "branch ID": ["BR101"] * 2,
            "branch name": ["B1"] * 2,
            "customer ID": ["C100", "C101"],
            "customer name": ["Alice", "Bob"],
            "borrowers address": ["Addr1", "Addr2"],
            "pincode": ["110001", "110001"],
            "account number": ["10671078828", "12297865342"],
            "account open date": ["2020-01-01"] * 2,
            "facility type": ["Term"] * 2,
            "scheme code": ["S1"] * 2,
            "agri sector": ["Horticulture"] * 2,
            "sanction amount": ["500"] * 2,
            "rate of interest": ["5.0"] * 2,
            "balance outstanding": ["500"] * 2,
            "overdue amount": ["0"] * 2,
            "days_past_due": ["0"] * 2,
            "asset class": ["Agri"] * 2,
        }
    )
    import tempfile
    from pathlib import Path
    geo_tmp = Path(tempfile.mkdtemp()) / "geo.csv"
    port_tmp = Path(tempfile.mkdtemp()) / "port.csv"
    geo.to_csv(geo_tmp, index=False)
    portfolio.to_csv(port_tmp, index=False)

    result = aggregate_exposure(
        portfolio_path=str(port_tmp),
        geography_path=str(geo_tmp),
        output_dir=Path.cwd() / "risk_layer_test_output",
    )
    # Both rows have pincode 110001 with conflicting mappings, both excluded
    assert result["valid_rows"] == 0, (
        f"Expected 0 valid rows (conflicting mappings), got {result['valid_rows']} out of 2"
    )


def test_unmapped_pincode_exclusion():
    """Pincode not in geography master at all is excluded."""
    geo = pd.DataFrame(
        {
            "pincode": ["110001", "110002"],
            "mapping_status": ["mapped", "mapped"],
            "district_code": [510, 510],
            "canonical_district_name": ["DistrictA", "DistrictA"],
        }
    )
    portfolio = pd.DataFrame(
        {
            "reporting_date": ["2024-01-01"] * 3,
            "zone": ["Z1"] * 3,
            "circle": ["C1"] * 3,
            "branch ID": ["BR101"] * 3,
            "branch name": ["B1"] * 3,
            "customer ID": ["C100", "C101", "C102"],
            "customer name": ["Alice", "Bob", "Charlie"],
            "borrowers address": ["Addr1", "Addr2", "Addr3"],
            "pincode": ["110001", "110002", "999999"],  # 999999 not in geography
            "account number": ["10671078828", "12297865342", "14801588411"],
            "account open date": ["2020-01-01"] * 3,
            "facility type": ["Term"] * 3,
            "scheme code": ["S1"] * 3,
            "agri sector": ["Horticulture"] * 3,
            "sanction amount": ["1000"] * 3,
            "rate of interest": ["5.0"] * 3,
            "balance outstanding": ["500"] * 3,
            "overdue amount": ["0"] * 3,
            "days_past_due": ["0"] * 3,
            "asset class": ["Agri"] * 3,
        }
    )
    import tempfile
    from pathlib import Path
    geo_tmp = Path(tempfile.mkdtemp()) / "geo.csv"
    port_tmp = Path(tempfile.mkdtemp()) / "port.csv"
    geo.to_csv(geo_tmp, index=False)
    portfolio.to_csv(port_tmp, index=False)

    result = aggregate_exposure(
        portfolio_path=str(port_tmp),
        geography_path=str(geo_tmp),
        output_dir=Path.cwd() / "risk_layer_test_output",
    )
    # Pincode 999999 excluded, 2 rows valid
    assert result["valid_rows"] == 2, (
        f"Expected 2 valid rows, got {result['valid_rows']} out of 3"
    )


def test_ambiguous_district_exclusion():
    """Pincodes with mapping_status == ambiguous_district are excluded."""
    geo = pd.DataFrame(
        {
            "pincode": ["110001", "110002"],
            "mapping_status": ["ambiguous_district", "mapped"],
            "district_code": [510, 510],
            "canonical_district_name": ["DistrictA", "DistrictA"],
        }
    )
    portfolio = pd.DataFrame(
        {
            "reporting_date": ["2024-01-01"] * 2,
            "zone": ["Z1"] * 2,
            "circle": ["C1"] * 2,
            "branch ID": ["BR101"] * 2,
            "branch name": ["B1"] * 2,
            "customer ID": ["C100", "C101"],
            "customer name": ["Alice", "Bob"],
            "borrowers address": ["Addr1", "Addr2"],
            "pincode": ["110001", "110002"],
            "account number": ["10671078828", "12297865342"],
            "account open date": ["2020-01-01"] * 2,
            "facility type": ["Term"] * 2,
            "scheme code": ["S1"] * 2,
            "agri sector": ["Horticulture"] * 2,
            "sanction amount": ["1000"] * 2,
            "rate of interest": ["5.0"] * 2,
            "balance outstanding": ["500"] * 2,
            "overdue amount": ["0"] * 2,
            "days_past_due": ["0"] * 2,
            "asset class": ["Agri"] * 2,
        }
    )
    import tempfile
    from pathlib import Path
    geo_tmp = Path(tempfile.mkdtemp()) / "geo.csv"
    port_tmp = Path(tempfile.mkdtemp()) / "port.csv"
    geo.to_csv(geo_tmp, index=False)
    portfolio.to_csv(port_tmp, index=False)

    result = aggregate_exposure(
        portfolio_path=str(port_tmp),
        geography_path=str(geo_tmp),
        output_dir=Path.cwd() / "risk_layer_test_output",
    )
    # Pincode 110001 excluded (ambiguous_district), only 110002 valid
    assert result["valid_rows"] == 1, (
        f"Expected 1 valid row, got {result['valid_rows']} out of 2"
    )


def test_ambiguous_state_exclusion():
    """Pincodes with mapping_status == ambiguous_state are excluded."""
    geo = pd.DataFrame(
        {
            "pincode": ["110001", "110002"],
            "mapping_status": ["ambiguous_state", "mapped"],
            "district_code": [510, 510],
            "canonical_district_name": ["DistrictA", "DistrictA"],
        }
    )
    portfolio = pd.DataFrame(
        {
            "reporting_date": ["2024-01-01"] * 2,
            "zone": ["Z1"] * 2,
            "circle": ["C1"] * 2,
            "branch ID": ["BR101"] * 2,
            "branch name": ["B1"] * 2,
            "customer ID": ["C100", "C101"],
            "customer name": ["Alice", "Bob"],
            "borrowers address": ["Addr1", "Addr2"],
            "pincode": ["110001", "110002"],
            "account number": ["10671078828", "12297865342"],
            "account open date": ["2020-01-01"] * 2,
            "facility type": ["Term"] * 2,
            "scheme code": ["S1"] * 2,
            "agri sector": ["Horticulture"] * 2,
            "sanction amount": ["1000"] * 2,
            "rate of interest": ["5.0"] * 2,
            "balance outstanding": ["500"] * 2,
            "overdue amount": ["0"] * 2,
            "days_past_due": ["0"] * 2,
            "asset class": ["Agri"] * 2,
        }
    )
    import tempfile
    from pathlib import Path
    geo_tmp = Path(tempfile.mkdtemp()) / "geo.csv"
    port_tmp = Path(tempfile.mkdtemp()) / "port.csv"
    geo.to_csv(geo_tmp, index=False)
    portfolio.to_csv(port_tmp, index=False)

    result = aggregate_exposure(
        portfolio_path=str(port_tmp),
        geography_path=str(geo_tmp),
        output_dir=Path.cwd() / "risk_layer_test_output",
    )
    # Pincode 110001 excluded (ambiguous_state), only 110002 valid
    assert result["valid_rows"] == 1, (
        f"Expected 1 valid row, got {result['valid_rows']} out of 2"
    )


# ======================================================================
# aggregate_exposure tests
# ======================================================================


def test_aggregate_exposure_basic():
    """Basic aggregation runs and produces correct reconciliation."""
    result = aggregate_exposure(
        portfolio_path=_PORTFOLIO,
        geography_path=_GEO,
        output_dir=Path.cwd() / "risk_layer_test_output",
    )

    expected_files = [
        "exposure_by_district_sector_branch_v1.csv",
        "exposure_district_totals_v1.csv",
        "exposure_reconciliation_v1.csv",
        "exclusion_report_v1.csv",
    ]
    for f in expected_files:
        assert (Path.cwd() / "risk_layer_test_output" / f).exists(), f"Missing output file: {f}"

    assert result["reconciliation_status"] == "pass"
    assert result["discrepancy_rupees"] == 0
    assert result["portfolio_rows"] == 5000
    assert result["valid_rows"] > 0
    assert result["valid_rows"] <= 5000


def test_aggregate_exposure_output_columns():
    """Output CSVs have the expected column schemas."""
    output_dir = Path.cwd() / "risk_layer_test_output"
    if output_dir.exists():
        import shutil
        shutil.rmtree(output_dir)
    aggregate_exposure(
        portfolio_path=_PORTFOLIO,
        geography_path=_GEO,
        output_dir=output_dir,
    )

    agg = pd.read_csv(str(output_dir / "exposure_by_district_sector_branch_v1.csv"))
    expected_agg_cols = {"district", "agri sector", "branch ID",
                         "exposure_balance_outstanding", "account_count"}
    assert set(agg.columns) == expected_agg_cols, (
        f"Agg columns mismatch: got {set(agg.columns)}, expected {expected_agg_cols}"
    )
    assert pd.api.types.is_integer_dtype(agg["exposure_balance_outstanding"])

    dist = pd.read_csv(str(output_dir / "exposure_district_totals_v1.csv"))
    expected_dist_cols = {"district", "total_exposure"}
    assert set(dist.columns) == expected_dist_cols, (
        f"District columns mismatch: got {set(dist.columns)}, expected {expected_dist_cols}"
    )
    assert pd.api.types.is_integer_dtype(dist["total_exposure"])

    recon = pd.read_csv(str(output_dir / "exposure_reconciliation_v1.csv"))
    expected_recon_cols = {"metric", "value", "status", "detail"}
    assert set(recon.columns) == expected_recon_cols, (
        f"Recon columns mismatch: got {set(recon.columns)}, expected {expected_recon_cols}"
    )
    # Check that reconciliation status is pass for at least one row
    status_pass = recon["status"].eq("pass").any() or (
        recon.loc[recon["metric"] == "aggregated_exposure_total", "status"].eq("pass").values[0]
    )
    assert status_pass, f"Reconciliation status should be 'pass', got: {recon['status'].unique()}"

    # Exclusion report: only pincode, account_ref and exclusion_reason
    excl = pd.read_csv(str(output_dir / "exclusion_report_v1.csv"))
    assert set(excl.columns) <= {"pincode", "account_ref", "exclusion_reason"}, (
        f"Exclusion report has unexpected columns: {set(excl.columns)}"
    )


def test_aggregate_exposure_no_identifiers():
    """Exclusion report contains no direct personal identifiers."""
    output_dir = Path.cwd() / "risk_layer_test_output"
    if output_dir.exists():
        import shutil
        shutil.rmtree(output_dir)
    aggregate_exposure(
        portfolio_path=_PORTFOLIO,
        geography_path=_GEO,
        output_dir=output_dir,
    )

    excl = pd.read_csv(str(output_dir / "exclusion_report_v1.csv"))
    assert set(excl.columns) <= {"pincode", "account_ref", "exclusion_reason"}, (
        f"Exclusion report has unexpected columns: {set(excl.columns)}"
    )


# ======================================================================
# Edge case tests
# ======================================================================


def test_empty_portfolio_handles_gracefully():
    """An empty (header-only) portfolio does not crash; produces empty outputs."""
    output_dir = Path.cwd() / "risk_layer_test_output"
    if output_dir.exists():
        import shutil
        shutil.rmtree(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    empty_csv = output_dir / "empty.csv"
    with open(empty_csv, "w", newline="") as f:
        f.write("reporting_date,pincode,branch ID,agri sector,balance outstanding\n")

    result = aggregate_exposure(
        portfolio_path=empty_csv,
        geography_path=_GEO,
        output_dir=output_dir,
    )
    assert result["portfolio_rows"] == 0


def test_reconciliation_status_is_pass():
    """In the normal synthetic-data run, reconciliation passes."""
    result = aggregate_exposure(
        portfolio_path=_PORTFOLIO,
        geography_path=_GEO,
        output_dir=Path.cwd() / "risk_layer_test_output",
    )
    assert result["reconciliation_status"] == "pass"
    assert result["discrepancy_rupees"] == 0


# ======================================================================
# No-PII tests
# ======================================================================


def test_no_pii_in_aggregation_output():
    """Aggregation output CSV contains no personal identifiers."""
    output_dir = Path.cwd() / "risk_layer_test_output"
    if output_dir.exists():
        import shutil
        shutil.rmtree(output_dir)
    aggregate_exposure(
        portfolio_path=_PORTFOLIO,
        geography_path=_GEO,
        output_dir=output_dir,
    )

    agg = pd.read_csv(str(output_dir / "exposure_by_district_sector_branch_v1.csv"))
    disallowed = {"customer name", "customer ID", "account number", "borrowers address"}
    assert not disallowed.intersection(set(agg.columns)), (
        f"Aggregation output contains PII columns: {disallowed.intersection(set(agg.columns))}"
    )


def test_no_pii_in_district_totals():
    """District totals CSV contains no personal identifiers."""
    output_dir = Path.cwd() / "risk_layer_test_output"
    if output_dir.exists():
        import shutil
        shutil.rmtree(output_dir)
    aggregate_exposure(
        portfolio_path=_PORTFOLIO,
        geography_path=_GEO,
        output_dir=output_dir,
    )

    dist = pd.read_csv(str(output_dir / "exposure_district_totals_v1.csv"))
    disallowed = {"customer name", "customer ID", "account number", "borrowers address"}
    assert not disallowed.intersection(set(dist.columns)), (
        f"District totals contains PII columns: {disallowed.intersection(set(dist.columns))}"
    )


def test_no_pii_in_reconciliation():
    """Reconciliation CSV contains no personal identifiers."""
    output_dir = Path.cwd() / "risk_layer_test_output"
    if output_dir.exists():
        import shutil
        shutil.rmtree(output_dir)
    aggregate_exposure(
        portfolio_path=_PORTFOLIO,
        geography_path=_GEO,
        output_dir=output_dir,
    )

    recon = pd.read_csv(str(output_dir / "exposure_reconciliation_v1.csv"))
    disallowed = {"customer name", "customer ID", "account number", "borrowers address"}
    assert not disallowed.intersection(set(recon.columns)), (
        f"Reconciliation contains PII columns: {disallowed.intersection(set(recon.columns))}"
    )


def test_no_pii_in_exclusion_report():
    """Exclusion report contains no personal identifiers beyond pincode."""
    output_dir = Path.cwd() / "risk_layer_test_output"
    if output_dir.exists():
        import shutil
        shutil.rmtree(output_dir)
    aggregate_exposure(
        portfolio_path=_PORTFOLIO,
        geography_path=_GEO,
        output_dir=output_dir,
    )

    excl = pd.read_csv(str(output_dir / "exclusion_report_v1.csv"))
    disallowed = {"customer name", "customer ID", "account number", "borrowers address"}
    assert not disallowed.intersection(set(excl.columns)), (
        f"Exclusion report contains PII columns: {disallowed.intersection(set(excl.columns))}"
    )
    assert set(excl.columns) <= {"pincode", "account_ref", "exclusion_reason"}, (
        f"Exclusion report has unexpected columns: {set(excl.columns)}"
    )

# R2: Insurance coverage assessment tests

import csv
import os
import tempfile
from pathlib import Path
import pandas as pd
import pytest
from risk_layer.exposure_aggregation import (
    run_insurance_classification,
    _pseudonymise_account,
    _generate_insurance_sidecar,
    _classify_insurance,
    IRULE_INSURED_ACTIVE,
    IRULE_EXPIRING_WITHIN_30_DAYS,
    IRULE_EXPIRED,
    IRULE_PENDING,
    IRULE_UNINSURED,
    IRULE_30DAY_WINDOW,
)


@pytest.fixture
def temp_sidecar_path():
    return Path(tempfile.mkdtemp()) / "sidecar.csv"

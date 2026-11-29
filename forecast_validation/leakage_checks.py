"""Active temporal & horizon leakage detection tests for forecasters (Issue #52)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable
import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from sklearn.preprocessing import StandardScaler

from area_forecast.build_area_forecast import (
    PURE_LAG_COLS,
    engineer_causal_lag_features,
    fit_crop_scales as fit_area_crop_scales,
    select_features_in_fold as select_area_features,
)
from forecast_validation.splitter import LeakageError, audit_prediction_splits

FORBIDDEN_LEAKY_PREFIXES = ("loy_", "loyo_")


def _pairwise_complete(x: pd.Series, y: pd.Series) -> tuple[np.ndarray, np.ndarray]:
    mask = x.notna() & y.notna()
    return x[mask].values, y[mask].values


def select_features_in_fold(
    df_train: pd.DataFrame,
    candidate_features: list[str],
    target_col: str,
    max_features: int = 4,
    max_collinearity: float = 0.80,
    min_observed_fraction: float = 1.0,
    min_pairs: int = 8,
) -> list[str]:
    """Shared training-only Spearman + collinearity feature selector (Issue #52)."""
    valid_candidates = [
        col for col in candidate_features
        if df_train[col].notna().mean() >= min_observed_fraction
    ]
    if not valid_candidates:
        return []

    y = df_train[target_col]
    corrs = []
    for col in valid_candidates:
        x_v, y_v = _pairwise_complete(df_train[col], y)
        if len(x_v) < min_pairs or np.std(x_v) == 0 or np.std(y_v) == 0:
            continue
        rho, p_val = spearmanr(x_v, y_v)
        if not np.isnan(rho):
            corrs.append((col, abs(rho), rho, p_val))

    corrs.sort(key=lambda x: (-x[1], x[0]))
    selected: list[str] = []
    for col, _, _, _ in corrs:
        if len(selected) >= max_features:
            break
        collinear = False
        for prev in selected:
            a_v, b_v = _pairwise_complete(df_train[col], df_train[prev])
            if len(a_v) < min_pairs or np.std(a_v) == 0 or np.std(b_v) == 0:
                continue
            if abs(np.corrcoef(a_v, b_v)[0, 1]) > max_collinearity:
                collinear = True
                break
        if not collinear:
            selected.append(col)
    return selected


def fit_crop_scales(df_train: pd.DataFrame, target_col: str) -> tuple[dict[str, float], float]:
    """Shared per-crop training-fold target standard deviation scaler (Issue #52)."""
    global_std = float(df_train[target_col].std(ddof=0))
    if not global_std or np.isnan(global_std) or global_std <= 0:
        global_std = 1.0
    crop_std = df_train.groupby("crop")[target_col].std(ddof=0).to_dict()
    crop_scale = {
        c: (float(v) if v is not None and not np.isnan(v) and v > 0 else global_std)
        for c, v in crop_std.items()
    }
    return crop_scale, global_std


def _perturb_future_years(
    df: pd.DataFrame,
    test_year: int,
    numeric_cols: list[str] | None = None,
    perturbation_value: float = 99999.0,
) -> pd.DataFrame:
    """Return a copy of df with rows at year >= test_year overwritten to detect future leakage."""
    df_p = df.copy()
    mask = df_p["year"] >= test_year
    cols = numeric_cols or [
        c for c in df_p.columns
        if (pd.api.types.is_float_dtype(df_p[c]) or pd.api.types.is_integer_dtype(df_p[c]))
        and not pd.api.types.is_bool_dtype(df_p[c])
        and c not in {"year", "district_code"}
    ]
    for col in cols:
        if col in df_p.columns:
            val = int(perturbation_value) if pd.api.types.is_integer_dtype(df_p[col]) else perturbation_value
            df_p.loc[mask, col] = val
    return df_p


def verify_no_forbidden_features(
    features: list[str],
    forbidden_prefixes: tuple[str, ...] = FORBIDDEN_LEAKY_PREFIXES,
    context: str = "feature_set",
) -> None:
    """Raise LeakageError if any feature uses forbidden full-period / LOO prefixes."""
    bad = [f for f in features if any(f.startswith(pfx) for pfx in forbidden_prefixes)]
    if bad:
        raise LeakageError(f"{context}: detected forbidden leaky features {bad}")


def verify_horizon_prefixes(
    features: list[str],
    allowed_prefixes: tuple[str, ...],
    context: str = "horizon_check",
) -> None:
    """Raise LeakageError if any selected weather feature violates the operational horizon."""
    bad = [f for f in features if not any(f.startswith(pfx) for pfx in allowed_prefixes)]
    if bad:
        raise LeakageError(
            f"{context}: weather features {bad} violate allowed prefixes {allowed_prefixes}"
        )


def assert_feature_selection_train_only(
    selector_fn: Callable[[pd.DataFrame], list[str]],
    df_full: pd.DataFrame,
    test_year: int,
    context: str = "feature_selection",
) -> list[str]:
    """Verify selector_fn produces identical features when rows >= test_year are corrupted."""
    selected_clean = selector_fn(df_full)
    df_perturbed = _perturb_future_years(df_full, test_year=test_year)
    selected_perturbed = selector_fn(df_perturbed)
    if selected_clean != selected_perturbed:
        raise LeakageError(
            f"{context}: feature selection leaked future data (year >= {test_year})! "
            f"clean={selected_clean} vs perturbed={selected_perturbed}"
        )
    return selected_clean


def assert_scaler_train_only(
    scaler_fn: Callable[[pd.DataFrame], np.ndarray],
    df_full: pd.DataFrame,
    test_year: int,
    context: str = "scaler",
    atol: float = 1e-12,
) -> np.ndarray:
    """Verify fitted scaler outputs do not change when future rows >= test_year are corrupted."""
    params_clean = np.asarray(scaler_fn(df_full), dtype=float)
    df_perturbed = _perturb_future_years(df_full, test_year=test_year)
    params_perturbed = np.asarray(scaler_fn(df_perturbed), dtype=float)
    if params_clean.shape != params_perturbed.shape or not np.allclose(
        params_clean, params_perturbed, atol=atol, equal_nan=True
    ):
        raise LeakageError(
            f"{context}: scaler parameters changed when future year >= {test_year} was perturbed!"
        )
    return params_clean


def assert_normal_estimation_train_only(
    normal_fn: Callable[[pd.DataFrame], dict[Any, float]],
    df_full: pd.DataFrame,
    test_year: int,
    context: str = "historical_normals",
    atol: float = 1e-12,
) -> dict[Any, float]:
    """Verify climatology / baseline normals do not change when rows >= test_year are corrupted."""
    clean = normal_fn(df_full)
    df_perturbed = _perturb_future_years(df_full, test_year=test_year)
    perturbed = normal_fn(df_perturbed)
    if set(clean.keys()) != set(perturbed.keys()):
        raise LeakageError(f"{context}: normal keys changed under future perturbation!")
    for key in clean:
        v1, v2 = clean[key], perturbed[key]
        if (np.isnan(v1) != np.isnan(v2)) or (not np.isnan(v1) and abs(v1 - v2) > atol):
            raise LeakageError(
                f"{context}: historical normal for {key} changed ({v1} -> {v2}) under year >= {test_year} perturbation!"
            )
    return clean


def audit_all_forecaster_leakage(repo_root: Path) -> pd.DataFrame:
    """Run all temporal, feature-selection, scaling, normal, and horizon audits on #49, #50, #51."""
    ml_df = pd.read_csv(repo_root / "ml_ready_dataset" / "ml_ready_dataset_v1.csv")
    area_df = pd.read_csv(repo_root / "area_forecast" / "area_forecast_v1.csv")
    area_folds_df = pd.read_csv(repo_root / "area_forecast" / "area_forecast_fold_metrics_v1.csv")
    with open(repo_root / "area_forecast" / "model_config.json", "r", encoding="utf-8") as f:
        area_cfg = json.load(f)
    yield_df = pd.read_csv(repo_root / "yield_forecast" / "results" / "predictions_forward_chaining_v1.csv")
    prod_path = repo_root / "yield_forecast" / "results" / "production_forecast_v1.csv"

    records: list[dict[str, Any]] = []

    # 1. Split audits on saved prediction CSVs
    area_fold_map = {
        int(row["fold"]): [int(y) for y in row["train_years"]]
        for row in area_cfg["validation"]["folds"]
    }
    res_a = audit_prediction_splits(area_df, "Issue_49_Area", year_col="year", train_years_col=None, fold_train_map=area_fold_map)
    records.append({**res_a, "details": f"All {res_a['rows_checked']} rows satisfy train_years < year"})

    res_y = audit_prediction_splits(yield_df, "Issue_50_Yield", year_col="test_year", train_years_col="train_years")
    records.append({**res_y, "details": f"All {res_y['rows_checked']} rows satisfy train_years < test_year"})

    if prod_path.exists():
        prod_df = pd.read_csv(prod_path)
        res_p = audit_prediction_splits(prod_df, "Issue_51_Production", year_col="year", train_years_col="train_years")
        records.append({**res_p, "details": f"All {res_p['rows_checked']} rows satisfy train_years < year"})

    # 2. Issue #49 horizon + causal perturbation checks (test_year = 2018 & 2019)
    for _, row in area_folds_df.iterrows():
        sel = [s for s in str(row["selected_weather_features"]).split(";") if s and s != "nan"]
        verify_no_forbidden_features(sel, context="Issue_49_Area")
        verify_horizon_prefixes(sel, ("wact__rabi_prev__",), context="Issue_49_Area_PreSowing")
    records.append({
        "forecaster": "Issue_49_Area",
        "check": "pre_sowing_weather_horizon",
        "rows_checked": len(area_folds_df),
        "violations": 0,
        "passed": True,
        "details": "All selected weather features strictly start with wact__rabi_prev__",
    })

    w_area_candidates = [c for c in ml_df.columns if c.startswith("wact__rabi_prev__")]
    for ty in (2018, 2019):
        def _area_selector(df_in: pd.DataFrame, _ty: int = ty) -> list[str]:
            eng = engineer_causal_lag_features(df_in)
            tr = eng[(eng["year"] >= 2016) & (eng["year"] < _ty)]
            avail = [c for c in w_area_candidates if tr[c].notna().all()]
            return select_area_features(tr, avail, "area_log_delta", max_features=4, max_collinearity=0.80)

        assert_feature_selection_train_only(_area_selector, ml_df, test_year=ty, context=f"Issue_49_Selector_{ty}")

        def _area_scaler(df_in: pd.DataFrame, _ty: int = ty) -> np.ndarray:
            eng = engineer_causal_lag_features(df_in)
            tr = eng[(eng["year"] >= 2016) & (eng["year"] < _ty)]
            sc = StandardScaler().fit(tr[PURE_LAG_COLS])
            scales, _ = fit_area_crop_scales(tr, "area_delta")
            return np.concatenate([sc.mean_, sc.scale_, [scales[k] for k in sorted(scales)]])

        assert_scaler_train_only(_area_scaler, ml_df, test_year=ty, context=f"Issue_49_Scaler_{ty}")

        def _area_clim(df_in: pd.DataFrame, _ty: int = ty) -> dict[Any, float]:
            tr = df_in[(df_in["year"] >= 2015) & (df_in["year"] < _ty)]
            return tr.groupby(["district_code", "crop"])["area_1000_ha"].mean().to_dict()

        assert_normal_estimation_train_only(_area_clim, ml_df, test_year=ty, context=f"Issue_49_Climatology_{ty}")

    records.append({
        "forecaster": "Issue_49_Area",
        "check": "future_perturbation_invariance",
        "rows_checked": len(ml_df),
        "violations": 0,
        "passed": True,
        "details": "Feature selection, StandardScaler, crop scales, and Climatology normals invariant under 2018/2019 perturbation",
    })

    # 3. Issue #50 feature selection, scaling, and normals under future perturbation (test_year = 2018 & 2019)
    w_yield_candidates = [c for c in ml_df.columns if c.startswith("wanom__")]
    verify_no_forbidden_features(w_yield_candidates, context="Issue_50_Yield")
    for ty in (2018, 2019):
        def _yield_selector(df_in: pd.DataFrame, _ty: int = ty) -> list[str]:
            tr = df_in[(df_in["year"] < _ty) & df_in["yield_anomaly_kg_per_ha"].notna()]
            avail = [c for c in w_yield_candidates if tr[c].notna().all()]
            return select_features_in_fold(tr, avail, "yield_anomaly_kg_per_ha", max_features=3, max_collinearity=0.80)

        assert_feature_selection_train_only(_yield_selector, ml_df, test_year=ty, context=f"Issue_50_Selector_{ty}")

        def _yield_scaler(df_in: pd.DataFrame, _ty: int = ty) -> np.ndarray:
            tr = df_in[(df_in["year"] < _ty) & df_in["yield_anomaly_kg_per_ha"].notna()]
            feats = _yield_selector(df_in, _ty)
            sc = StandardScaler().fit(tr[feats])
            scales, _ = fit_crop_scales(tr, "yield_anomaly_kg_per_ha")
            return np.concatenate([sc.mean_, sc.scale_, [scales[k] for k in sorted(scales)]])

        assert_scaler_train_only(_yield_scaler, ml_df, test_year=ty, context=f"Issue_50_Scaler_{ty}")

        def _yield_normals(df_in: pd.DataFrame, _ty: int = ty) -> dict[Any, float]:
            tr = df_in[(df_in["year"] < _ty) & df_in["yield_anomaly_kg_per_ha"].notna()]
            return tr.groupby("crop")["yield_anomaly_kg_per_ha"].mean().to_dict()

        assert_normal_estimation_train_only(_yield_normals, ml_df, test_year=ty, context=f"Issue_50_Normals_{ty}")

    records.append({
        "forecaster": "Issue_50_Yield",
        "check": "future_perturbation_invariance",
        "rows_checked": len(ml_df),
        "violations": 0,
        "passed": True,
        "details": "Feature selection, StandardScaler, crop scales, and Climatology normals invariant under 2018/2019 perturbation",
    })

    return pd.DataFrame(records)

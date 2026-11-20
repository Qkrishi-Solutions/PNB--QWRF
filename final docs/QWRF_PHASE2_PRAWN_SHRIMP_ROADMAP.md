# QWeatherRiskF Phase 2: Prawn and Shrimp (Aquaculture) Module Roadmap

**Status:** Proposed plan. Nothing in this file is implemented. Phase 2 starts only after Phase 1 (the crop module) is complete.
**Audience:** project team.
**Relationship to the other roadmap:** `QWRF_ROADMAP_AND_HYBRID_ARCHITECTURE.md` is the **Phase 1 (crop module)** roadmap. This file is the **Phase 2** roadmap. The Phase 1 file uses its own stage names ("Phase 0" to "Phase 7"); to avoid confusion, the stages in this file are called **S0 to S6**.
**Principle:** same platform, same loan portfolio and scoring approach, a second sector. Synthetic data only until PNB approves real data.

---

## 1. Programme view

| Programme phase | Module | Status |
|---|---|---|
| **Phase 1** | Crop module: crop yield, weather, crop insurance, loan risk score | In progress (see the Phase 1 roadmap and issues #7, #35 to #52) |
| **Phase 2** | Prawn and shrimp module (this file) | Not started |

**Phase 2 scope:** loans taken for prawn and shrimp cultivation only. Other fisheries (fish, crab and so on), dairy and poultry are out of scope.

**Gate:** do not start Phase 2 build work until Phase 1's exit criteria (section 2) are met.

## 2. What Phase 2 reuses from Phase 1, and what is new

**Reused (built in Phase 1):**
- Weather anomalies and district features (Issue 3 pattern).
- District climate zones (Issue 6).
- Pincode-to-district mapping and the geography master (#42).
- ERA5 wind, pressure and SST ingestion and cyclone indicators (#45 to #48).
- The three insurance fields (`crop_insurance_available`, `insurance_start_date`, `insurance_end_date`).
- The loan portfolio generator, validator and verifier.
- The loan risk-score framework and the quantum selection layer, if built in Phase 1 (open decision, section 8).

**New in Phase 2:**
- Aquaculture data: production, area, culture cycles, disease and price events. **None of this is in the project today.**
- An aquaculture calendar (culture cycles, stocking and harvest windows).
- Aquaculture-specific weather and cyclone exposure features.
- A prawn and shrimp sector exposure model and a risk-score extension for these loans.
- Real calibration to replace the placeholder sensitivity value now used for the `Fisheries` sector in the synthetic data.

**Phase 1 exit criteria (proposed):**
1. Crop loan risk score is built, documented and validated on synthetic data.
2. Cyclone indicators (#48) are built and back-tested.
3. The insurance fields and 23-column layout are settled (v5 merged).
4. The foundation fixes (#35 to #37) are closed.

## 3. Where the project stands for this module today

- `Fisheries` exists as a sector label in the v4 and v5 synthetic loans, described as **prawn and shrimp farming only**. It is a documentation rule: there is no species column and the generator does not model species.
- Its weather sensitivity (0.6) and insurance take-up (40%) are **assumptions without a public reference**.
- The scheme codes used for `Fisheries` loans (KCC02, AGRI01, TL101) are reused from the original PNB sample. Which schemes PNB actually uses for aquaculture is **unknown and must be confirmed**.
- There is no aquaculture dataset, no pond or farm data, no salinity, disease or price data, and no aquaculture-specific model.

## 4. Candidate risk drivers (to verify, not assumed)

These are domain candidates for the exposure model. Each must be confirmed with a source before use.

| Driver | Why it may matter | Data needed |
|---|---|---|
| Cyclone and storm surge | Ponds are coastal; breaches and flooding can cause total loss | ERA5 wind, pressure, SST (Phase 1 work); coastal and pond location |
| Heavy rain and salinity change | Rain can dilute salinity and stress stock | Rainfall (have); salinity data (do not have) |
| Temperature and heat | Affects growth and disease | ERA5 temperature (have) |
| Disease outbreaks | A major cause of crop failure | Disease records (do not have) |
| Price and input cost | Affects repayment capacity | Price and feed cost series (do not have) |
| Culture cycle timing | Risk differs by stocking month | Aquaculture calendar (to build) |

Weather association with outcomes is not causation. A driver that is not selected is not proof of no effect.

## 5. Module roadmap

| ID | Stage | Module | Inputs | Outputs | Validation |
|---|---|---|---|---|---|
| S0.1 | S0: Confirmation | PNB confirmation: scope, aquaculture fields, permission to present the use case | PNB | Written confirmation | Recorded in the repo |
| S0.2 | S0 | Phase 1 exit check | Phase 1 issues | Exit checklist signed off | All four criteria met |
| S1.1 | S1: Data | Aquaculture data source survey (state fisheries department, MPEDA, Coastal Aquaculture Authority, CIBA, NFDB: candidates to check) | Public sources | Source list with coverage, years, granularity, access terms | Each source has year range and licence noted |
| S1.2 | S1 | Aquaculture dataset ingestion | S1.1 | `aquaculture_district_year_v1.csv` (or equivalent) | Keys unique; missing values left missing; units from source metadata |
| S1.3 | S1 | Aquaculture data dictionary | S1.2 | Dictionary with type, unit, source, sensitivity | Every field has a source |
| S1.4 | S1 | Aquaculture calendar (culture cycles, stocking, harvest) | Public aquaculture sources | `aquaculture_calendar_v1.csv` | Each row has a source; no inferred windows |
| S2.1 | S2: Weather | Aquaculture weather windows (aligned to culture cycles) | Phase 1 weather pipeline, S1.4 | Window feature table | Windows reconcile to the calendar |
| S2.2 | S2 | Cyclone exposure per coastal district | Phase 1 cyclone indicators | Coastal exposure table | Spot-check against known events |
| S3.1 | S3: Exposure model | Aquaculture stress indicator (production or loss against historical normal, if data exists) | S1.2, S2.1 | Anomaly table | Same leave-one-year-out and forward-chaining rules as Issues 3 and 4 |
| S3.2 | S3 | Driver selection per the Issue 5 method | S3.1, S2 | Stable driver table with sample sizes | Selection inside each fold; sample-size flags |
| S4.1 | S4: Data and portfolio | Replace the placeholder `Fisheries` sensitivity with calibrated values (or keep and label as assumption) | S3 | Config update, ruleset | Every parameter tagged "data-derived" or "assumption" |
| S4.2 | S4 | Prawn and shrimp loan fields confirmed with PNB (pond area, culture cycle, species if available) | PNB | Schema extension | Validator tests |
| S4.3 | S4 | Synthetic portfolio extension for the confirmed fields | S4.2 | `v6` dataset (proposed name) | Verifier passes; all rows labelled synthetic |
| S5.1 | S5: Risk score | Prawn and shrimp score inputs and classification | S2, S3, S4, Phase 1 framework | Loan-level score and class | Baseline comparison; leakage checks |
| S5.2 | S5 | Score definition agreed with the bank | PNB | Signed-off definition | Written approval |
| S6.1 | S6: Selection and demo | Scenario selector and constraints for prawn and shrimp loans | Phase 1 scenario and constraints screen | Screen supports the new sector | Works on synthetic data |
| S6.2 | S6 | Loan selection (quantum layer) on prawn and shrimp loans, with classical benchmark | S5, Phase 1 quantum layer | Selected set and benchmark comparison | Reported as measured |

## 6. Dependencies

```text
Phase 1 exit (S0.2) ──► S1 data sourcing ──► S2 weather windows ──► S3 exposure model ──► S5 risk score ──► S6 selection
PNB confirmation (S0.1) ──► S4.2 loan fields ──► S4.3 synthetic data ──────────────────────┘
```

## 7. Risks and honest limits

| Risk | Effect | Mitigation |
|---|---|---|
| No aquaculture data available | The module is only a sector label with an assumed sensitivity | Say so plainly; do not claim "analysis of fisheries data" until data is in the platform |
| Very small samples (13 districts, few years) | Weak or no stable drivers, as with crops | Report sample sizes; shrink toward baselines; no causal claims |
| Salinity and disease data not in ERA5 | Key drivers cannot be modelled | List as data gaps; do not infer |
| Cyclone indicators are not forecasts | Over-claiming | Call them exposure indicators; official IMD warnings drive operations |
| Synthetic labels come from a rule | A model recovers the rule | Present as pipeline development, not evidence about real borrowers |
| Scheme codes for aquaculture unconfirmed | Wrong product mapping | Confirm with PNB (S0.1, S4.2) |
| Quantum layer adds little at simulator size | Overstated value | Benchmark against an exact solver; no claim of quantum advantage |

## 8. Open decisions

| # | Decision | Needed by |
|---|---|---|
| 1 | Is the quantum selection layer built once in Phase 1 (on crop loans) and reused, or built in Phase 2? This file assumes Phase 1 | Before Phase 1 planning is closed |
| 2 | Which aquaculture data source can we actually access? | S1.1 |
| 3 | What loan fields does PNB hold for aquaculture (pond area, culture cycle, species)? | S4.2 |
| 4 | Permission from PNB to present the use case publicly and to be named | Before any public submission |
| 5 | Product name: QWeatherRiskF (repo) or FinQrop (event material) | Before external use |
| 6 | Does the score cover only prawn and shrimp loans in Phase 2, or all fisheries loans? This file assumes prawn and shrimp only | S0.1 |

## 9. Suggested GitHub issues (not filed)

Issues are filed only when Phase 1 is nearly complete. Proposed set: S0.1, S1.1, S1.2, S1.4, S2.1, S3.1, S3.2, S4.2, S4.3, S5.1, S5.2, S6.1, S6.2. Same rules as Phase 1: no assignees unless asked, one issue per module, and acceptance criteria taken from the validation column above.

## 10. Rules carried over from Phase 1

- Branch from `dev` (or as agreed), open PRs, no direct commits to `Main`.
- No real financial data, borrower identifiers or secrets in Git.
- No silent imputation; missing is not zero.
- Report exact commands and actual results in every PR.
- Zones and scores are descriptive, not approved risk labels, until PNB approves them.

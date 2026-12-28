# Changelog

All notable changes to RetroScan are documented in this file.
Format: Semantic Versioning, ISO date/time (IST), rationale, and rollback notes.

## [2.0.0-alpha] - 2026-12-28 (Branch `feat/v2-pipeline`)
### Added
- **Weinmann (2015) geometric features** (`src/retroscan/features_v2.py`, wired via `yeg3d_featurize.py --v2-features`): `w_planarity`, `w_linearity`, `w_sphericity`, `w_omnivariance`, `w_anisotropy`, `w_surface_var`, `w_aspect_ratio`, `w_flatness`, `w_pt_density`, `w_plane_rmse`, and `w_plane_inlier_3cm`.
- **Fast YEG3D v2 benchmark** (`experiments/colab_yeg3d_v2_fast.py`): compares `RF_v1_repro`, `RF_v2_raw_plus_ratios`, `ET_v2`, `HGB_v2`, and `Ensemble_v2` on Drive CSVs using raw intensity stats, ratio features, sign-object sample weights, extent-aware NMS, and 0.01 macro+pooled OOF threshold grid.
- **Paris-CARLA-3D evaluator** (`experiments/pc3d_eval.py`): self-contained single-pass loader supporting `official` and `lofo` splits, matching extent-aware NMS in train and test, optional `--ref-hist` for `v1_frozen` vs `tail_preserve` LUT, and `--cache-dir`.
- **Regression test suite** (`testing/test_regressions.py`): 12 pytest checks covering LUT tail preservation, pre-LUT `raw_sat`, inner OOF 40 m buffer, extent-aware NMS, `BikeLane` label fix, full-segment bootstrap, empty tile/ctx guards, overflow-proof coordinate keys, `features_v2` plane vs noise, Colab v2 without `--raw-dir`, zero em/en dashes in docs, and git security hygiene.
- **Gitignore cache guard**: ignored `cache/` folders so extracted feature CSV caches never pollute tracked results.

### Verified Results Added (Raw Mode, Local Disk, 2026-12-28)
- **Paris-CARLA-3D Real (`results/v2_experiments/pc3d/pc3d_summary.txt`, 6 files, 71 scored sign objects <= 20 m, 25 in official test split)**:
  - Official split (`rf`, thr 0.20): 14/25 hit, 9 FP, P 60.9% [41%-78%], R 56.0% [37%-73%], F1 58.3%.
  - Official split (`hgb`, thr 0.20): 12/25 hit, 2 FP, P 85.7% [60%-96%], R 48.0% [30%-67%], F1 61.5%.
  - LOFO-6 (`rf`): 36/71 hit, 6 FP, P 85.7% [72%-93%], R 50.7% [39%-62%], F1 63.7%.
  - LOFO-6 (`hgb`): 31/71 hit, 6 FP, P 83.8% [69%-92%], R 43.7% [33%-55%], F1 57.4%.
  - Note: Recall is limited by the known firmware intensity shift between drives (`Soufflot0/1/4/5` dim vs `Soufflot2/3` bright); LUT comparison (`--ref-hist`) is queued for Colab Pro.

### Rollback / Forward-Fix Path
- Frozen v1 baseline remains intact at `v1.0.0-aivb2027-frozen` and `results/v1_frozen/`.
- Rollback: `git checkout fix/audit-bugs` or `git checkout v1.0.0-aivb2027-frozen`.

## [1.1.0] - 2026-12-28 (Branch `fix/audit-bugs`)
### Fixed
- **Intensity LUT tail crush & dead `sat` feature** (`yeg3d_calibrate.py`, `retroscan_step3.py`, `yeg3d_featurize.py`): Added `match_tail_preserve()` (`--lut-mode tail_preserve`, keeps `lut[255] == 255`) and optional `--preserve-raw-stats` sidecar to compute `raw_sat`, `raw_refl_mean`, and `raw_refl_p90` before LUT mapping. Default remains `v1_frozen` for exact v1 reproducibility.
- **Inner-loop 40 m leakage buffer** (`yeg3d_model.py`): Added `--inner-buffer` so inner OOF threshold selection also drops overlapping Z3/Z6 rows within 40 m. Default remains `False` for v1 parity.
- **Duplicate TP transparency & extent-aware NMS** (`retroscan_step5.py`, `yeg3d_model.py`): Added `extent_aware=False` parameter (`--extent-nms`) using `min(2.0, max(rad, 0.5 * (e1_i + e1_j)))`, and explicit `dup_tp` reporting in `E1_summary.txt`.
- **Duplicate dict key** (`yeg3d_missed.py`): Removed duplicate `0: "Unlabelled"` entry so `0: "BikeLane"` is preserved.
- **Full-segment bootstrap & metadata headers** (`yeg3d_model.py`): Added `--all-segments` to retain clean zero-sign segments from `segments.csv`, and stamped timestamp, `--tag`, flags, and git short SHA in `E1_summary.txt`.
- **Windows IO safety, empty guards, overflow-proof keys** (`yeg3d_ground.py`, `yeg3d_convert.py`, `yeg3d_ceiling.py`, `yeg3d_featurize.py`, `retroscan_audit.py`, `retroscan_step2/3/5/6/7.py`, `retroscan_apply.py`): Wrapped bare `np.load`/`open` calls in `with` and tile handles in `try...finally`, guarded empty context clouds/zones, and replaced 64-bit bit-packed keys with overflow-proof `(N, 3)` / `(N, 4)` `int64` keys via shared `lookup_ground()`.

### Rollback / Forward-Fix Path
- All behavioral fixes default to frozen v1 behavior.
- Rollback: `git checkout v1.0.0-frozen` restores exact baseline code.

## [1.0.0] - 2026-12-28 (Frozen v1 Baseline, tag `v1.0.0-frozen`)
### Summary
- Frozen CPU-only Random Forest pipeline (`RetroScan: Road Sign Detection and Relative Brightness Reporting from Mobile LiDAR Point Clouds Using Random Forest`).
- Paris-Lille-3D (143,996,701 points within 20.0 m in target histogram, 138 signs, 3 sections, leave-one-section-out): best-F1 point found 90/138 signs (R 65.2%, P 78.3%, F1 71.1%, 25 FP); precision point found 76/138 (P 87.4%, R 55.1%, F1 67.6%). Reflectance fell with incidence angle; dividing by `cos(theta)^0.63` removed the trend while range showed no trend up to 14 m.
- YEG3D (672,265,626 header points, 900 sign objects within 20 m, 7 zones, leave-one-zone-out with 40 m outer leakage buffer): best-F1 point found 742/900 signs (R 82.4%, P 89.5%, F1 85.8%, 95% segment-bootstrap F1 83.6% to 88.0%, 87 FP, 835 accepted including 6 duplicate TP detections on large signs). Recall point found 774/900 (R 86.0%, P 82.8%, F1 84.4%).
- Rule baseline on YEG3D: 557/900 (P 75.6%, R 61.9%, F1 68.1%).
- Unchanged Paris-Lille-3D model on YEG3D (E2, matched intensity): cluster ROC AUC 0.959 to 0.990 across zones, but fixed threshold found 305/900 (33.9%).
- Five sensitivity runs (no intensity map F1 86.6%, Hc +/- 0.4 m F1 86.1% and 86.2%, fixed height per zone F1 85.5%, relaxed size gate F1 85.3% / recall point 89.0%, lower thresholds 40/50 F1 86.1%) each moved best-F1 by under 1 point.
- Removed 8 per-object derived CSVs from `results/v1_frozen/paris_lille/` (`audit_cases_OLD_step5_blank.csv`, `objects.csv`, `step3_accepted.csv`, `step5_accepted.csv`, `step5_missed.csv`, `step6_accepted.csv`, `step6_missed.csv`, `step7_detections.csv`) to keep the repository strictly compliant with Paris-Lille-3D's CC BY-NC-ND 3.0 license; retained all aggregate `.txt` reports, `step6_pr.csv`, and `median_reflectance_by_range.csv`.
- Upgraded `docs/ARCHITECTURE_DIAGRAM.mmd` (6-subgraph colorblind-safe flowchart) and synced `docs/ARCHITECTURE_DOCUMENTATION.md` and `README.md`.
- Added `docs/ZENODO_AND_CITATION_GUIDE.md` (existing DOI `10.5281/zenodo.20474887` New-version lineage guide) and `docs/RETROREFLECTOMETER_RESEARCH.md` (ODOT SPR-799, ZND, TUM 3DSensorDB/A2D2, and field-validation protocol).
- Cleaned `README.md`, `CITATION.cff`, and release tag (`v1.0.0-frozen`) to be fully independent of any specific submission venue.

### Architectural Decisions
- Kept original frozen scripts unmodified in `src/retroscan/` at tag `v1.0.0-frozen` and ND-clean aggregate summaries in `results/v1_frozen/`.
- Excluded all raw datasets, `.ply`/`.las`/`.dat`/`.npz` caches, `kaggle.json`, payment receipts, and email PDFs via `.gitignore`.
- Chose Apache-2.0 for code, CC BY 4.0 for docs/figures, and `CITATION.cff` for attribution.

### Rollback / Forward-Fix Path
- Rollback: `git checkout v1.0.0-frozen` restores the exact frozen baseline codebase and ND-clean result summaries.
- No database migrations exist.

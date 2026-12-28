# Changelog

All notable changes to RetroScan are documented in this file.
Format: Semantic Versioning, ISO date/time (IST), rationale, and rollback notes.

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

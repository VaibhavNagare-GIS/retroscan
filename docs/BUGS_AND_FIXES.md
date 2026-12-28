# Bugs, Errors, and Permanent Fixes Log

## Part A: Code and Method Audit (2026-12-28)

| # | Severity | Issue and Root Cause | Evidence | Permanent Fix (Branch / Flag) |
|---|---|---|---|---|
| 1 | CRITICAL | Frozen v1 histogram LUT crushes raw intensities `100..255` into `101..105`, killing the `sat` feature (`refl == 255`). | `results/v1_frozen/yeg3d/diagnostics/calibrate_report_OLD_height_fail_text.txt` lines 33-39; `E1_full_seed0_detections_final.csv` max `refl_mean` = `104.99`. | `fix/audit-bugs`: `match_tail_preserve()` in `yeg3d_calibrate.py` (`--lut-mode tail_preserve`, keeps `lut[255] == 255`); `raw_sat`, `raw_refl_mean`, `raw_refl_p90` computed before LUT in `yeg3d_featurize.py --v2-features`. Default stays `v1_frozen`. |
| 2 | CRITICAL | Missing inner-loop 40 m leakage buffer in `yeg3d_model.py:loso()`. The outer buffer removes Z3/Z6 overlap from the outer test zone `s`, but inner OOF folds `(x, o)` still overlap in the 5 other folds. | `src/retroscan/yeg3d_model.py` line 39 (`oof = ...`). | `fix/audit-bugs`: optional `--inner-buffer` applies 40 m buffer between every inner held-out zone `x` and training zone `o != x`. |
| 3 | HIGH | Doc error: 130 dim signs (`refl_med <= 40`, 52.3% hit) labeled "matched scale" in old handoff notes. | `E1_full_seed0_signs_final.csv` has 654 signs with `refl_med == 255`, confirming raw YEG3D intensity. | Fixed in `docs/PROTOCOL.md`, `README.md`, and `CHANGELOG.md`. |
| 4 | HIGH | Fixed `rad=0.5 m` NMS allows large signs to fire twice across `T=60,80,101`, causing `742 + 87 = 829 != 835` accepted detections. | `E1_full_seed0_detections_final.csv` (`op=f1`): 835 rows, 748 TP rows, 742 unique signs, 6 duplicates, 87 FP. | `fix/audit-bugs`: `detect(..., extent_aware=True)` (`--extent-nms`) merges within `min(2.0, max(rad, 0.5*(e1_i + e1_j)))`; summary reports `dup_tp` explicitly. |
| 5 | HIGH | Model, feature, and gate bottlenecks: frozen 3 m / 30k size gate drops 35/900 signs; DBSCAN `eps=0.3` merges bright poles with signs (21/24 non-sign-dominated misses are Pole; 58/87 FPs are Pole + HighVegetation); missing Weinmann 2015 shape/plane-inlier features; coarse `0.05` threshold grid causes Zone 6 collapse on smaller feature sets. | `results/v1_frozen/yeg3d/features_meta/*.json`, `missed_summary.txt`, `E1_main_final_7zones.txt`. | `feat/v2-pipeline`: `features_v2.py` (Weinmann + plane RMSE + 3 cm inlier share), `experiments/colab_yeg3d_v2_fast.py` (ratio features, raw `sat`, `0.01` threshold grid, macro-zone OOF option, `ExtraTrees`, `HistGradientBoosting`, ensemble). |
| 6 | MEDIUM | Duplicate dictionary key `0` in `yeg3d_missed.py:NAMES` overwrites `0: "BikeLane"` with `0: "Unlabelled"`. | `src/retroscan/yeg3d_missed.py` lines 10-11. | `fix/audit-bugs`: removed duplicate `0: "Unlabelled"` entry. |
| 7 | MEDIUM | `segment_table()` only includes segments with signs or FPs (246/295), dropping 47 to 49 clean zero-sign segments from bootstrap; `E1_summary.txt` omits `--tag`, `hc`, timestamp, and git SHA (leaving `Hc_pm0p4_run_A/B` ambiguous). | `src/retroscan/yeg3d_model.py` lines 55-68, 98-105. | `fix/audit-bugs`: `--all-segments` includes all segments from `segments.csv`; summary header stamps timestamp, tag, flags, and git short SHA. |
| 8 | MEDIUM | Windows handle leaks (bare `np.load` / `open`), empty-tile/empty-ctx crashes (`np.concatenate`/`pd.concat`), and 64-bit bit-packing overflow above 10.48 km XY or 327 m Z relief. | `yeg3d_featurize.py`, `yeg3d_ceiling.py`, `yeg3d_ground.py`, `yeg3d_convert.py`, `retroscan_step5/6/7/apply.py`. | `fix/audit-bugs`: wrapped all IO in `with` / `try...finally`, added empty guards, replaced bit-packing with structured `(N, 3)` / `(N, 4)` `int64` keys via shared `lookup_ground()`. |

## Part B: Historical Fixes (Oct to Dec 2026, from `22_ERRORS_AND_FIXES_LOG.md`)
1. `pip.exe` blocked by lab PC Application Control: always use `python -m pip`.
2. Newest wheels blocked on lab PC (pandas 3.1.2, sklearn 1.10): pinned versions in `requirements-labpc.txt`.
3. `WinError 32` deleting open `NpzFile`: wrap in `with np.load(...)`, `gc.collect()`.
4. Nested zip layout `YEG3D\YEG3D`: handled by `yeg3d_io.find_root()`.
5. Zone 5 trajectory jump (831 m): switched from trajectory-index blocks to 150 m map tiles with 25 m overlap.
6. Ceiling check counted out-of-band sign points: restricted to 0.4 to 6.0 m band (99.0% at T=60).
7. Zone-wide height spread > 0.6 m: added `yeg3d_ground.py` local road height per sample.
8. Bootstrap order sensitivity: sorted segment table, 10,000 resamples.
9. Stale `pll3d_reflectance_hist.py` on Drive: check output reports "points within 20.0 m".
10. PowerShell stripped inner quotes in `Start-Process`: created `yeg3d_next.py` with quote-free launch.
11. Console close killed run: detached `Start-Process -WindowStyle Minimized` + resumable stages.
12. Stale `hc.json` after ground rerun: `yeg3d_ground.py` deletes `hc.json`.
13. Legacy `calibrate_report` printed "FAIL: spread over 0.6 m": superseded by `yeg3d_ground.py`.
14. `yeg3d_e2.py --selftest` failed due to `ts=[60, 101]`: fixed selftest args.
15. First 6-fold E1 run obsolete: moved out of main results.
16. Strict purity score undercounts signs: added secondary 1.5 m geometry match.
17. Overstated "900 labelled signs": corrected to "900 sign objects within 20 m of the vehicle path".

## Part C: Python 3.14 / pandas 3.0 Compatibility Notes
- Any compatibility issue discovered during baseline testing on Python 3.14.5 is appended here and logged in `cursor_log.md`.

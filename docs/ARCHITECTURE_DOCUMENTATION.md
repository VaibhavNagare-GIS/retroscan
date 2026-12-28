# RetroScan Architecture Documentation

Synchronized with [ARCHITECTURE_DIAGRAM.mmd](https://github.com/VaibhavNagare-GIS/retroscan/blob/main/docs/ARCHITECTURE_DIAGRAM.mmd).

## 1. Pipeline Overview
RetroScan is a CPU-first Python pipeline that detects traffic signs in mobile LiDAR point clouds and reports a **relative brightness** per sign (not calibrated retroreflectivity).

1. **Ingestion (`yeg3d_io.py`, `yeg3d_facts.py`, `yeg3d_convert.py`, `retroscan_audit.py`)**: Reads ASCII PLY (64-bit float coordinates to prevent UTM float32 precision loss) or binary PLY, parses LAS 1.2-1.4 trajectories, subtracts a per-zone offset, assigns the nearest trajectory sample as scanner position, keeps points within `20.0 m`, drops exact cross-segment duplicates using overflow-proof structured `int64` keys, and groups label-14 sign points (`5 cm` voxel, `0.3 m` link, `>= 50` points) into scored sign objects (`900` on YEG3D).
2. **Calibration (`yeg3d_calibrate.py`, `yeg3d_ground.py`, `yeg3d_ceiling.py`)**:
   - **Local road height** per trajectory sample (`6 m` horizontal radius, `>= 50` road points, gap interpolation, 21-sample rolling median split at jumps > `50 m`). One global `Hc = 2.24 m` adjusts origin Z for range and angle features without shifting the road height band.
   - **Label-free intensity LUT** to the Paris-Lille-3D scale: `v1_frozen` (original midpoint quantile match, which compresses raw `100..255` into `101..105`) or `tail_preserve` (v2 fix: quantile-match `0..p99`, linearly stretch `p99..255` to `target_p99..255` so `lut[255] == 255`).
3. **Tiled Feature Extraction (`yeg3d_featurize.py`, `retroscan_step2/3/5/6.py`, `features_v2.py` on v2 branch)**:
   - Splits each zone into `150 m` square core tiles with `25 m` overlap; every cluster and scene-p90 voxel belongs strictly to its core tile.
   - Keeps bright in-band points (`0.4` to `6.0 m` above local road, `T = 60, 80, 101`), voxel-thins at `0.1 m`, clusters with DBSCAN (`eps = 0.3 m`, min 10 points), and applies the size gate (`<= 30,000` pts, `<= 3.0 m` XY/Z in frozen v1; configurable in v2).
   - Computes base shape features, 3D context features (face plane, behind, front), extended features (vertical column, ring, multi-scale shape, scene-normalized `rel_mean` and `rel_p90`), and optional v2 features (`features_v2.py`: Weinmann eigenvalue descriptors, plane RMSE, `3 cm` plane inlier share, and pre-LUT `raw_sat`, `raw_refl_mean`, `raw_refl_p90`).
4. **Spatial Evaluation and Modeling (`yeg3d_model.py`, `yeg3d_rules.py`, `yeg3d_e2.py`, plus v2 runners)**:
   - 7-fold leave-one-zone-out CV with an outer `40 m` leakage buffer around the test zone trajectory (removes overlap near zones 3 and 6). Optional `--inner-buffer` (v2 fix) also enforces the `40 m` buffer between inner OOF folds.
   - Two training-selected operating points: best F1, and best recall with training precision >= 0.80.
   - Classifiers: Random Forest (300 trees, `min_samples_leaf=3`, `class_weight="balanced_subsample"`) in frozen v1; v2 adds ExtraTrees and HistGradientBoosting comparisons.
5. **Suppression, Evaluation, and Diagnostics (`retroscan_step5.py`, `yeg3d_missed.py`, `yeg3d_origin_check.py`, `retroscan_step7.py`)**:
   - Fixed `0.5 m` NMS (v1 default) or extent-aware 3D NMS (`--extent-nms`, v2 fix, radius `min(2.0, max(rad, 0.5*(e1_i + e1_j)))`).
   - Strict majority-label score (majority class = Sign, purity >= 50%; reports `dup_tp` explicitly in v2), secondary `1.5 m` geometry match, Wilson 95% intervals, and 10,000-resample segment bootstrap (`--all-segments` in v2 includes clean zero-sign segments).
   - Diagnostics cover missed-sign root causes, road-to-trajectory distance checks, and Paris-Lille-3D incidence/range response (`cos(theta)^0.63`).

## 2. Six-Stage Color Legend (`ARCHITECTURE_DIAGRAM.mmd`)
- Blue (`data`): read-only external LiDAR datasets (never redistributed).
- Slate (`proc`): frozen v1 pipeline stages.
- Amber (`dec`): configurable decision gates and modes.
- Teal (`v2`): opt-in v2 upgrades keeping frozen v1 defaults intact.
- Indigo (`out`): final relative brightness reports and diagnostics.

## 3. Data Governance and ND-License Compliance
- Raw point clouds (`.ply`, `.las`, `.laz`, `.bin`, `.dat`, `.npz`, `.npy`, feature `cache/`) are excluded via `.gitignore`.
- **CC BY-NC-ND 3.0 compliance (Paris-Lille-3D and Paris-CARLA-3D)**: only aggregate `.txt` reports, precision-recall curves (`step6_pr.csv`), and binned range summaries (`median_reflectance_by_range.csv`) are committed. Per-object centroid/detection CSVs (`objects.csv`, `step3_accepted.csv`, `step5_accepted.csv`, `step5_missed.csv`, `step6_accepted.csv`, `step6_missed.csv`, `step7_detections.csv`, `audit_cases_OLD_step5_blank.csv`) are excluded from version control and Zenodo uploads.
- **YEG3D (CC BY 4.0)**: aggregate reports, metadata JSONs, and evaluation summaries may be archived with full attribution in `NOTICE`.

## 4. Repository Layout
- `src/retroscan/`: frozen v1 scripts (with opt-in bug-fix flags on v2 branches).
- `results/v1_frozen/`: immutable v1 result summaries (ND-clean aggregate-only set for Paris-Lille-3D).
- `docs/`: protocol, bugs and fixes, dataset research, retroreflectometer research, Zenodo citation guide, architecture docs, Colab guide.
- `testing/`: self-test runners (`ps1` and `sh`) and regression pytest suite (on `feat/v2-pipeline`).
- `web/`: static React 19 + Vite 8 + TypeScript + Tailwind v4 showcase with daylight Three.js 3D expressway hero (`web/src/hero3d/`), Zone3-1-3 corridor viewer (`LidarCorridorViewer.tsx`), and 3D MapLibre GL JS Edmonton 900-sign explorer (`EdmontonMapExplorer.tsx`), fed by `web/scripts/build_web_data.py` (CC BY 4.0 YEG3D summaries only) and optional real-PLY slice exporter `experiments/export_web_crops.py`.
- `.github/workflows/`: `ci.yml` (PR and `main` gate running Web CI, Python CI, data-sync check, and Repo Hygiene on Node 24 actions) and `deploy-pages.yml` (Node 24 GitHub Pages preflight check and deploy, skipping cleanly on `push` when Pages is not yet enabled and failing fast on manual `workflow_dispatch`).

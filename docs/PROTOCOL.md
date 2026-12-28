# RetroScan Frozen v1 Protocol and Deviation Log

This file records the frozen YEG3D evaluation protocol submitted for AI-VB 2027 (Abstract ID 42). Any future change runs as a tagged side experiment (`--tag`) or RetroScan v2 branch and never overwrites `results/v1_frozen/`.

## 1. Frozen Primary Protocol (Frozen 2026-12-08)
- **Evaluation**: 7-fold leave-one-zone-out cross-validation (train on 6 zones, test on 1).
- **Threshold selection**: inside training zones only, from out-of-fold predictions. Two operating points: best F1, and best recall subject to precision >= 0.80.
- **Classifier**: Random Forest, 300 trees, `min_samples_leaf=3`, `class_weight="balanced_subsample"`, seeds `0, 1, 2` for full feature set (seed `0` for ablations and side runs).
- **Candidate generation**: brightness thresholds `T = 60, 80, 101` on the Paris-Lille-3D scale; height band `0.4` to `6.0 m` above local road; voxel size `0.1 m`; DBSCAN `eps = 0.3 m`, minimum 10 points; size gate `<= 30,000` points, `<= 3.0 m` horizontal span, `<= 3.0 m` height.
- **Sign object ground truth (YEG3D)**: label-14 points within `20 m` of nearest trajectory sample, voxel-averaged at `5 cm`, connected components at `0.3 m`, kept if `>= 50` points. Yields `900` scored sign objects across 7 zones (175 more beyond 20 m or under 50 points, 1,075 total).
- **Range cut**: 3D distance `<= 20.0 m` from the nearest trajectory sample (origin is nearest trajectory sample, not true observing pose).
- **Scoring**: strict label rule (majority class = Sign and majority share >= 0.50; distinct sign objects hit; false detection = accepted cluster that is not a sign cluster). Wilson 95% intervals per zone; 95% bootstrap over map segments (10,000 resamples, sorted segment order) for pooled P, R, F1. Secondary geometry-based match: hit if an accepted detection lies within `1.5 m` of sign centre (labels and purity ignored).
- **Intensity map**: label-free histogram match of each zone's kept points to Paris-Lille-3D histogram (within 20 m). One map per zone when p99 differs by > 20% across zones (observed: 50%, so `per_zone`).
- **Ceiling check**: pooled share of scored sign objects with >= 10 in-band points at or above `T=60` was `99.0%` (>= 85% rule), so `T = 60, 80, 101` stayed unchanged.

## 2. Dated Deviations (Before Viewing Test Metrics)
- **2026-12-09 to 2026-12-10 (Local ground height)**: Replaced one constant scanner height per zone with local road height per trajectory sample (median of `z_origin - z` over road points within `6 m` horizontally, minimum 50 points, interpolated over gaps, rolling median 21 samples, split at jumps > 50 m). One global `Hc = 2.24 m` (median of all local heights) is used only for range and angle origin adjustment. Reason: zone medians differed by 2.38 m (1.64 to 4.07 m in `calibrate_report`) and drifted 2 to 5 m within zones 1, 2, and 4.
- **2026-12-10 (40 m outer leakage buffer)**: Training clusters and training sign objects within 40 m of the test zone trajectory are dropped before training and threshold choice (matters for zones 3 and 6, whose paths come within 2 m).
- **2026-12-11 (Map tiles)**: Replaced trajectory-index blocks with `150 m` square map tiles and `25 m` overlap (cluster kept only in the core tile containing its centre). Reason: Zone 5 trajectory has an 831 m jump between consecutive samples.

## 3. Clarification on Dim-Sign Brightness Scale (Audit Correction, 2026-12-28)
- Earlier handoff notes (`02_mastercontext.md`, `20_ABSTRACT_VERSIONS_AND_RULES.md`) described the 130 dim signs (`refl_med <= 40`, 52.3% hit at best-F1) as being "on the matched scale".
- Verification of `results/v1_frozen/yeg3d/main/E1_full_seed0_signs_final.csv` proves `signs.csv` stores **raw** YEG3D intensity values (654 signs sit at `refl_med = 255`, impossible under the frozen v1 LUT which caps at 105).
- Always state **raw YEG3D intensity <= 40** in slides and paper drafts. The submitted AI-VB 2027 abstract omitted the phrase "matched scale", so it remains factually accurate.

## 4. Rules for RetroScan v2 and Side Experiments
- Never overwrite `results/v1_frozen/` or alter v1 defaults without explicit opt-in flags.
- Tag every experiment output (`results_v2_*`) with timestamp, parameters, git SHA, and buffer/NMS flags.
- Label v2 upgrades clearly alongside frozen v1 when presenting results.

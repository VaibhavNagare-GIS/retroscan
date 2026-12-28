# Retroreflectometer Ground-Truth and Radiometric Calibration Research

Last verified: 2026-12-28.

## 1. Core Honest Finding
No **public** mobile LiDAR point cloud dataset with paired per-sign handheld retroreflectometer measurements (`R_A` in `cd/lx/m^2`) was found during web and literature review.

Because neither Paris-Lille-3D nor YEG3D includes retroreflectometer readings, RetroScan strictly reports **relative brightness** (not calibrated retroreflectivity values) and cannot currently claim validated pass/fail detection of worn or degraded signs under ASTM D4956, IRC:67, or MUTCD minimums.

## 2. Verified Public Reports, Datasets, and Literature

| Source | Type | Key Relevance to RetroScan | Access / Status |
|---|---|---|---|
| **ODOT SPR-799** (`FHWA-OR-RD-19-01` Vol I markings; `FHWA-OR-RD-19-03` Vol II signs) | DOT technical report (Oregon DOT / FHWA) | Evaluated mobile LiDAR intensity against handheld retroreflectometry. Concluded that reliable traffic-sign retroreflectivity estimation from mobile LiDAR was **not feasible** due to intensity saturation. Directly corroborates YEG3D's observed 42.1% to 66.9% sign-point saturation at intensity 255. | Public report portal: https://rosap.ntl.bts.gov/ |
| **ZND Dataset** (Aldoski & Koren, PMC11175066) | Image dataset (16,500 labeled traffic sign images + quality/retroreflectivity metrics) | Useful reference for sign condition taxonomy and optical retroreflectivity distributions, but **image-based**, not 3D mobile LiDAR point clouds. Exact schema and license terms `[U]` until downloaded and inspected. | https://www.kaggle.com/datasets/endaziar/znd-dataset |
| **TUM 3DSensorDB / A2D2** (Schwab & Kolbe, 2026) | MLS radiometric stability study and tooling (Ingolstadt, Germany) | Studies repeat-pass mobile LiDAR intensity stability across drives; useful methodology reference for repeatability checks. Public availability of raw point clouds `[U]`. | https://github.com/tum-gis/sensordb and https://sensordb.org/ |
| **Ai & Tsai (2016)** | Peer-reviewed journal paper | Foundational mobile LiDAR traffic-sign retroreflectivity condition assessment framework (`doi: 10.1016/j.trc.2015.12.002`). Underlying field dataset is not publicly distributed. | DOI: `10.1016/j.trc.2015.12.002` |
| **Steele et al. (2023)** | Peer-reviewed journal paper | Mobile LiDAR sign retroreflectivity modeling (`doi: 10.1061/JTEPBS.TEENG-6921`). Underlying field dataset is not publicly distributed. | DOI: `10.1061/JTEPBS.TEENG-6921` |

## 3. Implications for RetroScan Claims and Paper Framing
- **Keep claims narrow and defensible**: state clearly that RetroScan detects road signs and outputs a **relative brightness descriptor** for screening surveys.
- **Cite saturation honestly**: ODOT SPR-799 Vol II (`FHWA-OR-RD-19-03`) confirms that detector saturation is a sensor-level barrier across commercial MLS units, not merely a bug in RetroScan.
- **Avoid retroreflectivity equivalence**: do not convert YEG3D `0..255` intensity or Paris-Lille-3D corrected descriptors (`refl / cos(theta)^0.63`) into `cd/lx/m^2`.
- **Two-stage framing for highway agencies (e.g., NHAI, conditionally)**: mobile LiDAR screening ranks candidate signs by relative brightness and flags missing/occluded/low-return outliers to prioritize targeted handheld retroreflectometer checks, rather than replacing certified field meters.

## 4. Field Validation Protocol (Future Work Checklist)
To validate relative brightness against certified retroreflectivity on a real corridor (such as Indian National Highways):
1. **Instrument**: calibrated handheld retroreflectometer (e.g., ASTM E1709 compliant, 0.2 deg / -4 deg standard geometry) with valid calibration certificate.
2. **Sample size and stratification**: measure at least 60 to 100 signs stratified across sheeting type (Engineering Grade, HIP, Diamond Grade), color (white, yellow, red, green, blue), age/condition (new, weathered, faded, damaged), and orientation.
3. **Co-registration**: record GNSS coordinates (RTK if available), pole ID, mounting height, sign dimensions, and viewing azimuth for each measured sign to match uniquely with MLS clusters.
4. **Protocol**: take >= 3 readings per sheeting color area on each sign face, record ambient conditions (dry vs dew, time of day, dust), and avoid averaging across legend vs background retroreflective sheeting.
5. **LiDAR control**: keep sensor gain/firmware constant during the survey, record sensor model and normalization setting, log raw unsaturated returns alongside saturation share, and run repeat passes in both directions to quantify repeatability.
6. **Analysis**: report Spearman rank correlation and precision/recall at practical maintenance triage thresholds (separate by sheeting type and color), including explicit uncertainty bounds and saturation failure cases.

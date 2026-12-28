# RetroScan

![License: Apache-2.0](https://img.shields.io/badge/License-Apache_2.0-1d4e89.svg)
![Docs: CC BY 4.0](https://img.shields.io/badge/Docs-CC_BY_4.0-475569.svg)
![Python 3.12 | 3.14](https://img.shields.io/badge/Python-3.12_%7C_3.14-3776AB.svg)
![Compute: CPU Only](https://img.shields.io/badge/Compute-CPU_Only-0f766e.svg)
![Release: v1.0.0-frozen](https://img.shields.io/badge/Release-v1.0.0--frozen-3730a3.svg)
![DOI: 10.5281/zenodo.20474887](https://img.shields.io/badge/DOI-10.5281%2Fzenodo.20474887-0284c7.svg)

RetroScan is an open, CPU-only Python pipeline that detects traffic signs in mobile LiDAR point clouds and reports a **relative brightness** descriptor for each detected sign. It is designed as a reproducible, low-cost screening tool for highway and urban survey scans.

**Important scope note:** RetroScan does **not** output calibrated retroreflectivity values (`cd/lx/m^2`). Public mobile LiDAR benchmarks lack paired handheld retroreflectometer readings. Following future field validation with certified handheld meters, the workflow could support screening surveys for road agencies such as the National Highways Authority of India (NHAI).

---

## Architecture and Workflow

Synchronized verbatim with [docs/ARCHITECTURE_DIAGRAM.mmd](https://github.com/VaibhavNagare-GIS/retroscan/blob/main/docs/ARCHITECTURE_DIAGRAM.mmd). See [docs/ARCHITECTURE_DOCUMENTATION.md](https://github.com/VaibhavNagare-GIS/retroscan/blob/main/docs/ARCHITECTURE_DOCUMENTATION.md) for stage-by-stage specifications.

```mermaid
flowchart TB
    subgraph S1["1. Input Mobile LiDAR Datasets (Read-Only, Never Committed)"]
        D1[("Paris-Lille-3D (HDL-32E, 144M pts, CC BY-NC-ND 3.0)")]
        D2[("YEG3D (HESAI XT32M1X, 672.3M header pts, CC BY 4.0)")]
        D3[("Paris-CARLA-3D (HDL-32E, 3.0 GB PLY, CC BY-NC-ND 3.0)")]
        D4[("Future Benchmarks (PandaSet CC BY 4.0, SemanticKITTI)")]
    end

    subgraph S2["2. Stage 1-2: Ingestion, Coordinates, and Ground Truth"]
        I1["Read PLY (64-bit float coords) and LAS 1.2-1.4 Trajectories"]
        I2["Subtract Zone Offset; Assign Nearest Trajectory Sample as Origin"]
        I3["Range Cut (<= 20.0 m); Drop Exact Cross-Segment Duplicates (int64 keys)"]
        I4["Group Sign GT (5 cm voxel, 0.3 m link, >= 50 pts; YEG3D: 900 objects)"]
        I1 --> I2 --> I3 --> I4
    end

    subgraph S3["3. Stage 3: Calibration (Height and Intensity Scale)"]
        C1["Local Road Height per Sample (6 m radius, >= 50 road pts, 21-sample median)"]
        C2["Global Origin Adjustment Hc = 2.24 m (range and angle only)"]
        C3{"Intensity LUT Mode"}
        C4["v1_frozen: Midpoint Quantile Match (caps 100..255 to 101..105)"]
        C5["v2 tail_preserve: Quantile 0..p99 + Linear Stretch to lut[255]=255"]
        C1 --> C2
        C1 --> C3
        C3 -->|"Frozen v1 default"| C4
        C3 -->|"v2 opt-in flag"| C5
    end

    subgraph S4["4. Stage 4: Tiled Detection, Clustering, and Features"]
        T1["150 m Square Core Tiles + 25 m Overlap (core-only ownership)"]
        T2["Height Band Filter (0.4 to 6.0 m above local road) at T = 60, 80, 101"]
        T3["0.1 m Voxel Thin + DBSCAN (eps = 0.3 m, min 10 pts)"]
        T4{"Size Gate (v1: <= 30k pts, <= 3.0 m XY/Z)"}
        T5["Feature Vectors: Base, 3D Context, Column/Ring, Scene-Relative"]
        T6["v2 Extra Features: Weinmann Eigenvalues, Plane RMSE, 3 cm Inliers, raw_sat"]
        T1 --> T2 --> T3 --> T4
        T4 -->|"Pass"| T5
        T5 -->|"--v2-features"| T6
    end

    subgraph S5["5. Stage 5: Spatial Cross-Validation and Modeling"]
        M1["7-Fold Leave-One-Zone-Out CV (outer 40 m leakage buffer)"]
        M2["Inner OOF Threshold Selection (v2 adds 40 m inner buffer; 0.01 grid)"]
        M3["Classifiers: Random Forest (300 trees, v1), ExtraTrees, HistGradientBoosting"]
        M4["Two Operating Points: Best-F1 and Recall at Train Precision >= 0.80"]
        M1 --> M2 --> M3 --> M4
    end

    subgraph S6["6. Stage 6: Suppression, Evaluation, and Reporting"]
        E1{"3D NMS Mode"}
        E2["v1 Fixed 0.5 m NMS (reports dup_tp)"]
        E3["v2 Extent-Aware 3D NMS (0.5..2.0 m)"]
        E4["Strict Label Score (majority Sign >= 50%), dup_tp, Wilson 95% CI"]
        E5["10,000-Resample Segment Bootstrap (--all-segments in v2) + 1.5 m Geo Match"]
        E6(["Relative Brightness Report (Not Retroreflectivity) + Diagnostics"])
        E1 -->|"Frozen v1"| E2
        E1 -->|"--extent-nms"| E3
        E2 --> E4
        E3 --> E4
        E4 --> E5 --> E6
    end

    D1 --> I1
    D2 --> I1
    D3 -.->|"pc3d_eval.py (v2 branch)"| I1
    D4 -.->|"Planned"| I1
    I3 --> C1
    I4 --> E4
    C4 --> T1
    C5 --> T1
    T5 --> M1
    T6 --> M1
    M4 --> E1

    classDef data fill:#e8f1fb,stroke:#1d4e89,stroke-width:2px,color:#0b1f33;
    classDef proc fill:#f4f6f8,stroke:#334e68,stroke-width:1.5px,color:#102a43;
    classDef dec fill:#fff4e0,stroke:#b45309,stroke-width:2px,color:#451a03;
    classDef v2 fill:#e6f6f4,stroke:#0f766e,stroke-width:2px,color:#042f2e;
    classDef out fill:#eef2ff,stroke:#3730a3,stroke-width:2px,color:#1e1b4b;

    class D1,D2,D3,D4 data;
    class I1,I2,I3,I4,C1,C2,C4,T1,T2,T3,T5,M1,M2,M3,M4,E2,E4,E5 proc;
    class C3,T4,E1 dec;
    class C5,T6,E3 v2;
    class E6 out;
```

---

## Frozen v1 Benchmark Results (`v1.0.0-frozen`)

Every number below is copied directly from committed reports in [results/v1_frozen/](https://github.com/VaibhavNagare-GIS/retroscan/tree/main/results/v1_frozen).

| Dataset and Experiment | Found / Total | Recall | Precision | F1 | FP | Key Details |
|---|---|---|---|---|---|---|
| **YEG3D Main (full, seed 0, best-F1)** | 742 / 900 | 82.4% | 89.5% | **85.8%** | 87 | 95% segment bootstrap F1: 83.6% to 88.0% (246 segments); 835 accepted (includes 6 duplicate TPs on large signs) |
| **YEG3D Main (full, seed 0, recall point)** | 774 / 900 | 86.0% | 82.8% | 84.4% | 161 | Best recall with training precision >= 0.80; 942 accepted |
| **YEG3D Rule Baseline** | 557 / 900 | 61.9% | 75.6% | 68.1% | 180 | Tuned rule grid, no ML; 738 accepted |
| **YEG3D E2 (Paris-Lille model, matched LUT)** | 305 / 900 | 33.9% | 95.6% | 50.0% | 14 | Cluster ROC AUC 0.959 to 0.990 across 7 zones; fixed `0.45` threshold did not transfer |
| **YEG3D E4 (raw intensity, no LUT)** | 757 / 900 | 84.1% | 89.3% | 86.6% | 91 | Side experiment (recall point: 783/900, R 87.0%, P 82.8%, F1 84.8%) |
| **Paris-Lille-3D (LOSO, best-F1)** | 90 / 138 | 65.2% | 78.3% | 71.1% | 25 | 3-seed spread: F1 70.9% +/- 0.4%; incidence trend removed by `cos(theta)^0.63` |
| **Paris-Lille-3D (LOSO, precision point)** | 76 / 138 | 55.1% | 87.4% | 67.6% | 11 | Best recall with training precision >= 0.80; 88 accepted |

### YEG3D Feature Ablations and Sensitivity Checks (each under 1 F1 point vs 85.8%)
- **Feature ablations (seed 0, best-F1)**: `base` F1 **76.4%** (631/900) -> `base+context` F1 **80.0%** (655/900) -> `full` F1 **85.8%** (742/900).
- **Seed stability (`full`, best-F1)**: seed 0 **85.8%**, seed 1 **86.1%**, seed 2 **86.2%**.
- **Secondary `1.5 m` geometry match (`full`, seed 0)**: best-F1 **773/900 (85.9%)**, recall point **808/900 (89.8%)**.
- **No intensity map (E4 raw)**: F1 **86.6%** (757/900, 91 FP).
- **Scanner height `Hc` sensitivity (+/- 0.4 m)**: run A F1 **86.1%** (748/900), run B F1 **86.2%** (745/900).
- **One fixed height per zone**: F1 **85.5%** (757/900, 114 FP).
- **Relaxed size gate (6 m, 100,000 pts)**: F1 **85.3%** (749/900); recall point **801/900 (89.0% recall, 93.0% geo match)**.
- **Extra lower thresholds (40 and 50)**: F1 **86.1%** (746/900, 87 FP).

---

## Known Limitations
- **Relative brightness only (no retroreflectometer ground truth)**: Neither Paris-Lille-3D nor YEG3D pairs mobile LiDAR scans with handheld retroreflectometer readings. Worn-sign classification against standards (ASTM D4956, IRC:67, MUTCD) remains untested.
- **Sensor saturation (corroborated by literature)**: In YEG3D, **42.1% to 66.9%** of sign points per zone sit at intensity `255` (median `255` in 6 of 7 zones). This matches findings from **ODOT SPR-799** (`FHWA-OR-RD-19-03` Vol II signs, via [ROSAP](https://rosap.ntl.bts.gov/)), which concluded that reliable traffic-sign retroreflectivity from mobile LiDAR was not feasible due to detector saturation. See [docs/RETROREFLECTOMETER_RESEARCH.md](https://github.com/VaibhavNagare-GIS/retroscan/blob/main/docs/RETROREFLECTOMETER_RESEARCH.md).
- **Dim-sign brightness scale**: The 130 low-brightness YEG3D signs (`refl_med <= 40`, 52.3% hit at best-F1) are measured on the **raw** YEG3D intensity scale (654 signs sit at `refl_med = 255` in `E1_full_seed0_signs_final.csv`).
- **Development-set optimism on Paris-Lille-3D**: Features were engineered while inspecting errors on Lille1, Lille2, and Paris.
- **No per-point sensor origin in YEG3D**: Range and angle use the nearest trajectory sample of a SLAM-merged cloud. Zone 1 has a degraded trajectory alignment (`median road distance 9.75 m` vs `3.00 to 3.25 m` in zones 2 to 7).
- **Unverified YEG3D metadata (`[U]`)**: Exact intensity normalization method is not specified in the dataset portal summary; header point count across the 7 zones is `672,265,626` (the source paper cites ~682 million; discrepancy `[U]`).

---

## Quickstart

### 1. Laptop Virtual Environment (Windows PowerShell, Python 3.14)
```powershell
git clone https://github.com/VaibhavNagare-GIS/retroscan.git
cd retroscan
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-laptop.txt
powershell -ExecutionPolicy Bypass -File .\testing\run_all_test_scripts.ps1
```

### 2. Lab PC Environment (Windows, Python 3.12.10, Application Control)
Always invoke `python -m pip` (bare `pip.exe` may be blocked) and use pinned wheels:
```powershell
python -m venv rsenv
.\rsenv\Scripts\python.exe -m pip install -r requirements-labpc.txt
```

### 3. Linux / Google Colab
```bash
python3 -m venv .venv && source .venv/bin/activate
python -m pip install -r requirements-laptop.txt
bash testing/run_all_test_scripts.sh
```
See [docs/COLAB_AND_DRIVE_GUIDE.md](https://github.com/VaibhavNagare-GIS/retroscan/blob/main/docs/COLAB_AND_DRIVE_GUIDE.md) for Google Drive workflows.

---

## Active Branches and Contribution Workflow
- `main` (`v1.0.0-frozen`): immutable v1 baseline and documentation. Never push experimental code directly to `main`.
- `fix/audit-bugs`: permanent bug fixes behind opt-in flags preserving frozen v1 defaults (`--lut-mode tail_preserve`, `--inner-buffer`, `--extent-nms`, `--all-segments`, overflow-proof structured `int64` keys).
- `feat/v2-pipeline`: Weinmann/plane-inlier v2 features (`features_v2.py`), fast YEG3D v2 benchmark runner, Paris-CARLA-3D evaluator, and `pytest` regression suite.
- Use `feat/`, `fix/`, or `chore/` branches and open pull requests with updated tests, docs, and `CHANGELOG.md`.

---

## Data Governance and Repository Structure
No raw point cloud data is stored or redistributed in this repository. For **CC BY-NC-ND 3.0** datasets (`Paris-Lille-3D`, `Paris-CARLA-3D`), only aggregate `.txt` reports, precision-recall curves (`step6_pr.csv`), and binned range tables (`median_reflectance_by_range.csv`) are committed; per-object centroid/detection CSVs are excluded. See [NOTICE](https://github.com/VaibhavNagare-GIS/retroscan/blob/main/NOTICE) and [docs/ZENODO_AND_CITATION_GUIDE.md](https://github.com/VaibhavNagare-GIS/retroscan/blob/main/docs/ZENODO_AND_CITATION_GUIDE.md).

- `src/retroscan/`: stage-by-stage Python scripts (`--selftest` built in) and `gt_signs_template.csv`
- `results/v1_frozen/`: immutable v1 summaries (YEG3D reports + ND-clean aggregate Paris-Lille-3D set)
- `docs/`: [PROTOCOL.md](https://github.com/VaibhavNagare-GIS/retroscan/blob/main/docs/PROTOCOL.md), [BUGS_AND_FIXES.md](https://github.com/VaibhavNagare-GIS/retroscan/blob/main/docs/BUGS_AND_FIXES.md), [DATASET_RESEARCH.md](https://github.com/VaibhavNagare-GIS/retroscan/blob/main/docs/DATASET_RESEARCH.md), [RETROREFLECTOMETER_RESEARCH.md](https://github.com/VaibhavNagare-GIS/retroscan/blob/main/docs/RETROREFLECTOMETER_RESEARCH.md), [ZENODO_AND_CITATION_GUIDE.md](https://github.com/VaibhavNagare-GIS/retroscan/blob/main/docs/ZENODO_AND_CITATION_GUIDE.md), [ARCHITECTURE_DOCUMENTATION.md](https://github.com/VaibhavNagare-GIS/retroscan/blob/main/docs/ARCHITECTURE_DOCUMENTATION.md), [COLAB_AND_DRIVE_GUIDE.md](https://github.com/VaibhavNagare-GIS/retroscan/blob/main/docs/COLAB_AND_DRIVE_GUIDE.md)
- `testing/`: cross-platform self-test runners (`ps1` and `sh`)
- `web/`: placeholder for static project showcase site

---

## Authors
1. **Vaibhav S. Nagare** (First author, maintainer) - Bharati Vidyapeeth Institute of Environment Education and Research (BVIEER), Pune, India (`vaibhavnagare20@gmail.com`)
2. **Dr. Aravinth R.** (Guide, mentor, second author) - BVIEER, Bharati Vidyapeeth (Deemed to be) University, Pune, India

## Citation
Use GitHub's "Cite this repository" button (backed by [CITATION.cff](https://github.com/VaibhavNagare-GIS/retroscan/blob/main/CITATION.cff)) or cite:

```bibtex
@software{nagare2026retroscan,
  author       = {Nagare, Vaibhav S. and R., Aravinth},
  title        = {RetroScan: Road Sign Detection and Relative Brightness Reporting from Mobile LiDAR Point Clouds Using Random Forest},
  year         = {2026},
  version      = {1.0.0},
  publisher    = {GitHub / Zenodo},
  doi          = {10.5281/zenodo.20474887},
  url          = {https://github.com/VaibhavNagare-GIS/retroscan}
}
```
Note: check [docs/ZENODO_AND_CITATION_GUIDE.md](https://github.com/VaibhavNagare-GIS/retroscan/blob/main/docs/ZENODO_AND_CITATION_GUIDE.md) before citing `10.5281/zenodo.20474887` so the archived version matches `v1.0.0-frozen`. See [NOTICE](https://github.com/VaibhavNagare-GIS/retroscan/blob/main/NOTICE) for upstream dataset citations.

## License and AI Assistance Disclosure
- **Code**: Apache License 2.0 ([LICENSE](https://github.com/VaibhavNagare-GIS/retroscan/blob/main/LICENSE))
- **Documentation, tables, and figures**: CC BY 4.0
- **AI Assistance**: AI coding and writing assistants supported pipeline implementation, code auditing, and documentation review. All experiments, design choices, and reported numbers were verified by the authors against saved output files.

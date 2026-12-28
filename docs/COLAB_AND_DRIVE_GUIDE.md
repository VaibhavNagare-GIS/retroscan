# Google Colab Pro and Google Drive Guide

## 1. Verified Drive Layout (`MyDrive/retroscan/`)
From the Drive screenshot (2026-12-28):
- `MyDrive/retroscan/yeg3d_e2/` (matched-intensity `zone1..7_features.csv` and `zone1..7_signs.csv`)
- `MyDrive/retroscan/yeg3d_e2_raw/` (raw-intensity `zone1..7_features.csv`)
- `MyDrive/retroscan/ply/` (Paris-Lille-3D `.ply` files)
- `MyDrive/retroscan/work/` (Paris-Lille-3D cached features)
- `MyDrive/retroscan/pc3d/` (Paris-CARLA-3D `.ply` files)
- `MyDrive/retroscan/test/` (Dijon/Ajaccio unlabelled clouds)
- `MyDrive/retroscan/out_e2/`, `out_e2_raw/` (E2 outputs)

## 2. Compute Selection (Colab Pro)
- RetroScan (`RandomForest`, `ExtraTrees`, `HistGradientBoosting`, `DBSCAN`, `cKDTree`) is **CPU-only**.
- Select **Runtime -> Change runtime type -> CPU + High-RAM** instead of T4/L4/A100 GPUs to save compute units and avoid unnecessary GPU billing.

## 3. Connect VS Code / Antigravity to Colab Pro (Optional)
1. Install the official **Google Colab** extension (`Google.colab`) in VS Code / Extensions pane.
2. Open any `.ipynb` notebook, click **Select Kernel -> Colab -> Auto Connect**, and sign in with your Google account.
3. Note: Remote Colab cells execute in Google's cloud and do NOT see `D:\` directly; mount Google Drive for data.

## 4. One-Block Colab Cell: Run YEG3D v2 Fast Comparison
Run this in a Colab notebook after cloning or uploading `RetroScan_Repo` to `MyDrive/retroscan/RetroScan_Repo`:

```python
from google.colab import drive
drive.mount('/content/drive')

REPO = '/content/drive/MyDrive/retroscan/RetroScan_Repo'
MATCHED = '/content/drive/MyDrive/retroscan/yeg3d_e2'
RAW = '/content/drive/MyDrive/retroscan/yeg3d_e2_raw'
OUT = '/content/drive/MyDrive/retroscan/results_v2_fast'

!python "$REPO/experiments/colab_yeg3d_v2_fast.py" --selftest
!python "$REPO/experiments/colab_yeg3d_v2_fast.py" --matched-dir "$MATCHED" --raw-dir "$RAW" --out "$OUT"
!head -n 80 "$OUT/E1_v2_comparison.txt"
```

Expected output:
- `COLAB_YEG3D_V2_FAST SELFTEST OK`
- Comparison table covering `RF_v1_repro`, `RF_v2_raw_plus_ratios`, `ET_v2`, `HGB_v2`, and `Ensemble_v2`, plus saved CSVs in `results_v2_fast/`.
- Note: If trajectory `.las` files are not passed via `--root` and `--work`, the script prints an explicit `[WARNING]` that the Z3/Z6 40 m trajectory buffer was skipped.

## 5. One-Block Colab Cell: Paris-CARLA-3D Evaluation
```python
from google.colab import drive
drive.mount('/content/drive')

REPO = '/content/drive/MyDrive/retroscan/RetroScan_Repo'
PC3D = '/content/drive/MyDrive/retroscan/pc3d'
OUT = '/content/drive/MyDrive/retroscan/results_pc3d_v2'

!python "$REPO/experiments/pc3d_eval.py" --selftest
!python "$REPO/experiments/pc3d_eval.py" --pc3d-dir "$PC3D" --out "$OUT" --mode both --ref-hist "/content/drive/MyDrive/retroscan/pll3d_reflectance_hist.json"
!cat "$OUT/pc3d_summary.txt"
```

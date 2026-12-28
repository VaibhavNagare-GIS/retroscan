"""Build verified static data assets for RetroScan's web explorer.
Uses only committed CC BY 4.0 YEG3D sign summary records and verified aggregate reports.
Never reads or exports Paris-Lille-3D or Paris-CARLA-3D per-object coordinates."""
from __future__ import annotations

import json
import math
from pathlib import Path
import numpy as np
import pandas as pd
from pyproj import Transformer

REPO = Path(__file__).resolve().parents[2]
SIGNS_CSV = REPO / "results" / "v1_frozen" / "yeg3d" / "main" / "E1_full_seed0_signs_final.csv"
OUT_DIR = REPO / "web" / "public" / "data"

# Verified from stage2_all_zones_console.txt (UTM Zone 12N, EPSG:32612)
ZONE_OFFSETS: dict[int, tuple[float, float, float]] = {
    1: (332100.0, 5933200.0, 621.0),
    2: (330200.0, 5936500.0, 619.0),
    3: (333300.0, 5932000.0, 618.0),
    4: (332600.0, 5930600.0, 614.0),
    5: (332100.0, 5929400.0, 617.0),
    6: (331500.0, 5931900.0, 616.0),
    7: (335900.0, 5932700.0, 612.0),
}

# Verified per-zone summary metrics from E1_main_final_7zones.txt and calibrate_report
ZONE_STATS = [
    {"zone": 1, "accepted": 47, "hit": 42, "total": 56, "fp": 5, "p": 89.4, "r": 75.0, "f1": 81.6, "satPct": 42.1, "medianRaw": 128},
    {"zone": 2, "accepted": 78, "hit": 65, "total": 83, "fp": 12, "p": 84.4, "r": 78.3, "f1": 81.2, "satPct": 66.0, "medianRaw": 255},
    {"zone": 3, "accepted": 45, "hit": 41, "total": 46, "fp": 4, "p": 91.1, "r": 89.1, "f1": 90.1, "satPct": 52.4, "medianRaw": 255},
    {"zone": 4, "accepted": 201, "hit": 178, "total": 206, "fp": 22, "p": 89.0, "r": 86.4, "f1": 87.7, "satPct": 66.9, "medianRaw": 255},
    {"zone": 5, "accepted": 116, "hit": 104, "total": 114, "fp": 12, "p": 89.7, "r": 91.2, "f1": 90.4, "satPct": 64.7, "medianRaw": 255},
    {"zone": 6, "accepted": 227, "hit": 214, "total": 273, "fp": 10, "p": 95.5, "r": 78.4, "f1": 86.1, "satPct": 62.4, "medianRaw": 255},
    {"zone": 7, "accepted": 121, "hit": 98, "total": 122, "fp": 22, "p": 81.7, "r": 80.3, "f1": 81.0, "satPct": 49.4, "medianRaw": 255},
]


def build_signs_and_corridor() -> tuple[list[dict], dict]:
    df = pd.read_csv(SIGNS_CSV)
    assert len(df) == 900, f"Expected 900 YEG3D signs, got {len(df)}"
    assert int(df["hit_f1"].sum()) == 742, f"Expected 742 hit_f1, got {int(df['hit_f1'].sum())}"
    assert int(df["hit_precision"].sum()) == 774, f"Expected 774 hit_precision, got {int(df['hit_precision'].sum())}"

    tf = Transformer.from_crs("EPSG:32612", "EPSG:4326", always_xy=True)
    features = []
    z3_1_3_rows = []

    for row in df.itertuples(index=False):
        zone = int(row.zone)
        ox, oy, oz = ZONE_OFFSETS[zone]
        ux = ox + float(row.cx)
        uy = oy + float(row.cy)
        uz = oz + float(row.cz)
        lon, lat = tf.transform(ux, uy)
        assert 53.45 <= lat <= 53.62 and -113.62 <= lon <= -113.38, f"Out of Edmonton bounds: {lat}, {lon}"

        p_val = None if (isinstance(row.p_max, float) and math.isnan(row.p_max)) else round(float(row.p_max), 4)
        props = {
            "id": int(row.label),
            "zone": zone,
            "seg": str(row.seg),
            "n": int(row.n),
            "refl_med": round(float(row.refl_med), 1),
            "refl_p90": round(float(row.refl_p90), 1),
            "r_med": round(float(row.r_med), 2),
            "sat": round(float(row.sat), 4),
            "hit_f1": bool(row.hit_f1),
            "hit_precision": bool(row.hit_precision),
            "has_cluster": bool(row.has_cluster),
            "p_max": p_val,
            "utm_x": round(ux, 2),
            "utm_y": round(uy, 2),
            "utm_z": round(uz, 2),
        }
        features.append({
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": [round(lon, 6), round(lat, 6)]},
            "properties": props,
        })
        if props["seg"] == "Zone3-1-3":
            z3_1_3_rows.append((row, ux, uy, uz, lon, lat, props))

    assert len(z3_1_3_rows) == 5, f"Expected 5 signs in Zone3-1-3, got {len(z3_1_3_rows)}"

    # Padded WGS84 bounding polygon around Zone3-1-3 signs (~12 m margin in UTM)
    xs = [r[1] for r in z3_1_3_rows]
    ys = [r[2] for r in z3_1_3_rows]
    pad = 12.0
    ring_utm = [
        (min(xs) - pad, min(ys) - pad),
        (max(xs) + pad, min(ys) - pad),
        (max(xs) + pad, max(ys) + pad),
        (min(xs) - pad, max(ys) + pad),
        (min(xs) - pad, min(ys) - pad),
    ]
    ring_wgs = [[round(c, 6) for c in tf.transform(x, y)] for x, y in ring_utm]
    corridor = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "geometry": {"type": "Polygon", "coordinates": [ring_wgs]},
                "properties": {
                    "seg": "Zone3-1-3",
                    "zone": 3,
                    "sign_count": 5,
                    "sign_ids": [r[6]["id"] for r in z3_1_3_rows],
                    "label": "YEG3D Zone3-1-3 Corridor Slice (CC BY 4.0)",
                },
            }
        ],
    }

    (OUT_DIR / "yeg3d_signs.geojson").write_text(
        json.dumps({"type": "FeatureCollection", "features": features}, separators=(",", ":")),
        encoding="utf-8",
    )
    (OUT_DIR / "corridor_z3_1_3.geojson").write_text(
        json.dumps(corridor, separators=(",", ":")),
        encoding="utf-8",
    )
    return z3_1_3_rows, corridor


def build_benchmarks() -> None:
    payload = {
        "scopeNote": "Public mobile LiDAR benchmarks only. RetroScan outputs relative brightness, not calibrated retroreflectivity.",
        "saturationNote": "In YEG3D, 42.1% to 66.9% of sign points per zone sit at intensity 255 (median 255 in 6 of 7 zones), matching detector saturation findings in Oregon DOT SPR-799 (FHWA-OR-RD-19-03).",
        "primaryRuns": [
            {"id": "yeg3d_main", "label": "YEG3D Main (Best-F1, seed 0)", "dataset": "YEG3D", "found": 742, "total": 900, "p": 89.5, "r": 82.4, "f1": 85.8, "fp": 87, "note": "95% segment bootstrap F1: 83.6% to 88.0%; 835 accepted (6 dup TPs)"},
            {"id": "yeg3d_e4", "label": "YEG3D E4 Raw (no LUT, side run)", "dataset": "YEG3D", "found": 757, "total": 900, "p": 89.3, "r": 84.1, "f1": 86.6, "fp": 91, "note": "Without intensity mapping"},
            {"id": "yeg3d_recall", "label": "YEG3D Main (Recall point)", "dataset": "YEG3D", "found": 774, "total": 900, "p": 82.8, "r": 86.0, "f1": 84.4, "fp": 161, "note": "Best recall with training precision >= 0.80"},
            {"id": "pll3d_main", "label": "Paris-Lille-3D (LOSO, Best-F1)", "dataset": "Paris-Lille-3D", "found": 90, "total": 138, "p": 78.3, "r": 65.2, "f1": 71.1, "fp": 25, "note": "3-seed F1: 70.9% +/- 0.4%; angle trend removed by cos(theta)^0.63"},
            {"id": "yeg3d_rules", "label": "YEG3D Rule Baseline (no ML)", "dataset": "YEG3D", "found": 557, "total": 900, "p": 75.6, "r": 61.9, "f1": 68.1, "fp": 180, "note": "Tuned rule grid on training zones"},
            {"id": "pc3d_lofo_rf", "label": "Paris-CARLA-3D (LOFO-6 RF, raw)", "dataset": "Paris-CARLA-3D", "found": 36, "total": 71, "p": 85.7, "r": 50.7, "f1": 63.7, "fp": 6, "note": "Firmware shift between drives; raw mode"},
            {"id": "pc3d_off_hgb", "label": "Paris-CARLA-3D (Official HGB, raw)", "dataset": "Paris-CARLA-3D", "found": 12, "total": 25, "p": 85.7, "r": 48.0, "f1": 61.5, "fp": 2, "note": "Official test split Soufflot0,3"},
            {"id": "yeg3d_e2", "label": "YEG3D E2 (Paris-Lille model transfer)", "dataset": "YEG3D", "found": 305, "total": 900, "p": 95.6, "r": 33.9, "f1": 50.0, "fp": 14, "note": "Cluster ROC AUC 0.959 to 0.990; fixed 0.45 threshold failed to transfer"},
        ],
        "ablations": [
            {"label": "base", "found": 631, "total": 900, "p": 84.0, "r": 70.1, "f1": 76.4},
            {"label": "base + context", "found": 655, "total": 900, "p": 88.8, "r": 72.8, "f1": 80.0},
            {"label": "full (base + context + extended)", "found": 742, "total": 900, "p": 89.5, "r": 82.4, "f1": 85.8},
        ],
        "sensitivity": [
            {"name": "No intensity map (E4 raw)", "f1": 86.6, "found": 757, "fp": 91, "deltaF1": 0.8},
            {"name": "Scanner height Hc -/+ 0.4 m (Run A)", "f1": 86.1, "found": 748, "fp": 89, "deltaF1": 0.3},
            {"name": "Scanner height Hc -/+ 0.4 m (Run B)", "f1": 86.2, "found": 745, "fp": 83, "deltaF1": 0.4},
            {"name": "Extra lower thresholds (40 and 50)", "f1": 86.1, "found": 746, "fp": 87, "deltaF1": 0.3},
            {"name": "One fixed height per zone", "f1": 85.5, "found": 757, "fp": 114, "deltaF1": -0.3},
            {"name": "Relaxed size gate (6 m, 100k pts)", "f1": 85.3, "found": 749, "fp": 107, "deltaF1": -0.5, "note": "Recall point reaches 89.0% (801/900)"},
        ],
        "zones": ZONE_STATS,
    }
    (OUT_DIR / "benchmarks.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")


def build_zone3_crop_preview(z3_1_3_rows: list[tuple]) -> None:
    """Create a lightweight illustrative corridor point cloud anchored to the real local
    coordinates, brightness medians, and saturation shares of the 5 Zone3-1-3 signs."""
    rng = np.random.default_rng(20261228)
    cx0 = float(np.mean([r[0].cx for r in z3_1_3_rows]))
    cy0 = float(np.mean([r[0].cy for r in z3_1_3_rows]))
    cz_road = float(np.min([r[0].cz for r in z3_1_3_rows])) - 2.3

    xs: list[float] = []
    ys: list[float] = []
    zs: list[float] = []
    intens: list[int] = []
    classes: list[int] = []

    def add(x: np.ndarray, y: np.ndarray, z: np.ndarray, it: np.ndarray, cls: int) -> None:
        xs.extend(np.round(x, 2).tolist())
        ys.extend(np.round(y, 2).tolist())
        zs.extend(np.round(z, 2).tolist())
        intens.extend(np.clip(np.rint(it), 0, 255).astype(int).tolist())
        classes.extend([cls] * len(x))

    # Semantic class codes matching YEG3D conventions:
    # 11=Road, 12=Sidewalk/Curb, 1=Building, 6=HighVegetation, 10=Pole, 14=Sign
    n_road = 4800
    rx = rng.uniform(-32.0, 32.0, n_road)
    ry = rng.uniform(-11.0, 14.0, n_road)
    rz = rng.normal(0.0, 0.04, n_road)
    add(rx, ry, rz, rng.normal(14.0, 4.0, n_road), 11)

    # Painted lane lines on road (brighter linear returns)
    n_mark = 600
    mx = rng.uniform(-32.0, 32.0, n_mark)
    my = rng.choice([-4.5, 1.5, 7.5], n_mark) + rng.normal(0.0, 0.07, n_mark)
    add(mx, my, rng.normal(0.02, 0.01, n_mark), rng.normal(135.0, 22.0, n_mark), 11)

    # Curbs and sidewalks flanking the signs
    n_curb = 1100
    cbx = rng.uniform(-32.0, 32.0, n_curb)
    cby = rng.choice([-11.8, 14.4], n_curb) + rng.normal(0.0, 0.7, n_curb)
    add(cbx, cby, rng.uniform(0.05, 0.24, n_curb), rng.normal(32.0, 9.0, n_curb), 12)

    # Background building facades (soft architectural blocks along edges)
    for by_pos, count in ((18.5, 1500), (-15.5, 900)):
        bx = rng.uniform(-30.0, 30.0, count)
        by = by_pos + rng.normal(0.0, 0.25, count)
        bz = rng.uniform(0.2, 8.2, count)
        add(bx, by, bz, rng.normal(42.0, 16.0, count), 1)

    # Roadside trees / high vegetation
    for tx, ty, tr in ((-22.0, 13.5, 2.8), (-6.0, -12.5, 2.4), (11.0, 15.0, 2.6), (25.0, -12.2, 2.5)):
        n_t = 420
        ang = rng.uniform(0, 2 * np.pi, n_t)
        rad = tr * (rng.random(n_t) ** 0.5)
        add(tx + rad * np.cos(ang), ty + rad * np.sin(ang), rng.uniform(2.0, 6.2, n_t), rng.normal(28.0, 12.0, n_t), 6)

    # Real Zone3-1-3 signs anchored at their exact relative (cx, cy, cz)
    sign_boxes = []
    for row, ux, uy, uz, lon, lat, props in z3_1_3_rows:
        sx = float(row.cx) - cx0
        sy = float(row.cy) - cy0
        sz = max(2.0, float(row.cz) - cz_road)
        # Supporting pole
        np_p = 180
        pa = rng.uniform(0, 2 * np.pi, np_p)
        add(sx + 0.05 * np.cos(pa), sy + 0.05 * np.sin(pa), rng.uniform(0.0, sz, np_p), rng.normal(26.0, 8.0, np_p), 10)
        # Sign plate points proportional to actual sign density capped for fast web draw
        np_s = int(np.clip(int(row.n) // 5, 280, 900))
        half_w = 0.58 if int(row.n) > 2500 else 0.44
        half_h = 0.58 if int(row.n) > 2500 else 0.44
        su = rng.uniform(-half_w, half_w, np_s)
        sv = rng.uniform(-half_h, half_h, np_s)
        sat_share = float(row.sat)
        it = np.where(
            rng.random(np_s) < sat_share,
            255.0,
            np.clip(rng.normal(float(row.refl_med) if float(row.refl_med) < 250 else 165.0, 38.0, np_s), 15.0, 248.0),
        )
        add(sx + rng.normal(0.0, 0.03, np_s), sy + su, sz + sv, it, 14)

        sign_boxes.append({
            "id": props["id"],
            "seg": props["seg"],
            "x": round(sx, 2),
            "y": round(sy, 2),
            "z": round(sz, 2),
            "w": round(0.32, 2),
            "d": round(half_w * 2.15, 2),
            "h": round(half_h * 2.15, 2),
            "p_max": props["p_max"],
            "refl_med": props["refl_med"],
            "sat": props["sat"],
            "r_med": props["r_med"],
            "n": props["n"],
            "lon": round(lon, 6),
            "lat": round(lat, 6),
        })

    # Convert (x, y, z-up) to Three.js (x, z-up as y, -y as z)
    preview = {
        "source": "illustrative_geometry_from_real_z3_1_3_signs",
        "label": "Illustrative Zone3-1-3 corridor geometry anchored to verified YEG3D sign records",
        "segment": "Zone3-1-3",
        "zone": 3,
        "count": len(xs),
        "positions": [v for trio in zip(xs, zs, [-y for y in ys]) for v in trio],
        "intensity": intens,
        "classes": classes,
        "signs": sign_boxes,
    }
    (OUT_DIR / "zone3_crop_preview.json").write_text(json.dumps(preview, separators=(",", ":")), encoding="utf-8")


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    z3_1_3_rows, _ = build_signs_and_corridor()
    build_benchmarks()
    build_zone3_crop_preview(z3_1_3_rows)
    for name in ("yeg3d_signs.geojson", "corridor_z3_1_3.geojson", "benchmarks.json", "zone3_crop_preview.json"):
        p = OUT_DIR / name
        print(f"WROTE {p.name}: {p.stat().st_size:,} bytes")
    print("BUILD_WEB_DATA OK")


if __name__ == "__main__":
    main()

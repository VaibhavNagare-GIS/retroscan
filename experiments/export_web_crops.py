"""Export a real CC BY 4.0 YEG3D segment PLY into the compact JSON format used by LidarCorridorViewer.
Read-only on original dataset folders. Preserves 100% of Sign (label 14) points and downsamples background.

Colab / Lab PC usage:
  python experiments/export_web_crops.py --ply /path/to/Zone3-1-3.ply --signs web/public/data/yeg3d_signs.geojson --out web/public/data/zone3_crop_preview.json --max-pts 24000
  python experiments/export_web_crops.py --selftest
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import tempfile
from pathlib import Path
import numpy as np

SRC = Path(__file__).resolve().parents[1] / "src" / "retroscan"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import yeg3d_io as IO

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


def infer_zone(segment_name: str) -> int:
    m = re.search(r"Zone(\d+)", segment_name, flags=re.IGNORECASE)
    if m:
        z = int(m.group(1))
        if z in ZONE_OFFSETS:
            return z
    return 3


def load_segment_signs(
    signs_geojson: Path | None,
    segment_name: str,
    zone: int,
    cx0: float,
    cy0: float,
    road_z: float,
) -> list[dict]:
    if not signs_geojson or not signs_geojson.exists():
        return []
    raw = json.loads(signs_geojson.read_text(encoding="utf-8"))
    is_utm = abs(cx0) > 1e5
    ox, oy, oz = ZONE_OFFSETS.get(zone, (0.0, 0.0, 0.0))

    boxes: list[dict] = []
    for feat in raw.get("features", []):
        props = feat.get("properties", {})
        if str(props.get("seg", "")) != segment_name:
            continue
        ux = float(props.get("utm_x", 0.0))
        uy = float(props.get("utm_y", 0.0))
        uz = float(props.get("utm_z", 0.0))
        sx = (ux if is_utm else ux - ox) - cx0
        sy = (uy if is_utm else uy - oy) - cy0
        sz = (uz if is_utm else uz - oz) - road_z
        n_pts = int(props.get("n", 0))
        half_span = 0.58 if n_pts > 2500 else 0.44
        coords = feat.get("geometry", {}).get("coordinates", [0.0, 0.0])
        boxes.append({
            "id": int(props.get("id", 0)),
            "seg": segment_name,
            "x": round(sx, 2),
            "y": round(sy, 2),
            "z": round(sz, 2),
            "w": round(0.32, 2),
            "d": round(half_span * 2.15, 2),
            "h": round(half_span * 2.15, 2),
            "p_max": props.get("p_max", None),
            "refl_med": float(props.get("refl_med", 0.0)),
            "sat": float(props.get("sat", 0.0)),
            "r_med": float(props.get("r_med", 0.0)),
            "n": n_pts,
            "lon": round(float(coords[0]), 6),
            "lat": round(float(coords[1]), 6),
        })
    return boxes


def export_segment(
    ply_path: Path,
    out_path: Path,
    segment_name: str,
    max_pts: int = 24000,
    seed: int = 42,
    signs_geojson: Path | None = None,
) -> dict:
    df = IO.read_ply(ply_path)
    if df.empty:
        raise ValueError(f"Empty PLY: {ply_path}")
    labels = df["label"].to_numpy(dtype=np.int32)
    xyz = df[["x", "y", "z"]].to_numpy(dtype=np.float64)
    inten = np.clip(np.rint(df["intensity"].to_numpy(dtype=np.float64)), 0, 255).astype(np.int32)

    sign_mask = labels == 14
    other_idx = np.flatnonzero(~sign_mask)
    sign_idx = np.flatnonzero(sign_mask)

    rng = np.random.default_rng(seed)
    budget_other = max(0, max_pts - len(sign_idx))
    if len(other_idx) > budget_other:
        other_idx = rng.choice(other_idx, size=budget_other, replace=False)
    keep = np.concatenate([sign_idx, other_idx])

    pts = xyz[keep]
    cls = labels[keep]
    it = inten[keep]

    # Center horizontally and place road baseline near z=0
    road_z = float(np.median(pts[cls == 11, 2])) if np.any(cls == 11) else float(np.percentile(pts[:, 2], 5))
    cx0 = float(np.mean(pts[:, 0]))
    cy0 = float(np.mean(pts[:, 1]))
    rel_x = np.round(pts[:, 0] - cx0, 2)
    rel_y = np.round(pts[:, 1] - cy0, 2)
    rel_z = np.round(pts[:, 2] - road_z, 2)

    # Convert (x, y, z-up) to Three.js (x, z-up as y, -y as z)
    positions = np.empty(len(keep) * 3, dtype=np.float64)
    positions[0::3] = rel_x
    positions[1::3] = rel_z
    positions[2::3] = -rel_y

    zone = infer_zone(segment_name)
    sign_boxes = load_segment_signs(signs_geojson, segment_name, zone, cx0, cy0, road_z)

    payload = {
        "source": "real_yeg3d_cc_by_4",
        "label": f"Real YEG3D {segment_name} LiDAR slice (CC BY 4.0, sign points preserved)",
        "segment": segment_name,
        "zone": zone,
        "count": int(len(keep)),
        "signPointsKept": int(len(sign_idx)),
        "positions": positions.tolist(),
        "intensity": it.tolist(),
        "classes": cls.tolist(),
        "signs": sign_boxes,
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
    return payload


def selftest() -> None:
    with tempfile.TemporaryDirectory() as td:
        root = IO.fake_root(td)
        ply = IO.seg_files(root, 1)[0]
        df = IO.read_ply(ply)
        s_df = df[df["label"] == 14]
        sx = float(s_df["x"].mean())
        sy = float(s_df["y"].mean())
        sz = float(s_df["z"].mean())
        is_utm = abs(float(df["x"].mean())) > 1e5
        ox, oy, oz = ZONE_OFFSETS[1]
        signs_path = Path(td) / "signs.geojson"
        signs_path.write_text(
            json.dumps({
                "type": "FeatureCollection",
                "features": [
                    {
                        "type": "Feature",
                        "geometry": {"type": "Point", "coordinates": [-113.524, 53.524]},
                        "properties": {
                            "id": 9001,
                            "seg": "Zone1-1-1",
                            "n": int(len(s_df)),
                            "p_max": 0.95,
                            "refl_med": 255.0,
                            "sat": 0.52,
                            "r_med": 8.4,
                            "utm_x": sx if is_utm else sx + ox,
                            "utm_y": sy if is_utm else sy + oy,
                            "utm_z": sz if is_utm else sz + oz,
                        },
                    }
                ],
            }),
            encoding="utf-8",
        )
        out = Path(td) / "crop.json"
        res = export_segment(ply, out, "Zone1-1-1", max_pts=2000, signs_geojson=signs_path)
        assert res["source"] == "real_yeg3d_cc_by_4"
        assert res["zone"] == 1
        assert res["count"] <= 2000
        assert res["signPointsKept"] > 0
        assert len(res["positions"]) == res["count"] * 3
        assert len(res["signs"]) == 1 and res["signs"][0]["id"] == 9001
        assert out.exists() and out.stat().st_size > 100
    print("EXPORT_WEB_CROPS SELFTEST OK")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ply", type=Path, help="Input YEG3D ASCII PLY segment file")
    ap.add_argument("--signs", type=Path, help="Optional path to yeg3d_signs.geojson to populate sign boxes")
    ap.add_argument("--out", type=Path, help="Output JSON file path")
    ap.add_argument("--segment", default="Zone3-1-3", help="Segment label")
    ap.add_argument("--max-pts", type=int, default=24000, help="Maximum total points")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()
    if args.selftest:
        selftest()
        return
    if not args.ply or not args.out:
        ap.error("--ply and --out are required unless --selftest is set")
    res = export_segment(args.ply, args.out, args.segment, args.max_pts, signs_geojson=args.signs)
    print(f"WROTE {args.out}: {res['count']} pts ({res['signPointsKept']} sign pts, {len(res['signs'])} boxes)")


if __name__ == "__main__":
    main()

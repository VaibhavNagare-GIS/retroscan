"""YEG3D stage 3: sensor height per zone and the label-free intensity match to the Paris-Lille-3D scale.
Reads only the small files stage 2 wrote (no points.dat), so it runs in seconds.
Height: median over road points (label 11) of (scanner height minus road point height). This is the only use of labels outside training.
Intensity: histogram match of all kept points of the zone(s) to the Paris-Lille-3D histogram (pll3d_reflectance_hist.json, 20 m cut).
Rule (frozen in plan section 4/7): if the 99th percentile differs by more than 20% between zones, one map per zone, else one global map.
  python yeg3d_calibrate.py --work D:\\retroscan\\yeg3d_work --hist D:\\retroscan\\pll3d_reflectance_hist.json
  python yeg3d_calibrate.py --selftest"""
import argparse, json, sys, tempfile
from pathlib import Path
import numpy as np, pandas as pd
import yeg3d_io as IO

HB = np.arange(-2, 8.0001, 0.01)
KEY = (1, 3, 5, 10, 20, 40, 60, 100, 150, 255)


def match(Hs, Ht):
    """Source histogram -> target scale by cumulative share (mid-point for ties). Same formula as retroscan_apply.fit_params."""
    cs, ct = (np.cumsum(Hs) - Hs / 2) / Hs.sum(), np.cumsum(Ht) / Ht.sum()
    return np.minimum(np.searchsorted(ct, cs), 255).astype(int)


def match_tail_preserve(Hs, Ht, anchor_q=0.99):
    """Piecewise map that preserves retroreflective tail dynamic range: quantile-match [0..src_p]
    to [0..tgt_p], then linearly stretch [src_p..255] onto [tgt_p..255] so 255 stays 255."""
    src_p = pct(Hs, anchor_q)
    tgt_p = pct(Ht, anchor_q)
    lut = match(Hs, Ht)
    if src_p < 255:
        lo = min(int(lut[src_p]), tgt_p) if src_p > 0 else 0
        tail = np.rint(np.linspace(lo, 255.0, 256 - src_p)).astype(int)
        lut[src_p:] = np.maximum(tail, lut[src_p - 1] if src_p > 0 else 0)
    lut = np.clip(np.maximum.accumulate(lut), 0, 255)
    lut[255] = 255
    return lut


def pct(H, q):
    return int(np.searchsorted(np.cumsum(H) / H.sum(), q))


def run(work, hist, zones=None, lut_mode="v1_frozen"):
    w = Path(work)
    zs = zones or sorted(int(p.name[4:]) for p in w.glob("zone*") if (p / "meta.json").exists())
    if not zs:
        sys.exit(f"no finished zones under {w} (stage 2 writes zoneN/meta.json)")
    tgt = IO.jload(hist)
    Ht = np.array(tgt["hist"], float)
    L = [f"Zones calibrated: {zs}", f"Target histogram: {hist} ({int(Ht.sum()):,} points, range cut in target: {tgt.get('rmax', 'NOT RECORDED: old file without a range cut, re-run pll3d_reflectance_hist.py')})"]
    (w / "calib").mkdir(exist_ok=True)
    H, height, ok = {}, {}, True
    for z in zs:
        zd = w / f"zone{z}"
        h = np.load(zd / "seg_hist.npy")
        H[z] = h.sum(0).astype(float)
        rh = np.load(zd / "road_height_hist.npy").astype(float)
        c = np.cumsum(rh) / rh.sum() if rh.sum() else None
        mid = (HB[:-1] + HB[1:]) / 2
        q = [float(mid[min(np.searchsorted(c, p), len(mid) - 1)]) for p in (.1, .5, .9)] if c is not None else [np.nan] * 3
        height[z] = dict(sensor_h=q[1], p10=q[0], p90=q[2], road_points=int(rh.sum()))
        good = (q[2] - q[0]) < 0.6                           # consistent geometry: 10th to 90th percentile within 0.6 m
        seg = pd.read_csv(zd / "segments.csv")
        seg.to_csv(w / "calib" / f"segments_zone{z}.csv", index=False)
        big = seg[seg.road_n >= 20_000]
        rr = (big.road_p50.max() / max(big.road_p50.min(), 1)) if len(big) > 1 else 1.0
        sat = float(H[z][255] / H[z].sum())
        sg = pd.read_csv(zd / "signs.csv")
        mm = lambda s_: f"{s_.min():.0f}/{s_.median():.0f}/{s_.max():.0f}"
        L.append(f"zone {z}: zone-wide height above road (information only) {q[1]:.2f} m (10th to 90th percentile {q[0]:.2f} to {q[2]:.2f}, {int(rh.sum()):,} road points) {'consistent' if good else 'NOT consistent: one zone-wide height does not fit, use yeg3d_ground.py (local height per trajectory sample)'}"
                 )
        L.append(f"   intensity p50/p90/p99/p99.9 {[pct(H[z], x) for x in (.5, .9, .99, .999)]}, share at 255 {sat:.2%}; per segment min/median/max: p50 {mm(seg.p50)}, p99 {mm(seg.p99)}, road median {mm(big.road_p50) if len(big) else 'n/a'} ({len(big)} segments with 20k+ road points)")
        L.append(f"   road median max/min over segments {rr:.2f}" + ("   <-- FLAG: road brightness differs between segments (advisory threshold 1.5): intensity may be normalised per segment, stop and decide" if rr > 1.5 else "   (same road material, so no sign of per-segment normalisation)"))
        L.append(f"   sign objects {len(sg)}, share of sign points at 255: {float((sg.sat * sg.n).sum() / max(sg.n.sum(), 1)):.1%}, median sign brightness {sg.refl_med.median():.0f}")
    p99 = {z: pct(H[z], .99) for z in zs}
    diff = (max(p99.values()) - min(p99.values())) / max(min(p99.values()), 1)
    mode = "per_zone" if diff > 0.20 and len(zs) > 1 else "global"
    Hg = sum(H.values())
    fn = match_tail_preserve if lut_mode == "tail_preserve" else match
    lut = {str(z): fn(H[z] if mode == "per_zone" else Hg, Ht).tolist() for z in zs}
    rising = all(np.all(np.diff(v) >= 0) for v in lut.values())
    ok &= rising
    L.append(f"p99 by zone {p99}, relative difference {diff:.0%} -> mode: {mode}, lut_mode: {lut_mode}" + (" (only one zone calibrated so far, decide the mode after all zones are done)" if len(zs) == 1 else ""))
    L.append(f"map is rising: {'PASS' if rising else 'FAIL'}")
    for z in zs:
        v = np.array(lut[str(z)])
        L.append(f"zone {z} raw intensity -> Paris-Lille scale: {dict((k, int(v[k])) for k in KEY)}; raw value that first reaches T=60/80/101: {[int(np.argmax(v >= t)) if (v >= t).any() else None for t in (60, 80, 101)]}")
    IO.jdump(height, w / "calib" / "height.json", indent=1)
    IO.jdump(dict(mode=mode, lut_mode=lut_mode, zones=lut, hist=str(hist)), w / "calib" / "lut.json")
    L.append("ALL CHECKS PASS" if ok else "AT LEAST ONE CHECK FAILED, see above")
    (w / "calib" / "calibrate_report.txt").write_text("\n".join(L))
    print("\n".join(L))
    return ok


def selftest():
    import yeg3d_convert as C
    d = tempfile.mkdtemp()
    root = IO.fake_root(d)
    for z in (1, 2):
        C.main(argparse.Namespace(root=str(root), work=d + "/work", zone=z, force=False))
    h = np.bincount(np.random.default_rng(0).geometric(0.08, 100000).clip(1, 255) - 1, minlength=256)
    IO.jdump(dict(hist=h.tolist(), points=int(h.sum()), rmax=20.0), d + "/t.json")
    assert run(d + "/work", d + "/t.json")
    hj = IO.jload(d + "/work/calib/height.json")
    lt = IO.jload(d + "/work/calib/lut.json")
    assert all(abs(v["sensor_h"] - 2.5) < 0.02 for v in hj.values()), hj      # fake scanner is 2.5 m above the fake road
    assert lt["mode"] == "global" and len(lt["zones"]) == 2
    assert match(np.ones(256), np.ones(256)).tolist() == list(range(256))     # identical histograms give the identity map
    tp_lut = match_tail_preserve(np.ones(256), np.r_[np.full(100, 10.0), np.zeros(156)])
    assert tp_lut[255] == 255 and np.all(np.diff(tp_lut) >= 0), tp_lut[-10:]
    print("CALIBRATE SELFTEST OK")


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        sys.exit(selftest())
    p = argparse.ArgumentParser()
    p.add_argument("--work", required=True); p.add_argument("--hist", required=True); p.add_argument("--zones", type=int, nargs="+")
    p.add_argument("--lut-mode", dest="lut_mode", choices=["v1_frozen", "tail_preserve"], default="v1_frozen")
    a = p.parse_args()
    sys.exit(0 if run(a.work, a.hist, a.zones, a.lut_mode) else 1)

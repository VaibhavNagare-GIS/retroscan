"""YEG3D stage 3b: scanner height above the road under the vehicle, per trajectory sample (not one number per zone).
Stage 3 showed one zone-wide height does not fit (spread 1.5 to 2.5 m inside most zones): the trajectory height drifts against the point cloud or the road slopes.
For each trajectory sample: median of (z_origin - z) over road points (YEG3D label 11) within 6 m horizontally of that sample, then interpolated over
gaps and smoothed (rolling median of 21 samples, about 20 m). Stage 4 uses it as: height above road = z - (z_origin - H(sample)).
Reads points.dat (chunked), writes calib/ground_zoneN.npz (used later) and calib/ground_zoneN.csv (for a look).
  python yeg3d_ground.py --root D:\\retroscan\\YEG3D --work D:\\retroscan\\yeg3d_work
  python yeg3d_ground.py --selftest"""
import argparse, sys, tempfile
from pathlib import Path
import numpy as np, pandas as pd
import yeg3d_io as IO
from retroscan_apply import DT

ROAD_L, RH, WIN, MIN_N, BREAK = 11, 6.0, 21, 50, 50.0


def skey_rows(x, y, z):
    """Overflow-proof (N, 3) int64 cm keys from float32 local coordinates (works for arbitrary XY/Z spans and signs)."""
    xyz = np.column_stack([
        np.asarray(x, dtype="f4").astype("f8"),
        np.asarray(y, dtype="f4").astype("f8"),
        np.asarray(z, dtype="f4").astype("f8"),
    ])
    return np.rint(xyz * 100.0).astype("<i8")


SKEY_DT = np.dtype([("x", "<i8"), ("y", "<i8"), ("z", "<i8")])


def skey_void(rows):
    """Contiguous structured int64 view of (N, 3) <i8 rows for signed numeric sort/searchsorted/unique."""
    return np.ascontiguousarray(rows, dtype="<i8").view(SKEY_DT).ravel()


def skey(x, y, z):
    """Legacy 1D bit-packed key helper kept only for backward compatibility with old 1D ground_zone*.npz files."""
    c = np.rint(np.asarray([x, y, z], dtype="f4").astype("f8") * 100).astype(np.int64)
    return (c[0] << 40) | (c[1] << 20) | c[2]


def lookup_ground(keys, h, xo, yo, zo):
    """Look up smoothed local road height for origin points (xo, yo, zo).
    Supports both new (N, 3) int64 keys and legacy 1D packed int64 keys. Returns (h_vals, found_mask)."""
    if keys.ndim == 2:
        kv = skey_void(keys)
        qv = skey_void(skey_rows(xo, yo, zo))
    else:
        kv = keys
        qv = skey(xo, yo, zo)
    pos = np.minimum(np.searchsorted(kv, qv), len(kv) - 1)
    found = kv[pos] == qv
    return h[pos], found


def local_heights(pts_path, tl, chunk=5_000_000):
    """tl: (N,3) trajectory in local coordinates, in drive order. Returns DataFrame i, kx, ky, kz, n, h_raw, h_smooth."""
    tl32 = np.asarray(tl, dtype="f4")
    K = skey_rows(tl32[:, 0], tl32[:, 1], tl32[:, 2])
    mm = np.memmap(pts_path, DT, "r")
    ks, vs = [], []
    try:
        for i in range(0, len(mm), chunk):
            c = np.array(mm[i:i + chunk])
            c = c[c["class"] == ROAD_L]
            c = c[np.hypot(c["x"].astype("f8") - c["x_origin"], c["y"].astype("f8") - c["y_origin"]) <= RH]
            if len(c):
                ks.append(skey_rows(c["x_origin"], c["y_origin"], c["z_origin"]))
                vs.append(c["z_origin"].astype("f8") - c["z"])
    finally:
        del mm
    if not ks:
        sys.exit("no road points near the trajectory")
    ak = np.concatenate(ks, axis=0)
    g = pd.DataFrame({"kx": ak[:, 0], "ky": ak[:, 1], "kz": ak[:, 2], "v": np.concatenate(vs)}).groupby(["kx", "ky", "kz"]).v.agg(["median", "size"])
    d = pd.DataFrame({"i": np.arange(len(K)), "kx": K[:, 0], "ky": K[:, 1], "kz": K[:, 2]})
    d = d.join(g, on=["kx", "ky", "kz"]).rename(columns={"median": "h_raw", "size": "n"})
    d["n"] = d.n.fillna(0).astype(int)
    d.loc[d.n < MIN_N, "h_raw"] = np.nan
    step = np.r_[0.0, np.hypot(*np.diff(tl32[:, :2].astype("f8"), axis=0).T)]
    d["piece"] = np.cumsum(step > BREAK)                      # a jump in the trajectory starts a new piece: never interpolate or smooth across it
    parts = []
    for _, q in d.groupby("piece"):
        ok = q.h_raw.notna().to_numpy()
        if ok.any():
            f = np.interp(np.arange(len(q)), np.flatnonzero(ok), q.h_raw.to_numpy()[ok])
            parts.append(pd.Series(f, index=q.index).rolling(WIN, center=True, min_periods=1).median())
        else:
            parts.append(pd.Series(np.nan, index=q.index))
    d["h_smooth"] = pd.concat(parts)
    d["h_smooth"] = d.h_smooth.fillna(d.h_raw.median())       # a piece with no road at all gets the zone median
    return d


def run(root, work, zones):
    w = Path(work)
    (w / "calib").mkdir(exist_ok=True)
    out, L = {}, []
    for z in zones:
        zd = w / f"zone{z}"
        off = IO.jload(zd / "meta.json")["offset"]
        tl = IO.read_traj(IO.traj_path(root, z)) - off
        d = local_heights(zd / "points.dat", tl)
        d.to_csv(w / "calib" / f"ground_zone{z}.csv", index=False)
        u = d.groupby(["kx", "ky", "kz"], sort=False).h_smooth.mean().reset_index()
        karr = u[["kx", "ky", "kz"]].to_numpy(dtype="<i8")
        ord_ = np.argsort(skey_void(karr))
        np.savez(w / "calib" / f"ground_zone{z}.npz", keys=karr[ord_], h=u["h_smooth"].to_numpy()[ord_])
        r, s = d.h_raw.dropna(), d.h_smooth
        out[z] = float(s.median())
        L.append(f"zone {z}: trajectory pieces (jumps over {BREAK:.0f} m): {int(d.piece.max()) + 1}; {len(d)} samples, {len(r)} with 50+ road points; local height raw p5/p50/p95 {r.quantile(.05):.2f}/{r.median():.2f}/{r.quantile(.95):.2f}; "
                 f"smoothed min/median/max {s.min():.2f}/{s.median():.2f}/{s.max():.2f}; largest jump between neighbouring samples after smoothing {s.diff().abs().max():.2f} m")
    L.append(f"zone medians of the local height: { {z: round(v, 2) for z, v in out.items()} }, spread max-min {max(out.values()) - min(out.values()):.2f} m")
    if (w / "calib" / "hc.json").exists():
        (w / "calib" / "hc.json").unlink()
        L.append("note: calib/hc.json removed, it is recomputed from these heights at the next featurize (then re-featurize every zone with --force)")
    (w / "calib" / "ground_report.txt").write_text("\n".join(L))
    print("\n".join(L))


def selftest():
    d = tempfile.mkdtemp()
    n, rng = 60, np.random.default_rng(0)
    tl = np.c_[np.arange(n) * 1.0 + 100, np.full(n, 50.0), 70 + 0.02 * np.arange(n)]            # trajectory height drifts up 1.2 m
    truth = tl[:, 2] - 67.0                                                                       # road fixed at z 67: height above road = truth (2.5 to 3.7 m... from 3.0)
    rows = []
    for i in range(n):
        if 20 <= i < 26:
            continue                                                                              # gap with no road points: must be interpolated
        m = 400
        p = np.zeros(m, DT)
        p["x"] = tl[i, 0] + rng.uniform(-4, 4, m); p["y"] = tl[i, 1] + rng.uniform(-4, 4, m)      # all within 6 m horizontally
        p["z"] = 67.0 + rng.normal(0, .02, m)
        p["x_origin"], p["y_origin"], p["z_origin"] = tl[i]
        p["class"] = ROAD_L
        rows.append(p)
    far = np.zeros(300, DT)                                                                       # road point 12 m away at a different height: must be ignored (beyond 6 m)
    far["x"], far["y"], far["z"], far["class"] = 112.0, 62.0, 60.0, ROAD_L
    far["x_origin"], far["y_origin"], far["z_origin"] = tl[10]
    rows.append(far)
    np.concatenate(rows).tofile(d + "/points.dat")
    r = local_heights(d + "/points.dat", tl)
    err = np.abs(r.h_smooth.to_numpy() - truth)
    assert err[10:-10].max() < 0.05, err[10:-10].max()          # window edges are biased on a ramp, so only the inside is checked
    assert r.h_raw.isna().sum() == 6 and abs(r.h_raw[10] - truth[10]) < 0.05, "gap / far-point handling"
    tl2 = np.r_[np.c_[np.arange(30) + 100.0, np.full(30, 50.0), np.full(30, 69.5)], np.c_[np.arange(30) + 700.0, np.full(30, 50.0), np.full(30, 70.5)]]
    rows = []                                                                                      # two pieces 600 m apart: height 2.5 m in the first, 3.5 m in the second
    for i in range(60):
        p = np.zeros(300, DT)
        p["x"] = tl2[i, 0] + rng.uniform(-4, 4, 300); p["y"] = 50 + rng.uniform(-4, 4, 300); p["z"] = 67.0
        p["x_origin"], p["y_origin"], p["z_origin"] = tl2[i]
        p["class"] = ROAD_L
        rows.append(p)
    np.concatenate(rows).tofile(d + "/p2.dat")
    r2 = local_heights(d + "/p2.dat", tl2)
    assert r2.piece.max() == 1 and np.abs(r2.h_smooth.to_numpy() - np.r_[np.full(30, 2.5), np.full(30, 3.5)]).max() < 0.02, "smoothing crossed the jump"
    import yeg3d_convert as C
    root = IO.fake_root(d)
    for z in (1,):
        C.main(argparse.Namespace(root=str(root), work=d + "/w", zone=z, force=False))
    run(root, d + "/w", [1])
    with np.load(d + "/w/calib/ground_zone1.npz") as g:
        gv = g["h"]
        gk = g["keys"]
    assert abs(float(np.median(gv)) - 2.5) < 0.02
    assert gk.ndim == 2 and gk.shape[1] == 3
    assert np.array_equal(np.argsort(skey_void(gk), kind="mergesort"), np.arange(len(gk)))
    print("GROUND SELFTEST OK")


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        sys.exit(selftest())
    p = argparse.ArgumentParser()
    p.add_argument("--root", required=True); p.add_argument("--work", required=True); p.add_argument("--zones", type=int, nargs="+", default=[1, 2, 3, 4, 5, 6, 7])
    a = p.parse_args()
    run(str(IO.find_root(a.root)), a.work, a.zones)

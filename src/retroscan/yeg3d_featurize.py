"""YEG3D stage 4: clusters and features for one zone, with the frozen RetroScan chain (steps 2, 3, 5, 6 code, unchanged).
Before featurizing every point gets (a) its raw intensity mapped to the Paris-Lille-3D scale with the zone's map from lut.json and
(b) its scanner position moved so that 'height above road' is measured from the local road under the vehicle (yeg3d_ground.py):
z_origin_new = z_origin - (H_local(sample) - Hc). Hc is one constant for all zones (median of all local heights, saved in calib/hc.json);
it only affects the scanner position used for range and angles, not the height band, which becomes z minus the local road height.
The zone is cut into square map tiles (150 m, 25 m overlap), each tile is featurized on its own (memory), and a cluster is kept only in the tile whose
core holds its centre, so no cluster is counted twice. Tiles are by map position, so the order or jumps of the trajectory do not matter.
Brightness relative to the scene uses one zone-wide 90th percentile (voxels counted once, in their own tile).
  python yeg3d_featurize.py --root D:\\retroscan\\YEG3D --work D:\\retroscan\\yeg3d_work --zone 3
  python yeg3d_featurize.py --selftest"""
import argparse, contextlib, io, shutil, sys, tempfile, time
from pathlib import Path
import numpy as np, pandas as pd
from scipy.spatial import cKDTree
import yeg3d_io as IO
from yeg3d_ground import lookup_ground
import retroscan_audit as A, retroscan_step2 as S2, retroscan_step3 as S3, retroscan_step5 as S5, retroscan_step6 as S6
from retroscan_apply import DT

BINS = np.arange(0, 300.05, 0.1)


def get_hc(work, override=None):
    f = Path(work) / "calib" / "hc.json"
    if override is not None:
        return float(override)
    if f.exists():
        return IO.jload(f)["hc"]
    g = sorted((Path(work) / "calib").glob("ground_zone*.csv"))
    if len(g) < 7:
        sys.exit(f"only {len(g)} of 7 ground_zone*.csv files found: run yeg3d_ground.py for all zones first, or pass --hc")
    hc = float(np.median(np.concatenate([pd.read_csv(x).h_smooth.to_numpy() for x in g])))
    IO.jdump(dict(hc=hc, rule="median of the smoothed local scanner height over all samples of all zones"), f)
    return hc


def bucket(zd, bd, keys, h, lut, hc, TS, Mg, chunk=4_000_000, save_raw=False):
    """One pass over points.dat: intensity map, scanner position fix, write each point to every tile that needs it (its own and the neighbours within Mg)."""
    mm = np.memmap(zd / "points.dat", DT, "r")
    fh, rfh = {}, {}
    try:
        for i in range(0, len(mm), chunk):
            c = np.array(mm[i:i + chunk])
            hloc, found = lookup_ground(keys, h, c["x_origin"], c["y_origin"], c["z_origin"])
            if not found.all():
                sys.exit("a point's scanner position is not in the ground table (points.dat and ground_zone*.npz do not belong together)")
            raw_r = c["reflectance"].astype("f4").copy() if save_raw else None
            c["z_origin"] = (c["z_origin"].astype("f8") - (hloc - hc)).astype("f4")
            c["reflectance"] = lut[np.clip(np.rint(c["reflectance"]), 0, 255).astype(int)]
            x, y = c["x"].astype("f8"), c["y"].astype("f8")
            il, ih, jl, jh = (np.floor(v).astype(np.int64) for v in ((x - Mg) / TS, (x + Mg) / TS, (y - Mg) / TS, (y + Mg) / TS))
            E = lambda i_, j_: (i_ + 1000) * 100000 + (j_ + 1000)
            for q in np.unique(np.concatenate([E(il, jl), E(ih, jl), E(il, jh), E(ih, jh)])):
                ti, tj = int(q // 100000 - 1000), int(q % 100000 - 1000)
                m = (il <= ti) & (ti <= ih) & (jl <= tj) & (tj <= jh)
                if m.any():
                    if (ti, tj) not in fh:
                        fh[(ti, tj)] = open(bd / f"t{ti}_{tj}.dat", "ab")
                        if save_raw:
                            rfh[(ti, tj)] = open(bd / f"t{ti}_{tj}.raw.dat", "ab")
                    c[m].tofile(fh[(ti, tj)])
                    if save_raw:
                        raw_r[m].tofile(rfh[(ti, tj)])
            print(f"  bucket {min(i + chunk, len(mm)):,}/{len(mm):,}", flush=True)
    finally:
        for f in fh.values():
            f.close()
        for f in rfh.values():
            f.close()
        del mm


def feat_block(v, a, raw_refl=None):
    """Same chain as retroscan_apply.featurize, returning voxel brightness values. Optional raw_refl keeps pre-LUT intensity stats."""
    S2.SENSOR_H = S3.SENSOR_H = S5.SENSOR_H = A.SENSOR_H = a.sensor_h
    use_v2 = bool(getattr(a, "v2_features", False))
    with contextlib.redirect_stdout(io.StringIO()):
        try:
            hs = v["z"] - (v["z_origin"] - S2.SENSOR_H)
            tmin = min(a.ts)
            cand_m = (hs >= S2.HMIN) & (hs <= S2.HMAX) & (v["reflectance"] >= tmin)
            if not cand_m.any():
                return pd.DataFrame(), None
            C = S2.candidates(v, tmin, a.chunk)
            cand_raw = np.asarray(raw_refl, dtype="f4")[cand_m] if raw_refl is not None else None
            if cand_raw is not None and len(cand_raw) != len(C):
                raise ValueError(f"raw_refl alignment mismatch: {len(cand_raw)} vs {len(C)}")
        except ValueError:
            return pd.DataFrame(), None
        cloud = S5.build_ctx(v, a.vox, a.chunk)
        if cloud is None:
            return pd.DataFrame(), None
        parts = []
        for T in a.ts:
            if (C["reflectance"] >= T).sum() < 3:
                continue
            cl = S3.cluster(C, T, a.vox, a.eps, 10, raw_refl=cand_raw)
            if cl.empty:
                continue
            cl = cl.merge(S5.ctx_features(cl, cloud, T), on="cid", how="left")
            cl = cl.merge(S6.more_features(cl, cloud), on="cid", how="left")
            if use_v2:
                import features_v2 as F2
                cl = cl.merge(F2.v2_features_for_clusters(C, T, a.vox, a.eps, 10, cl), on="cid", how="left")
            parts.append(cl.assign(T=T))
    return (pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()), cloud


def run(a):
    w, zd = Path(a.work), Path(a.work) / f"zone{a.zone}"
    if (zd / f"features{a.tag}.csv").exists() and not a.force:
        print(f"zone {a.zone} features already done; use --force to redo")
        return
    meta = IO.jload(zd / "meta.json")
    lut = np.arange(256, dtype="f4") if a.lut == "identity" else np.array(IO.jload(w / "calib" / "lut.json")["zones"][str(a.zone)], "f4")
    with np.load(w / "calib" / f"ground_zone{a.zone}.npz") as g:
        keys, h = g["keys"], g["h"]
    save_raw = bool(getattr(a, "preserve_raw_stats", False) or getattr(a, "v2_features", False))
    if a.ground == "constant":
        h = np.full_like(h, np.median(h))                      # side experiment: one scanner height per zone, no local ground correction
    hc = get_hc(w, a.hc)
    a.sensor_h = hc
    S3.GATE_N, S3.GATE_XY, S3.GATE_Z = a.gate_n, a.gate_xy, a.gate_z
    TS, Mg = a.tile, a.margin
    bd = zd / f"tiles{a.tag}"
    if a.force and bd.exists():
        shutil.rmtree(bd)
    bd.mkdir(exist_ok=True)
    t0 = time.time()
    if not (bd / "bucket.done").exists():
        for f in bd.glob("*"):
            f.unlink()
        print(f"zone {a.zone}: Hc {hc:.2f} m, tiles of {TS:.0f} m with {Mg:.0f} m overlap", flush=True)
        bucket(zd, bd, keys, h, lut, hc, TS, Mg, save_raw=save_raw)
        (bd / "bucket.done").write_text("ok", encoding="utf-8")
    files = sorted(p for p in bd.glob("t*.dat") if not p.name.endswith(".raw.dat"))
    hist, out = np.zeros(len(BINS) - 1), []
    for n, p in enumerate(files):
        ti, tj = (int(t) for t in p.stem[1:].split("_"))
        fo, fh_ = bd / f"{p.stem}.csv", bd / f"{p.stem}.npy"
        if fo.exists():
            try:
                df = pd.read_csv(fo) if fo.stat().st_size > 2 else pd.DataFrame()
            except pd.errors.EmptyDataError:
                df = pd.DataFrame()
            hist += np.load(fh_)
        else:
            v = np.fromfile(p, DT)
            raw_p = bd / f"{p.stem}.raw.dat"
            raw_r = np.fromfile(raw_p, "f4") if (save_raw and raw_p.exists()) else None
            df, cloud = feat_block(v, a, raw_refl=raw_r)
            hh = np.zeros(len(BINS) - 1)
            if cloud is not None:
                core = (np.floor(cloud["x"] / TS) == ti) & (np.floor(cloud["y"] / TS) == tj)      # each voxel counted once, in its own tile
                hh = np.histogram(cloud["refl"][core], BINS)[0].astype(float)
            if len(df):
                df = df[(np.floor(df.cx / TS) == ti) & (np.floor(df.cy / TS) == tj)]
            np.save(fh_, hh)
            df.to_csv(fo, index=False)
            hist += hh
        out.append(df)
        print(f"  tile {n + 1}/{len(files)}: {len(df)} clusters, {time.time() - t0:.0f} s", flush=True)
    nonempty = [x for x in out if len(x)]
    if not nonempty or hist.sum() == 0:
        sg = pd.read_csv(zd / "signs.csv")
        pd.DataFrame().to_csv(zd / f"features{a.tag}.csv", index=False)
        IO.jdump(dict(zone=a.zone, clusters=0, sign_objects_scored=len(sg), scene_p90=None, hc=hc, ts=a.ts, vox=a.vox, eps=a.eps, tile=TS, margin=Mg,
                      seconds=round(time.time() - t0), clusters_that_are_signs=0, sign_objects_with_a_cluster=0,
                      gate_dropped_clusters=0, gate_dropped_sign_clusters=0, gate_dropped_sign_objects=0, gate_dropped_sign_objects_never_kept=0),
                 zd / f"features_meta{a.tag}.json", indent=1)
        shutil.rmtree(bd)
        print(f"zone {a.zone} done: 0 clusters")
        return
    df = pd.concat(nonempty, ignore_index=True)
    cdf = np.cumsum(hist) / hist.sum()
    sc = float(BINS[min(np.searchsorted(cdf, 0.9), len(BINS) - 2)] + 0.05)       # zone-wide 90th percentile of band voxel brightness
    df["rel_mean"], df["rel_p90"], df["scene_p90"] = df.refl_mean / sc, df.refl_p90 / sc, sc
    gate = df[df.e1.isna()]                                     # clusters over 30000 points or over 3 m wide or tall get no shape features (frozen size gate) and are dropped
    gate_sign = gate[S3.is_tp(gate)] if len(gate) else gate
    keep_cols = [c for c in ("T", "cx", "cy", "cz", "n", "x0", "x1", "y0", "y1", "zmin", "zmax", "maj_label", "maj_share") if c in gate_sign]
    gate_sign[keep_cols].assign(zone=a.zone).to_csv(zd / f"gate_dropped_sign_clusters{a.tag}.csv", index=False)
    df = df[df.e1.notna()].assign(zone=a.zone).reset_index(drop=True)
    df.to_csv(zd / f"features{a.tag}.csv.tmp", index=False)
    (zd / f"features{a.tag}.csv.tmp").replace(zd / f"features{a.tag}.csv")
    sg = pd.read_csv(zd / "signs.csv")
    tp = S3.is_tp(df)
    IO.jdump(dict(zone=a.zone, clusters=len(df), sign_objects_scored=len(sg), scene_p90=sc, hc=hc, ts=a.ts, vox=a.vox, eps=a.eps, tile=TS, margin=Mg,
                  seconds=round(time.time() - t0), clusters_that_are_signs=int(tp.sum()), sign_objects_with_a_cluster=int(df[tp].maj_label.nunique()),
                  gate_dropped_clusters=int(len(gate)), gate_dropped_sign_clusters=int(len(gate_sign)), gate_dropped_sign_objects=int(gate_sign.maj_label.nunique()),
                  gate_dropped_sign_objects_never_kept=int(len(set(gate_sign.maj_label) - set(df[tp].maj_label)))),
             zd / f"features_meta{a.tag}.json", indent=1)
    shutil.rmtree(bd)
    print(f"zone {a.zone} done: {len(df)} clusters, {df[tp].maj_label.nunique()} of {len(sg)} sign objects have at least one sign cluster, scene p90 {sc:.1f}, size gate dropped {len(gate_sign)} sign clusters ({len(set(gate_sign.maj_label) - set(df[tp].maj_label))} sign objects lost only because of it), {time.time() - t0:.0f} s")


def selftest():
    import yeg3d_convert as C, yeg3d_ground as G
    d = tempfile.mkdtemp()
    root = IO.fake_root(d)
    work = d + "/w"
    C.main(argparse.Namespace(root=str(root), work=work, zone=1, force=False))
    G.run(root, work, [1])
    IO.jdump(dict(mode="global", zones={"1": list(range(256))}), work + "/calib/lut.json")           # identity map
    a = argparse.Namespace(root=str(root), work=work, zone=1, force=False, hc=2.5, tag="", lut="matched", ground="local", gate_n=30000, gate_xy=3.0, gate_z=3.0, tile=50.0, margin=12.0, ts=[60, 80, 101], vox=0.1, eps=0.3, chunk=3_000_000)
    run(a)
    df = pd.read_csv(work + "/zone1/features.csv")
    sg = pd.read_csv(work + "/zone1/signs.csv")
    tp = df[S3.is_tp(df)]
    assert set(tp.maj_label) == set(sg.label), (set(tp.maj_label), set(sg.label))                  # all 3 signs found, incl. the one on the segment border and the ones near block edges
    for T, g in tp.groupby("T"):
        P = g[["cx", "cy", "cz"]].to_numpy()
        assert len(g) == g.maj_label.nunique(), f"a sign cluster was counted twice at T={T}"        # ownership rule: one cluster per sign and threshold
    assert df.scene_p90.nunique() == 1 and "rel_mean" in df
    assert "gate_dropped_sign_objects_never_kept" in IO.jload(work + "/zone1/features_meta.json")
    run(a)
    a.tag, a.gate_xy = "_g", 0.3                                                                  # a 0.3 m gate must drop every sign cluster and say so
    run(a)
    assert IO.jload(work + "/zone1/features_meta_g.json")["gate_dropped_sign_objects_never_kept"] == 3
    print("FEATURIZE SELFTEST OK")


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        sys.exit(selftest())
    p = argparse.ArgumentParser()
    p.add_argument("--root", required=True); p.add_argument("--work", required=True); p.add_argument("--zone", type=int, required=True)
    p.add_argument("--hc", type=float, help="override the common scanner height Hc (m); normally leave out"); p.add_argument("--force", action="store_true")
    p.add_argument("--tag", default="", help="suffix for a side experiment, e.g. _raw; output files get the suffix"); p.add_argument("--lut", choices=["matched", "identity"], default="matched", help="identity = no intensity match (E4)")
    p.add_argument("--ground", choices=["local", "constant"], default="local", help="constant = no local ground correction (side experiment)")
    p.add_argument("--gate-n", dest="gate_n", type=int, default=30000, help="size gate, frozen value 30000 points"); p.add_argument("--gate-xy", dest="gate_xy", type=float, default=3.0, help="frozen 3 m"); p.add_argument("--gate-z", dest="gate_z", type=float, default=3.0, help="frozen 3 m")
    p.add_argument("--tile", type=float, default=150.0); p.add_argument("--margin", type=float, default=25.0)
    p.add_argument("--ts", type=int, nargs="+", default=[60, 80, 101]); p.add_argument("--vox", type=float, default=0.1); p.add_argument("--eps", type=float, default=0.3)
    p.add_argument("--chunk", type=int, default=3_000_000)
    p.add_argument("--preserve-raw-stats", dest="preserve_raw_stats", action="store_true", help="compute raw_sat, raw_refl_mean, raw_refl_p90 before LUT mapping")
    p.add_argument("--v2-features", dest="v2_features", action="store_true", help="append Weinmann/plane-inlier v2 features and raw intensity stats")
    a = p.parse_args()
    a.root = str(IO.find_root(a.root))
    run(a)

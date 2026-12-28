"""YEG3D stage 2: convert one zone to the RetroScan layout. Read only on the dataset. Resumable per segment.
Per segment: read the ASCII PLY as 64-bit, subtract a zone offset, find the nearest trajectory sample (= scanner position),
keep points within 20 m of it, drop exact duplicates already kept from an earlier segment, save. Then per zone: cluster sign
points (label 14) into sign objects, drop fragments, write points.dat (layout of retroscan_apply.DT; class = YEG3D label,
signs = SIGN, label = 1000 + sign object id), signs.csv, segments.csv, meta.json, histograms for stage 3.
  python yeg3d_convert.py --root D:\\retroscan\\YEG3D --work D:\\retroscan\\yeg3d_work --zone 3
  python yeg3d_convert.py --selftest"""
import argparse, gc, json, os, shutil, sys, tempfile, time
from pathlib import Path
import numpy as np, pandas as pd
from scipy.spatial import cKDTree
import yeg3d_io as IO
from retroscan_apply import DT, RMAX, MIN_GT, components
from retroscan_step2 import SIGN

SIGN_L, ROAD_L, LINK, VOX = 14, 11, 0.3, 0.05      # YEG3D label numbers (class_label_map.json); sign linking distance; voxel for the clustering speed-up
HB = np.arange(-2, 8.0001, 0.01)                  # bins for (scanner height minus road point height), 1 cm


def keys(P, I):
    """Overflow-proof (N, 4) int64 keys [x_cm, y_cm, z_cm, I_int] for exact duplicate detection across any coordinate span."""
    if len(P) == 0:
        return np.zeros((0, 4), dtype="<i8")
    c = np.rint(np.asarray(P, dtype="f8") * 100.0).astype("<i8")
    ri = np.rint(np.asarray(I, dtype="f8")).astype("<i8").clip(0, 255)
    return np.column_stack([c, ri])


KEY4_DT = np.dtype([("x", "<i8"), ("y", "<i8"), ("z", "<i8"), ("i", "<i8")])


def kview(K):
    """Contiguous structured int64 view of (N, 4) <i8 keys for signed numeric row-wise isin/sort."""
    return np.ascontiguousarray(K, dtype="<i8").view(KEY4_DT).ravel()


def kbox(K):
    return (int(K[:, 0].min()), int(K[:, 0].max()), int(K[:, 1].min()), int(K[:, 1].max())) if len(K) else None


def link(P, dist=LINK, vox=VOX):
    """Connected components of points with linking distance `dist`. Points are first averaged per 5 cm voxel: raw pairs would
    explode on dense plates (thousands of points within 0.3 m of each other)."""
    if len(P) == 0:
        return np.zeros(0, int)
    q = np.floor((P - P.min(0)) / vox).astype(np.int64)
    u, inv = np.unique((q[:, 0] << 42) | (q[:, 1] << 21) | q[:, 2], return_inverse=True)
    inv = inv.ravel()
    cnt = np.bincount(inv)
    V = np.stack([np.bincount(inv, P[:, a]) / cnt for a in range(3)], 1)
    return components(V, dist)[inv]


def do_segment(path, z, root, tree, traj, off, sd):
    name = Path(path).stem
    if (sd / f"{name}.json").exists():
        return IO.jload(sd / f"{name}.json")
    t0 = time.time()
    df = IO.read_ply(path)
    n_all = len(df)
    P = np.c_[df.x.to_numpy() - off[0], df.y.to_numpy() - off[1], df.z.to_numpy() - off[2]]
    I = df.intensity.to_numpy()
    lab = df.label.to_numpy()
    if n_all and (lab != np.rint(lab)).any():
        raise ValueError(f"{name}: non-integer labels")
    lab = np.rint(lab).astype(np.int64)
    d, idx = tree.query(P, workers=-1)
    is14 = lab == SIGN_L
    sp = IO.sign_ply(root, z, name)
    n_sign_ply = IO.ply_header(sp)[1] if sp.exists() else 0
    np.savez(sd / f"{name}.sign14.npz", P=P[is14], d=d[is14])
    keep = d <= RMAX
    K = keys(P[keep], I[keep])
    ndup = 0
    if len(K):
        b, dup = kbox(K), np.zeros(len(K), bool)
        Kv = kview(K)
        for pj in sorted(sd.glob("*.json")):                  # earlier segments that touch this one
            o = IO.jload(pj)
            if o["name"] != name and o["box"] and not (o["box"][1] < b[0] or o["box"][0] > b[1] or o["box"][3] < b[2] or o["box"][2] > b[3]):
                Kj = np.load(sd / f"{o['name']}.keys.npy")
                if len(Kj):
                    m = (Kj[:, 0] >= b[0]) & (Kj[:, 0] <= b[1]) & (Kj[:, 1] >= b[2]) & (Kj[:, 1] <= b[3])
                    if m.any():
                        dup |= np.isin(Kv, kview(Kj[m]))
        ndup = int(dup.sum())
        sel = np.flatnonzero(keep)[~dup]
    else:
        sel = np.zeros(0, int)
    keep = np.zeros(n_all, bool)
    keep[sel] = True
    Kk = keys(P[keep], I[keep])
    a = np.zeros(int(keep.sum()), DT)
    for j, c in enumerate("xyz"):
        a[c] = P[keep, j]
        a[c + "_origin"] = traj[idx[keep], j] - off[j]
    a["reflectance"], a["class"] = I[keep], np.where(lab[keep] == SIGN_L, SIGN, lab[keep])
    err = max(float(np.abs(a[c].astype("f8") - P[keep, j]).max()) for j, c in enumerate("xyz")) if len(a) else 0.0
    Ik = np.clip(np.rint(I[keep]), 0, 255).astype(int)
    road = lab[keep] == ROAD_L
    hh = np.histogram((a["z_origin"] - a["z"])[road], HB)[0]
    np.save(sd / f"{name}.npy", a)
    np.save(sd / f"{name}.keys.npy", Kk[np.argsort(kview(Kk))] if len(Kk) else Kk)
    q = np.percentile(Ik, [50, 90, 99]) if len(Ik) else [0, 0, 0]
    rI = Ik[road]                                        # road is a stable material: its median per segment shows per-segment normalisation
    st = dict(name=name, n_all=n_all, n14=int(is14.sum()), n_sign_ply=int(n_sign_ply), n_cut=int(len(K)), n_dup=ndup, n_kept=int(len(a)),
              box=kbox(Kk), p50=float(q[0]), p90=float(q[1]), p99=float(q[2]), road_n=int(len(rI)), road_p50=float(np.median(rI)) if len(rI) else 0.0, sat=float((Ik == 255).mean()) if len(Ik) else 0.0,
              nonint=float((np.abs(I[keep] - np.rint(I[keep])) > 1e-6).mean()) if len(a) else 0.0, err_m=err,
              hist=np.bincount(Ik, minlength=256).tolist(), road_hist=hh.tolist(), sec=round(time.time() - t0, 1))
    IO.jdump(st, sd / f"{name}.json.tmp")
    os.replace(sd / f"{name}.json.tmp", sd / f"{name}.json")      # written last: a segment is done only when this exists
    print(f"  {name}: {n_all:,} points, {len(a):,} kept within {RMAX:.0f} m ({ndup:,} border duplicates dropped), {st['sec']} s", flush=True)
    return st


def main(a):
    a.root = str(IO.find_root(a.root))
    zd = Path(a.work) / f"zone{a.zone}"
    if (zd / "meta.json").exists() and not a.force:
        print(f"zone {a.zone} already done ({zd / 'meta.json'}); use --force to redo")
        return
    sd = zd / "seg"
    sd.mkdir(parents=True, exist_ok=True)
    traj = IO.read_traj(IO.traj_path(a.root, a.zone))
    off = (float(np.floor(traj[:, 0].min() / 100) * 100 - 100), float(np.floor(traj[:, 1].min() / 100) * 100 - 100), float(np.floor(traj[:, 2].min()) - 50))
    tl = traj - off
    tree = cKDTree(tl)
    files = IO.seg_files(a.root, a.zone)
    if not files:
        sys.exit(f"no segment PLY files found for zone {a.zone} under {a.root}")
    print(f"zone {a.zone}: {len(files)} segments, {len(traj)} trajectory samples, offset {off}", flush=True)
    st = [do_segment(p, a.zone, a.root, tree, traj, off, sd) for p in files]
    names = [s["name"] for s in st]
    # sign objects. (1) all label-14 points before the range cut, only to count objects beyond range
    Pall, dall = [], []
    for n in names:
        with np.load(sd / f"{n}.sign14.npz") as zf:          # closed at once: Windows refuses to delete a file that is still open
            Pall.append(zf["P"]); dall.append(zf["d"])
    Pall, dall = np.concatenate(Pall), np.concatenate(dall)
    ca = link(Pall)
    na, near = np.bincount(ca) if len(ca) else np.zeros(0, int), np.bincount(ca, dall <= RMAX) if len(ca) else np.zeros(0, int)
    obj_all, obj_beyond = int((na >= MIN_GT).sum()), int(((na >= MIN_GT) & (near == 0)).sum())
    # (2) in-range points kept in the cloud: these make the scored sign objects (same rule as retroscan_apply.load)
    arrs = [np.load(sd / f"{n}.npy", mmap_mode="r") for n in names]
    rows = [np.flatnonzero(x["class"] == SIGN) for x in arrs]
    P = np.concatenate([np.stack([np.asarray(x[c])[r] for c in "xyz"], 1) for x, r in zip(arrs, rows)]).astype("f8") if sum(map(len, rows)) else np.zeros((0, 3))
    segid = np.concatenate([np.full(len(r), i) for i, r in enumerate(rows)]) if len(rows) else np.zeros(0, int)
    R = np.concatenate([np.asarray(x["reflectance"])[r] for x, r in zip(arrs, rows)]) if len(P) else np.zeros(0)
    D = np.concatenate([np.sqrt(sum((np.asarray(x[c])[r].astype("f8") - np.asarray(x[c + "_origin"])[r]) ** 2 for c in "xyz")) for x, r in zip(arrs, rows)]) if len(P) else np.zeros(0)
    comp = link(P)
    cnt = np.bincount(comp) if len(comp) else np.zeros(0, int)
    small = cnt[comp] < MIN_GT if len(comp) else np.zeros(0, bool)
    o = pd.DataFrame(dict(comp=comp, seg=segid, x=P[:, 0], y=P[:, 1], z=P[:, 2], r=R, d=D))[~small]
    signs = o.groupby("comp").agg(n=("x", "size"), cx=("x", "mean"), cy=("y", "mean"), cz=("z", "mean"), refl_med=("r", "median"), r_med=("d", "median"),
                                  sat=("r", lambda s: float((s >= 255).mean())), seg=("seg", lambda s: names[int(s.mode().iloc[0])]))
    signs["refl_p90"] = o.groupby("comp").r.quantile(.9)
    signs = signs.reset_index()
    signs.insert(0, "label", 1000 + signs.comp)
    signs.drop(columns="comp").to_csv(zd / "signs.csv", index=False)
    # write points.dat: sign rows get their object label, fragments are removed from the cloud
    lab_of, k0, n_out, tmp = comp + 1000, 0, 0, zd / "points.dat.tmp"
    with open(tmp, "wb") as f:
        for x, r in zip(arrs, rows):
            x = np.array(x)
            lb = lab_of[k0:k0 + len(r)]
            x["label"][r] = lb
            drop = np.zeros(len(x), bool)
            drop[r[small[k0:k0 + len(r)]]] = True
            k0 += len(r)
            x = x[~drop]
            x.tofile(f)
            n_out += len(x)
    del arrs
    os.replace(tmp, zd / "points.dat")
    seg = pd.DataFrame([{k: v for k, v in s.items() if k not in ("hist", "road_hist", "box")} for s in st])
    seg["cx"] = [((s["box"][0] + s["box"][1]) / 200 if s["box"] else np.nan) for s in st]
    seg["cy"] = [((s["box"][2] + s["box"][3]) / 200 if s["box"] else np.nan) for s in st]
    seg.to_csv(zd / "segments.csv", index=False)
    np.save(zd / "seg_hist.npy", np.array([s["hist"] for s in st]))
    np.save(zd / "road_height_hist.npy", np.array([s["road_hist"] for s in st]).sum(0))
    bad = seg[seg.n14 != seg.n_sign_ply]
    m = dict(zone=a.zone, offset=off, segments=len(st), points_in_files=int(seg.n_all.sum()), points_within_range=int(seg.n_cut.sum()),
             border_duplicates_dropped=int(seg.n_dup.sum()), points_dat_rows=int(n_out), dtype=str(DT.descr), range_cut_m=RMAX, min_sign_points=MIN_GT,
             link_m=LINK, link_voxel_m=VOX, max_float32_error_m=float(seg.err_m.max()), nonint_intensity_share=float((seg.nonint * seg.n_kept).sum() / max(seg.n_kept.sum(), 1)),
             sign_points_label14=int(seg.n14.sum()), sign_points_in_sign_ply=int(seg.n_sign_ply.sum()), segments_label14_not_equal_sign_ply=bad.name.tolist(),
             sign_objects_before_cut=obj_all, sign_objects_beyond_range=obj_beyond, sign_objects_scored=len(signs),
             sign_fragments_dropped=int(len(cnt) - (cnt >= MIN_GT).sum()), rows_removed_as_fragments=int(small.sum()))
    IO.jdump(m, zd / "meta.json", indent=1)
    gc.collect()
    try:
        shutil.rmtree(sd)
    except OSError as e:                                       # results are already saved; only the temporary cache is left
        print(f"WARNING: could not delete {sd} ({e}). Delete that folder by hand to free disk space.")
    txt = [f"ZONE {a.zone} stage 2 report"] + [f"  {k}: {v}" for k, v in m.items()]
    ok = (m["max_float32_error_m"] < 1e-3, not bad.size, m["points_dat_rows"] == m["points_within_range"] - m["border_duplicates_dropped"] - m["rows_removed_as_fragments"])
    txt += [f"CHECK float32 error under 1 mm: {'PASS' if ok[0] else 'FAIL'}", f"CHECK label-14 points equal Sign.ply totals in every segment: {'PASS' if ok[1] else 'FAIL, see list above'}",
            f"CHECK row accounting: {'PASS' if ok[2] else 'FAIL'}"]
    (zd / "report.txt").write_text("\n".join(txt))
    print("\n".join(txt))


def selftest():
    d = tempfile.mkdtemp()
    root = IO.fake_root(d)
    a = argparse.Namespace(root=str(root), work=d + "/work", zone=1, force=False)
    main(a)
    m = IO.jload(f"{a.work}/zone1/meta.json")
    sg = pd.read_csv(f"{a.work}/zone1/signs.csv")
    assert m["border_duplicates_dropped"] > 0 and m["segments_label14_not_equal_sign_ply"] == [], m
    assert m["sign_objects_beyond_range"] == 1, m                        # the sign 30 m away
    assert m["sign_objects_scored"] == 3 and len(sg) == 3, (m, sg)         # in-range sign, border sign (one object), second-segment sign; the 20-point fragment is dropped
    assert m["sign_fragments_dropped"] == 1, m
    pts = np.fromfile(f"{a.work}/zone1/points.dat", DT)
    assert len(pts) == m["points_dat_rows"] and set(pts["label"][pts["class"] == SIGN]) == set(sg.label), "labels"
    assert abs(float(np.median(((pts["z_origin"] - pts["z"])[pts["class"] == 11]))) - 2.5) < 0.01
    assert (np.sqrt((pts["x"] - pts["x_origin"]) ** 2 + (pts["y"] - pts["y_origin"]) ** 2 + (pts["z"] - pts["z_origin"]) ** 2) <= RMAX + 1e-3).all()
    main(a)                                                                # second call must say "already done"
    a.zone = 2
    main(a)
    print("CONVERT SELFTEST OK", d)


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        sys.exit(selftest())
    p = argparse.ArgumentParser()
    p.add_argument("--root", required=True); p.add_argument("--work", required=True); p.add_argument("--zone", type=int, required=True)
    p.add_argument("--force", action="store_true", help="redo a finished zone")
    main(p.parse_args())

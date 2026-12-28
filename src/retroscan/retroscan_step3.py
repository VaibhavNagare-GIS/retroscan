"""RetroScan step 3: cluster the cached candidates, then evaluate with leave-one-section-out (LOSO).
Needs the cache from retroscan_step2.py (same --work-dir). The PLY files are not read again.
Colab: !python retroscan_step3.py --work-dir <work dir> --classes <ply dir>/classes.xml
"""
import argparse, glob, itertools, os, sys
import numpy as np, pandas as pd
from sklearn.cluster import DBSCAN
from sklearn.ensemble import RandomForestClassifier
from retroscan_audit import SENSOR_H
from retroscan_step2 import SIGN, BOARD, names_from_xml

# Rule grid. Ranges follow physical sign sizes. Values inside the grid are picked on the training sections only.
GRID = dict(nmin=(20, 40, 80), e1max=(0.9, 1.3, 2.0), e2min=(0.1, 0.2, 0.3), thick=(0.15, 0.3),
            hlow=(0.4, 1.0, 1.5), mean=(80, 100, 120))
FEAT = ["n", "e1", "e2", "e3", "nz", "zmin", "zmax", "refl_mean", "refl_p90", "sat", "r_med"]


# size gate for clusters that get shape features; the frozen values are the defaults, yeg3d_featurize can override them for a labelled side experiment
GATE_N, GATE_XY, GATE_Z = 30000, 3.0, 3.0

def cluster(C, T, vox, eps, nany, raw_refl=None):
    """Voxel-thin the points with reflectance >= T, DBSCAN the voxel centres, describe every cluster."""
    keep_t = C["reflectance"] >= T
    C = C[keep_t]
    rr_in = np.asarray(raw_refl, dtype="f8")[keep_t] if raw_refl is not None else None
    p = np.stack([C["x"], C["y"], C["z"]], 1).astype("f8")
    ijk = np.floor(p / vox).astype("i8")
    ijk -= ijk.min(0)
    n3 = ijk.max(0) + 1
    _, inv = np.unique((ijk[:, 0] * n3[1] + ijk[:, 1]) * n3[2] + ijk[:, 2], return_inverse=True)
    inv = inv.ravel()
    cnt = np.bincount(inv)
    cen = np.stack([np.bincount(inv, p[:, k]) / cnt for k in range(3)], 1)
    lab = DBSCAN(eps=eps, min_samples=3, n_jobs=-1).fit_predict(cen)[inv]     # ponytail: one DBSCAN per section, no windows; voxels keep it small
    k = lab >= 0
    r = np.sqrt(sum((C[a] - C[a + "_origin"]).astype("f8") ** 2 for a in "xyz"))
    data = {"cid": lab[k], "x": C["x"][k], "y": C["y"][k], "z": C["z"][k],
            "h": (C["z"] - (C["z_origin"] - SENSOR_H))[k], "refl": C["reflectance"][k],
            "label": C["label"][k], "cls": C["class"][k], "r": r[k],
            "xo": C["x_origin"][k], "yo": C["y_origin"][k], "zo": C["z_origin"][k]}
    if rr_in is not None:
        data["raw_refl"] = rr_in[k]
    d = pd.DataFrame(data)
    a = d.groupby("cid").agg(n=("x", "size"), zmin=("h", "min"), zmax=("h", "max"), refl_mean=("refl", "mean"),
                             r_med=("r", "median"), cx=("x", "mean"), cy=("y", "mean"), cz=("z", "mean"),
                             ox=("xo", "mean"), oy=("yo", "mean"), oz=("zo", "mean"),
                             x0=("x", "min"), x1=("x", "max"), y0=("y", "min"), y1=("y", "max"))
    m = (d.groupby(["cid", "label", "cls"]).size().rename("k").reset_index()
         .sort_values("k", ascending=False).drop_duplicates("cid").set_index("cid"))
    a["maj_label"], a["maj_class"], a["maj_share"] = m.label, m.cls, m.k / a.n    # ground truth, used for scoring only
    a = a[a.n >= nany]
    loose = (a.n <= GATE_N) & (np.hypot(a.x1 - a.x0, a.y1 - a.y0) <= GATE_XY) & ((a.zmax - a.zmin) <= GATE_Z)
    ds = d[d.cid.isin(a.index[loose])]
    f = {}
    for cid, g in ds.groupby("cid"):
        P = g[["x", "y", "z"]].to_numpy("f8")
        c = P - P.mean(0)
        _, v = np.linalg.eigh(c.T @ c / len(c))                       # columns: smallest variance first
        e = np.diff(np.percentile(c @ v, [1, 99], axis=0), axis=0)[0]  # robust extent along each axis
        f[cid] = (e[2], e[1], e[0], abs(v[2, 0]), v[0, 0], v[1, 0])    # largest, middle, thickness, |normal z|, normal x and y
    if f:
        a = a.join(pd.DataFrame(f, index=["e1", "e2", "e3", "nz", "nx", "ny"]).T)
        a = a.join(ds.groupby("cid").refl.quantile(0.9).rename("refl_p90"))
        a = a.join((ds.refl == 255).groupby(ds.cid).mean().rename("sat"))
        if rr_in is not None:
            a = a.join(ds.groupby("cid").raw_refl.mean().rename("raw_refl_mean"))
            a = a.join(ds.groupby("cid").raw_refl.quantile(0.9).rename("raw_refl_p90"))
            a = a.join((ds.raw_refl >= 255).groupby(ds.cid).mean().rename("raw_sat"))
    for col in FEAT + ["nx", "ny"]:
        if col not in a:
            a[col] = np.nan
    if rr_in is not None:
        for col in ("raw_refl_mean", "raw_refl_p90", "raw_sat"):
            if col not in a:
                a[col] = np.nan
    return a.reset_index()


def accept(df, t):
    # ponytail: nz <= 0.5 (plane within about 30 degrees of vertical) is a physical prior, not tuned
    return ((df.n >= t["nmin"]) & (df.e1 <= t["e1max"]) & (df.e2 >= t["e2min"]) & (df.e3 <= t["thick"])
            & (df.zmin >= t["hlow"]) & (df.refl_mean >= t["mean"]) & (df.nz <= 0.5))


def is_tp(df):
    return (df.maj_class == SIGN) & (df.maj_share >= 0.5)


def count(df, mask):
    """[accepted, traffic sign objects hit, false positives (strict), false positives (signboards ignored)]."""
    a = df[mask]
    tp, board = is_tp(a), (a.maj_class == BOARD) & (a.maj_share >= 0.5)
    return np.array([len(a), a[tp].maj_label.nunique(), len(a) - int(tp.sum()), len(a) - int(tp.sum()) - int(board.sum())])


def prf(c, nobj):
    hit, fp = c[1], c[2]
    return hit / max(hit + fp, 1), hit / max(nobj, 1), 2 * hit / max(2 * hit + fp + nobj - hit, 1)


def wilson(k, n, z=1.96):
    if n == 0:
        return 0.0, 0.0
    p, d = k / n, 1 + z * z / n
    h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (p + z * z / (2 * n)) / d - h, (p + z * z / (2 * n)) / d + h


def best(frames, secs, nobj, ts):
    top, arg = (-1.0, 0), None
    n = sum(nobj[s] for s in secs)
    for t in ts:
        for vals in itertools.product(*GRID.values()):
            th = dict(zip(GRID, vals), T=t)
            c = sum(count(frames[(s, t)], accept(frames[(s, t)], th)) for s in secs)
            sc = (2 * c[1] / max(2 * c[1] + c[2] + n - c[1], 1), -c[0])      # F1, then fewer detections
            if sc > top:
                top, arg = sc, th
    return arg


def rf_fold(frames, tr, te, t):
    X = pd.concat([frames[(s, t)] for s in tr]).dropna(subset=["e1"])
    if not is_tp(X).any():
        return np.zeros(4, int)
    rf = RandomForestClassifier(300, max_depth=12, class_weight="balanced", n_jobs=-1, random_state=0)
    rf.fit(X[FEAT], is_tp(X))
    f = frames[(te, t)]
    ok = f.e1.notna()
    pred = pd.Series(False, index=f.index)
    if ok.any():
        pred[ok] = rf.predict_proba(f.loc[ok, FEAT])[:, 1] >= 0.5          # ponytail: fixed 0.5 cut, no tuning on the test section
    return count(f, pred)


def fmt(c, nobj):
    p, r, f1 = prf(c, nobj)
    lo, hi = wilson(c[1], c[1] + c[2])
    return (f"accepted {c[0]:>5}  hit {c[1]:>3}/{nobj:<3}  FP {c[2]:>4} (signboards ignored {c[3]:>4})  "
            f"P {p:.1%} [{lo:.0%}-{hi:.0%}]  R {r:.1%}  F1 {f1:.1%}")


def main(a):
    nobj = (pd.read_csv(a.work + "/objects.csv").query(f"`class` == {SIGN}").groupby("dataset").size().to_dict())
    frames, rep = {}, []
    for n in a.names:
        C = None
        for T in a.ts:
            f = f"{a.work}/cache/{n}_clusters_T{T}_v{a.vox}_e{a.eps}.csv"
            if not os.path.exists(f):
                if C is None:
                    with np.load(glob.glob(f"{a.work}/cache/{n}_*_cand_t60.npz")[0]) as zf:
                        C = zf["cand"]
                print(f"clustering {n} T={T}", flush=True)
                cluster(C, T, a.vox, a.eps, a.nany).to_csv(f + ".tmp", index=False)
                os.replace(f + ".tmp", f)
            frames[(n, T)] = pd.read_csv(f).assign(section=n, T=T)
        del C
    names = names_from_xml(a.classes) if a.classes else {}
    pooled, rfp, acc = np.zeros(4, int), np.zeros(4, int), []
    rep.append("===== leave-one-section-out: rules tuned on the other two sections, scored on this one =====")
    for s in a.names:
        tr = [x for x in a.names if x != s]
        th = best(frames, tr, nobj, a.ts)
        fr = frames[(s, th["T"])]
        m = accept(fr, th)
        c = count(fr, m)
        crf = rf_fold(frames, tr, s, a.ts[0])
        pooled += c
        rfp += crf
        rep.append(f"\n{s} (train {tr}) rules {th}\n  RULES         {fmt(c, nobj[s])}\n  RANDOM FOREST {fmt(crf, nobj[s])}")
        t = fr[is_tp(fr)]
        rep.append(f"  funnel (traffic sign objects): total {nobj[s]} -> own a cluster {t.maj_label.nunique()} -> "
                   f"within size limits {t[t.e1.notna()].maj_label.nunique()} -> accepted {c[1]}")
        x = fr[m].assign(tp=is_tp(fr[m]), class_name=lambda d: d.maj_class.map(names))
        acc.append(x[["section", "cx", "cy", "cz", "n", "refl_mean", "maj_class", "class_name", "maj_share", "tp"]])
    n_all = sum(nobj[s] for s in a.names)
    rep.append("\n===== pooled held-out (each section scored with rules tuned on the other two) =====")
    rep.append("  RULES         " + fmt(pooled, n_all))
    rep.append("  RANDOM FOREST " + fmt(rfp, n_all))
    th = best(frames, a.names, nobj, a.ts)
    c = sum(count(frames[(s, th["T"])], accept(frames[(s, th["T"])], th)) for s in a.names)
    rep.append(f"\nin-sample reference (tuned on all three, OPTIMISTIC, do not report as a result): {th}\n  {fmt(c, n_all)}")
    pd.concat(acc).to_csv(a.work + "/step3_accepted.csv", index=False)
    txt = "\n".join(rep)
    with open(a.work + "/step3_report.txt", "w", encoding="utf-8") as fo:
        fo.write(txt)
    print(txt)
    return pooled


def selftest():
    """Fake scene: 6 bright signs, a bright wall, a van panel and a low panel per section. Signs must be found, rest rejected."""
    import tempfile, types
    d = tempfile.mkdtemp()
    os.makedirs(d + "/cache")
    dt = np.dtype([(k, "<f4") for k in ["x", "y", "z", "x_origin", "y_origin", "z_origin"]] +
                  [("reflectance", "u1"), ("label", "<u4"), ("class", "<u4")])
    rng = np.random.default_rng(0)

    def panel(cx, cy, z0, w, h, step, refl, label, cls):
        xs, zs = np.meshgrid(np.arange(cx - w / 2, cx + w / 2, step), np.arange(z0, z0 + h, step))
        a = np.zeros(xs.size, dt)
        a["x"], a["z"], a["y"] = xs.ravel(), zs.ravel(), cy + rng.normal(0, 0.01, xs.size)
        a["z_origin"], a["reflectance"], a["label"], a["class"] = 2.71, np.clip(refl + rng.normal(0, 10, xs.size), 0, 255), label, cls
        return a
    objs = []
    for s in ("A", "B", "C"):
        parts = [panel(-10 + 4 * i, 6, 2.0, 0.8, 0.8, 0.04, 150, 1000 + i, SIGN) for i in range(6)]
        parts += [panel(0, 12, 0.5, 30, 5, 0.1, 90, 2, 203000000), panel(5, 8, 0.6, 2.0, 1.2, 0.05, 130, 3, 303040302),
                  panel(-5, 7, 0.5, 0.5, 1.0, 0.04, 120, 4, 303020000)]
        np.savez(f"{d}/cache/{s}_999_cand_t60.npz", cand=np.concatenate(parts))
        objs += [(s, SIGN, 1000 + i) for i in range(6)]
    pd.DataFrame(objs, columns=["dataset", "class", "label"]).to_csv(d + "/objects.csv", index=False)
    df = pd.DataFrame({"maj_class": [SIGN, SIGN, BOARD, 1], "maj_share": [1, 1, 1, 1], "maj_label": [5, 5, 7, 9]})
    assert count(df, pd.Series(True, index=df.index)).tolist() == [4, 1, 2, 1]     # duplicates are not false positives
    pooled = main(types.SimpleNamespace(work=d, names=["A", "B", "C"], ts=[60, 101], vox=0.1, eps=0.3, nany=10, classes=None))
    assert pooled[1] >= 17 and pooled[2] <= 1, pooled      # at least 17 of 18 signs, at most 1 false positive
    print("SELFTEST OK")


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        sys.exit(selftest())
    p = argparse.ArgumentParser()
    p.add_argument("--work-dir", dest="work", required=True)
    p.add_argument("--names", nargs="+", default=["Lille1", "Lille2", "Paris"])
    p.add_argument("--ts", type=int, nargs="+", default=[60, 80, 101], help="brightness thresholds, each >= step 2 --tmin")
    p.add_argument("--vox", type=float, default=0.1)
    p.add_argument("--eps", type=float, default=0.3)
    p.add_argument("--nany", type=int, default=10, help="smallest cluster kept at all")
    p.add_argument("--classes", help="classes.xml, only to print class names")
    main(p.parse_args())

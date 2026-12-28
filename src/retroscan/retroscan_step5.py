"""RetroScan step 5: context features from ALL nearby points, a learned classifier, leave-one-section-out (LOSO).
Needs steps 2 and 3 in the same folder and the step 2 cache. Reads each PLY once more to build a thinned context cloud.
Colab: !python retroscan_step5.py --ply-dir <ply dir> --work-dir <work dir>
"""
import argparse, glob, os, sys
import numpy as np, pandas as pd
from scipy.spatial import cKDTree
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import roc_auc_score
from retroscan_audit import open_ply, SENSOR_H
from retroscan_step2 import local, names_from_xml, SIGN
from retroscan_step3 import cluster, is_tp, count, fmt, FEAT

CTX = ["cop", "beh", "frt", "face_p90", "face_mean", "face_bright"]    # voxels in the face plane / behind / in front, face brightness
BASE = FEAT + ["T"]
THR = np.round(np.arange(0.15, 0.9, 0.05), 2)


def vox_mean(P, vox, w=None):
    """Voxel means of rows P (n,k) with optional weights; returns (means, summed weights)."""
    ijk = np.floor(P[:, :3] / vox).astype("i8")
    ijk -= ijk.min(0)
    n3 = ijk.max(0) + 1
    _, inv = np.unique((ijk[:, 0] * n3[1] + ijk[:, 1]) * n3[2] + ijk[:, 2], return_inverse=True)
    inv = inv.ravel()
    w = np.ones(len(P)) if w is None else w
    cnt = np.bincount(inv, w)
    return np.stack([np.bincount(inv, P[:, k] * w) / cnt for k in range(P.shape[1])], 1), cnt


def build_ctx(v, vox, chunk):
    """All points 0.2 to 7 m above the sensor-based ground, any reflectance, thinned to voxels. Cached by the caller."""
    out = []
    for i in range(0, len(v), chunk):
        print(f"  context {i // chunk + 1}/{-(-len(v) // chunk)}", flush=True)
        s = v[i:i + chunk]
        h = s["z"] - (s["z_origin"] - SENSOR_H)
        m = (h >= 0.2) & (h <= 7.0)
        if m.any():
            P = np.stack([s["x"][m], s["y"][m], s["z"][m], h[m], s["reflectance"][m]], 1).astype("f8")
            M, c = vox_mean(P, vox)
            out.append(np.c_[M, c])
    if not out:
        return None
    A = np.concatenate(out)
    M, c = vox_mean(A[:, :5], vox, A[:, 5])      # merge voxels that were split across chunks
    return {k: M[:, i].astype("f4") for i, k in enumerate(["x", "y", "z", "h", "refl"])} | {"n": c.astype("f4")}


def ctx_features(cl, cloud, T, W=0.9, R=1.6):
    """For each cluster with a plane: counts of context voxels in the face plane, behind it (wall?), in front of it."""
    xyz = np.stack([cloud["x"], cloud["y"], cloud["z"]], 1)
    tree, refl, rows = cKDTree(xyz), cloud["refl"], []
    for r in cl[cl.e1.notna()].itertuples():
        m = np.hypot(r.nx, r.ny)
        if m < 0.3:
            continue
        nh = np.array([r.nx / m, r.ny / m, 0.0])
        c = np.array([r.cx, r.cy, r.cz])
        if (np.array([r.ox, r.oy, r.oz]) - c) @ nh < 0:
            nh = -nh                                    # face the sensor
        idx = tree.query_ball_point(c, R)
        if not idx:
            continue
        rel = xyz[idx] - c
        d, a, b = rel @ nh, rel @ np.array([-nh[1], nh[0], 0.0]), rel[:, 2]
        w = (np.abs(a) <= W) & (np.abs(b) <= W)
        cop = w & (np.abs(d) <= 0.1)
        rc = refl[idx][cop]
        rows.append((r.cid, cop.sum(), (w & (d < -0.15) & (d >= -0.8)).sum(), (w & (d > 0.15) & (d <= 1.0)).sum(),
                     np.percentile(rc, 90) if len(rc) else np.nan, rc.mean() if len(rc) else np.nan,
                     (rc >= T).mean() if len(rc) else np.nan))
    return pd.DataFrame(rows, columns=["cid"] + CTX).astype({"cid": "i8"})


def fit(df, cols):
    # ponytail: plain random forest, no tuning; the decision threshold is the only thing chosen (nested, below)
    return RandomForestClassifier(300, min_samples_leaf=3, class_weight="balanced_subsample", n_jobs=-1,
                                  random_state=0).fit(df[cols].fillna(-1).to_numpy(), is_tp(df))


def proba(rf, df, cols):
    return rf.predict_proba(df[cols].fillna(-1).to_numpy())[:, 1]


def detect(df, p, thr, rad=0.5, extent_aware=False):
    """Accept clusters with probability >= thr, strongest first, merging duplicates across thresholds T.
    Default extent_aware=False keeps frozen v1 fixed radius; extent_aware=True uses min(2.0, max(rad, 0.5*(e1_i + e1_j)))."""
    C, keep, mask = df[["cx", "cy", "cz"]].to_numpy(), [], np.zeros(len(df), bool)
    e1 = df["e1"].to_numpy("f8") if (extent_aware and "e1" in df.columns) else None
    for i in np.argsort(-p):
        if p[i] < thr:
            break
        if not keep:
            keep.append(i)
            mask[i] = True
            continue
        dists = np.linalg.norm(C[keep] - C[i], axis=1)
        if e1 is None:
            ok = dists.min() > rad
        else:
            ei = e1[i] if np.isfinite(e1[i]) else 0.0
            ek = np.where(np.isfinite(e1[keep]), e1[keep], 0.0)
            r_pair = np.minimum(2.0, np.maximum(rad, 0.5 * (ei + ek)))
            ok = bool((dists > r_pair).all())
        if ok:
            keep.append(i)
            mask[i] = True
    return pd.Series(mask, index=df.index)


def f1(c, n):
    return 2 * c[1] / max(2 * c[1] + c[2] + n - c[1], 1)


def pick_thr(tr, cols, nobj):
    """Out-of-fold probabilities inside the training sections, then the threshold with the best pooled F1."""
    oof = {s: proba(fit(pd.concat([tr[o] for o in tr if o != s]), cols), tr[s], cols) for s in tr}
    sc = {t: f1(sum(count(tr[s], detect(tr[s], oof[s], t)) for s in tr), sum(nobj[s] for s in tr)) for t in THR}
    return max(sc, key=sc.get)


def loso(frames, cols, nobj, names):
    pooled, res = np.zeros(4, int), {}
    for s in names:
        tr = {o: frames[o] for o in names if o != s}
        thr = pick_thr(tr, cols, nobj)
        p = proba(fit(pd.concat(tr.values()), cols), frames[s], cols)
        m = detect(frames[s], p, thr)
        c = count(frames[s], m)
        pooled += c
        res[s] = (thr, c, p, m)
    return pooled, res


def main(a):
    objs = pd.read_csv(a.work + "/objects.csv")
    nobj = objs[objs["class"] == SIGN].groupby("dataset").size().to_dict()
    frames, full = {}, {}
    for n in a.names:
        src = f"{a.ply}/{n}.ply"
        cache = f"{a.work}/cache/{n}_{os.path.getsize(src)}"
        C = cloud = None
        parts = []
        for T in a.ts:
            f = f"{cache}_feat_T{T}_v{a.vox}_e{a.eps}.csv"
            if not os.path.exists(f):
                if C is None:
                    with np.load(glob.glob(f"{a.work}/cache/{n}_*_cand_t60.npz")[0]) as zf:
                        C = zf["cand"]
                if cloud is None:
                    cf = f"{cache}_ctx_v{a.vox}.npz"
                    if not os.path.exists(cf):
                        print("building context cloud", n, flush=True)
                        v = open_ply(local(src, n)[0])
                        np.savez(cf + ".tmp.npz", **build_ctx(v, a.vox, a.chunk))
                        os.replace(cf + ".tmp.npz", cf)
                        del v
                    with np.load(cf) as zf:
                        cloud = {k: zf[k] for k in zf.files}
                print(f"clustering + context {n} T={T}", flush=True)
                cl = cluster(C, T, a.vox, a.eps, a.nany)
                cl.merge(ctx_features(cl, cloud, T), on="cid", how="left").to_csv(f + ".tmp", index=False)
                os.replace(f + ".tmp", f)
            parts.append(pd.read_csv(f).assign(section=n, T=T))
        del C, cloud
        full[n] = pd.concat(parts, ignore_index=True)
        frames[n] = full[n][full[n].e1.notna()].reset_index(drop=True)
    names = names_from_xml(a.classes) if a.classes else {}
    rep, allc = [], pd.concat(frames.values())
    rep.append("===== how well each feature separates traffic-sign clusters from the rest (AUC, 0.5 = useless) =====")
    rep.append("  ".join(f"{c} {roc_auc_score(is_tp(allc), allc[c].fillna(-1)):.2f}" for c in BASE + CTX))
    out = {}
    for tag, cols in (("base features", BASE), ("base + context features", BASE + CTX)):
        pooled, res = loso(frames, cols, nobj, a.names)
        out[tag] = res
        rep.append(f"\n===== LOSO, random forest, {tag}: threshold chosen inside the two training sections =====")
        for s in a.names:
            rep.append(f"{s:<7} thr {res[s][0]:.2f}  {fmt(res[s][1], nobj[s])}")
        rep.append(f"POOLED  {fmt(pooled, sum(nobj.values()))}")
    res = out["base + context features"]
    miss, acc = [], []
    for s in a.names:
        thr, c, p, m = res[s]
        df = frames[s].assign(p=p, tp=is_tp(frames[s]), class_name=lambda d: d.maj_class.map(names))
        acc.append(df[m][["section", "T", "cx", "cy", "cz", "n", "refl_mean", "p", "maj_class", "class_name", "tp"]])
        hit = set(df[m & df.tp].maj_label)
        for _, o in objs[(objs.dataset == s) & (objs["class"] == SIGN)].iterrows():
            if o.label in hit:
                continue
            own = df[df.tp & (df.maj_label == o.label)]
            miss.append(dict(section=s, label=o.label, n=o.n, b60=o.b60, b101=o.b101, r_med=o.r_med, refl_p90=o.refl_p90,
                             owned_clusters=len(own), best_p=own.p.max() if len(own) else np.nan, best_n=own.n.max() if len(own) else np.nan))
    pd.concat(acc).to_csv(a.work + "/step5_accepted.csv", index=False)
    M = pd.DataFrame(miss, columns=["section", "label", "n", "b60", "b101", "r_med", "refl_p90", "owned_clusters", "best_p", "best_n"])
    M.to_csv(a.work + "/step5_missed.csv", index=False)
    rep.append(f"\n===== missed traffic signs ({len(M)}): why =====")
    rep.append(f"no cluster owns the sign: {int((M.owned_clusters == 0).sum())} | a cluster exists but the classifier gave it a low score: "
               f"{int((M.owned_clusters > 0).sum())}")
    rep.append("few bright points (b60 < 30): " + str(int((M.b60 < 30).sum())) + "  | b101 < 30: " + str(int((M.b101 < 30).sum())))
    imp = fit(pd.concat(frames.values()), BASE + CTX).feature_importances_
    rep.append("\nfeature importance (all sections, descriptive): " + ", ".join(
        f"{c} {i:.2f}" for c, i in sorted(zip(BASE + CTX, imp), key=lambda t: -t[1])[:10]))
    txt = "\n".join(rep)
    with open(a.work + "/step5_report.txt", "w", encoding="utf-8") as fo:
        fo.write(txt)
    print(txt)
    return out


def selftest():
    """Fake scene: pole-mounted bright signs vs bright patches on a wall. Context features must separate them."""
    import tempfile, types
    from retroscan_step2 import candidates
    d = tempfile.mkdtemp()
    os.makedirs(d + "/cache")
    cols = [("x", "float"), ("y", "float"), ("z", "float"), ("x_origin", "float"), ("y_origin", "float"), ("z_origin", "float"),
            ("GPS_time", "double"), ("reflectance", "uchar"), ("label", "uint"), ("class", "uint")]
    dt = np.dtype([(k, {"float": "<f4", "double": "<f8", "uchar": "u1", "uint": "<u4"}[t]) for k, t in cols])
    rng = np.random.default_rng(0)

    def panel(cx, cy, z0, w, h, step, refl, label, cls):
        xs, zs = np.meshgrid(np.arange(cx - w / 2, cx + w / 2, step), np.arange(z0, z0 + h, step))
        p = np.zeros(xs.size, dt)
        p["x"], p["z"], p["y"] = xs.ravel(), zs.ravel(), cy + rng.normal(0, 0.01, xs.size)
        p["z_origin"], p["reflectance"], p["label"], p["class"] = 2.71, np.clip(refl + rng.normal(0, 8, xs.size), 0, 255), label, cls
        return p
    objs = []
    for s in ("A", "B", "C"):
        parts = []
        for i in range(8):
            x = -14 + 4 * i
            parts.append(panel(x, 6, 2.0, 0.8, 0.8, 0.04, 150, 1000 + i, SIGN))                 # sign plate
            pole = np.zeros(300, dt)
            pole["x"], pole["y"], pole["z"] = x + rng.normal(0, .02, 300), 6.08 + rng.normal(0, .02, 300), rng.uniform(0.3, 2.0, 300)
            pole["z_origin"], pole["reflectance"], pole["label"], pole["class"] = 2.71, 20, 500 + i, 302030700
            parts.append(pole)
            parts.append(panel(x, 12, 2.0, 0.8, 0.8, 0.04, 150, 2, 203000000)[:])                # bright patch on the wall
        parts.append(panel(0, 12.1, 0.3, 34, 5.5, 0.1, 40, 3, 203000000))                         # the wall itself
        a = np.concatenate(parts)
        hdr = "ply\nformat binary_little_endian 1.0\nelement vertex %d\n" % len(a) + "".join(
            f"property {t} {k}\n" for k, t in cols) + "end_header\n"
        with open(f"{d}/{s}.ply", "wb") as fo:
            fo.write(hdr.encode() + a.tobytes())
        v = open_ply(f"{d}/{s}.ply")
        np.savez(f"{d}/cache/{s}_{os.path.getsize(f'{d}/{s}.ply')}_cand_t60.npz", cand=candidates(v, 60, 10 ** 6))
        objs += [(s, SIGN, 1000 + i, 0, 0, 0, 0) for i in range(8)]
    pd.DataFrame(objs, columns=["dataset", "class", "label", "n", "b60", "b101", "r_med"]).assign(refl_p90=100).to_csv(d + "/objects.csv", index=False)
    out = main(types.SimpleNamespace(ply=d, work=d, names=["A", "B", "C"], ts=[60, 101], vox=0.1, eps=0.3, nany=10, chunk=10 ** 6, classes=None))
    base = sum(c for _, c, _, _ in out["base features"].values())
    ctx = sum(c for _, c, _, _ in out["base + context features"].values())
    assert ctx[1] >= 22 and ctx[2] <= 2, ctx           # at least 22 of 24 signs, at most 2 false positives
    assert ctx[2] < base[2], (base, ctx)               # context features must cut false positives
    print("SELFTEST OK")
    return d


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        selftest()
        sys.exit(0)
    p = argparse.ArgumentParser()
    p.add_argument("--ply-dir", dest="ply", required=True)
    p.add_argument("--work-dir", dest="work", required=True)
    p.add_argument("--names", nargs="+", default=["Lille1", "Lille2", "Paris"])
    p.add_argument("--ts", type=int, nargs="+", default=[60, 80, 101])
    p.add_argument("--vox", type=float, default=0.1)
    p.add_argument("--eps", type=float, default=0.3)
    p.add_argument("--nany", type=int, default=10)
    p.add_argument("--chunk", type=int, default=3_000_000)
    p.add_argument("--classes", help="classes.xml, only to print class names")
    main(p.parse_args())

"""RetroScan apply: run the frozen RetroScan model on new clouds and score them. Reuses steps 2, 3, 5 and 6 unchanged.
  fit : label-free calibration of a new rig from development files (sensor height from road points, intensity histogram match)
  run : train on the three Paris-Lille-3D sections (cached features), detect on the new clouds, score.
        --kind pc3d  Paris-CARLA-3D files, scored with their labels (sign objects = clusters of semantic 12, 0.3 m linking)
        --kind pll   Paris-Lille-3D style test clouds without labels, scored against --gt csv (file,x,y,z,unsure,note)
Needs retroscan_audit/step2/step3/step5/step6.py in the same folder. Colab examples at the end of the chat message."""
import argparse, json, os, sys, types
import numpy as np, pandas as pd
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree
import retroscan_audit as A, retroscan_step2 as S2, retroscan_step3 as S3, retroscan_step5 as S5, retroscan_step6 as S6
from retroscan_step2 import SIGN

RMAX, MIN_GT, MATCH = 20.0, 50, 1.5     # range cut as in Paris-Lille-3D; minimum points of a scored sign object; match radius (m) for hand-made labels
DT = np.dtype([(k, "<f4") for k in ("x", "y", "z", "x_origin", "y_origin", "z_origin", "reflectance")] + [("label", "<u4"), ("class", "<u4")])
PC3D = dict(x_origin="x_lidar_position", y_origin="y_lidar_position", z_origin="z_lidar_position")


def read(path):
    A.NEED = []                                  # the new files have no label or class
    return A.open_ply(path)


def components(P, link):
    pr = cKDTree(P).query_pairs(link, output_type="ndarray")
    g = coo_matrix((np.ones(len(pr)), (pr[:, 0], pr[:, 1])), shape=(len(P), len(P)))
    return connected_components(g, directed=False)[1]


def load(path, kind, lut=None):
    """New file -> structured array in the layout of the pipeline, range-cut to 20 m. Returns (cloud, sign objects table, objects dropped as too small)."""
    v = read(path)
    out = np.zeros(len(v), DT)
    for k in ("x", "y", "z"):
        out[k] = v[k]
    for k in ("x_origin", "y_origin", "z_origin"):
        out[k] = v[PC3D[k] if kind == "pc3d" else k]
    I = np.asarray(v["intensity"]) if kind == "pc3d" else np.asarray(v["reflectance"])
    out["reflectance"] = lut[I] if (kind == "pc3d" and lut is not None) else I
    keep = np.sqrt(sum((out[a].astype("f8") - out[a + "_origin"]) ** 2 for a in "xyz")) <= RMAX
    skipped = 0
    if kind == "pc3d":
        idx = np.flatnonzero((np.asarray(v["semantic"]) == 12) & keep)
        comp = components(np.stack([out[a][idx] for a in "xyz"], 1).astype("f8"), 0.3)
        cnt = np.bincount(comp)
        out["label"][idx], out["class"][idx] = 1000 + comp, SIGN
        keep[idx[cnt[comp] < MIN_GT]] = False    # tiny fragments are not scored
        skipped = int((cnt < MIN_GT).sum())
    out = out[keep]
    s = pd.DataFrame(out[out["class"] == SIGN])
    gt = (s.assign(r=np.sqrt((s.x - s.x_origin) ** 2 + (s.y - s.y_origin) ** 2 + (s.z - s.z_origin) ** 2))
          .groupby("label").agg(n=("x", "size"), refl_med=("reflectance", "median"), refl_p90=("reflectance", lambda q: q.quantile(.9)),
                                r_med=("r", "median"), cx=("x", "mean"), cy=("y", "mean"), cz=("z", "mean")).reset_index()) if len(s) else pd.DataFrame()
    return out, gt, skipped


def featurize(v, a):
    """Same chain as steps 2, 3, 5, 6 for one cloud: candidates, clusters per threshold T, context and extra features, scene-normalised brightness."""
    S2.SENSOR_H = S3.SENSOR_H = S5.SENSOR_H = A.SENSOR_H = a.sensor_h
    try:
        C = S2.candidates(v, 60, a.chunk)
    except ValueError:
        return pd.DataFrame()
    cloud = S5.build_ctx(v, a.vox, a.chunk)
    sc = float(np.percentile(cloud["refl"], 90))
    parts = []
    for T in a.ts:
        if (C["reflectance"] >= T).sum() < 3:
            continue
        cl = S3.cluster(C, T, a.vox, a.eps, 10)
        if cl.empty:
            continue
        cl = cl.merge(S5.ctx_features(cl, cloud, T), on="cid", how="left")
        cl = cl.merge(S6.more_features(cl, cloud), on="cid", how="left")
        parts.append(cl.assign(T=T))
    if not parts:
        return pd.DataFrame()
    df = pd.concat(parts, ignore_index=True)
    df["rel_mean"], df["rel_p90"], df["scene_p90"] = df.refl_mean / sc, df.refl_p90 / sc, sc
    return df[df.e1.notna()].reset_index(drop=True)


def train(a):
    """Final model on all three Paris-Lille-3D sections, thresholds from out-of-fold training predictions (the step 6 recipe)."""
    frames, _ = S6.load(types.SimpleNamespace(ply=a.ply, work=a.work, names=a.names, ts=a.ts, vox=a.vox, eps=a.eps))
    objs = pd.read_csv(a.work + "/objects.csv")
    nobj = objs[objs["class"] == SIGN].groupby("dataset").size().to_dict()
    cols = S5.BASE + S5.CTX + S6.NEW
    oof = {x: S5.proba(S6.fit(pd.concat([frames[o] for o in frames if o != x]), cols), frames[x], cols) for x in frames}
    rf = S6.fit(pd.concat(frames.values()), cols)
    return rf, cols, (S6.choose(frames, oof, nobj, "f1", a.prec), S6.choose(frames, oof, nobj, "prec", a.prec))


def merge_gt(g, link=1.0):
    P = g[["x", "y", "z"]].to_numpy("f8")
    c = components(P, link)
    return pd.DataFrame([dict(x=P[c == k, 0].mean(), y=P[c == k, 1].mean(), z=P[c == k, 2].mean(), unsure=bool(g.unsure.iloc[c == k].all()))
                         for k in np.unique(c)])


def score_csv(df, m, g, seen):
    """Hand-made labels: a sign is hit if an accepted detection lies within MATCH m; detections near no label are false positives."""
    D = df[m][["cx", "cy", "cz"]].to_numpy()
    G = g[["x", "y", "z"]].to_numpy()
    dd = np.linalg.norm(G[:, None] - D[None], axis=2) if len(D) else np.full((len(G), 1), 1e9)
    hit = dd.min(1) <= MATCH
    tp_det = (dd.min(0) <= MATCH).sum() if len(D) else 0
    return g.assign(hit=hit, seen=seen), len(D), int(tp_det)


def report_csv(tag, g, acc, tp_det):
    s = g[~g.unsure]
    rl, rh = S3.wilson(int(s.hit.sum()), len(s))
    return (f"{tag:<9} labelled signs {len(s)} (+{int(g.unsure.sum())} unsure, {int(g[g.unsure].hit.sum())} hit)  hit {int(s.hit.sum())}/{len(s)} R {s.hit.mean() if len(s) else 0:.1%} [{rl:.0%}-{rh:.0%}]  "
            f"accepted {acc}  near a label {tp_det}  false {acc - tp_det}")


def run(a):
    if a.params:
        with open(a.params, encoding="utf-8") as f:
            P = json.load(f)
    else:
        P = {}
    a.sensor_h = P.get("sensor_h", a.sensor_h)
    lut = None if (a.no_lut or "lut" not in P) else np.array(P["lut"], "f4")
    rf, cols, thr = train(a)
    print(f"model trained on {a.names}; thresholds F1 point {thr[0]:.2f}, precision point {thr[1]:.2f}; sensor height {a.sensor_h:.2f} m; intensity match {'on' if lut is not None else 'off'}", flush=True)
    os.makedirs(a.out, exist_ok=True)
    pool, npool, lines = {"f1": np.zeros(4, int), "precision": np.zeros(4, int)}, 0, []
    gtall = pd.read_csv(a.gt) if a.gt else None
    if gtall is not None:                         # accept "dijon_9.ply" or "dijon_9", and yes/true for unsure
        gtall["file"] = gtall.file.astype(str).str.replace(".ply", "", regex=False).str.strip()
        gtall["unsure"] = gtall.unsure.astype(str).str.strip().str.lower().isin(["yes", "true", "1", "y"])
    for f in a.files:
        name = os.path.splitext(os.path.basename(f))[0]
        v, gt, skipped = load(f, a.kind, lut)
        df = featurize(v, a)
        lines.append(f"\n===== {name}: {len(v):,} points within {RMAX:.0f} m, {len(df)} clusters" + (f", {len(gt)} sign objects scored, {skipped} fragments under {MIN_GT} points dropped" if a.kind == "pc3d" else ""))
        if df.empty:
            lines.append("no candidates")
            continue
        p = S5.proba(rf, df, cols)
        npool += len(gt)
        for op, t in (("f1", thr[0]), ("precision", thr[1])):
            m = S5.detect(df, p, t)
            df[m].assign(p=p[m], op=op)[["op", "T", "cx", "cy", "cz", "n", "refl_mean", "p", "maj_class", "maj_label"]].to_csv(f"{a.out}/{name}_{op}_detections.csv", index=False)
            if a.kind == "pc3d":
                c = S3.count(df, m)
                pool[op] += c
                lines.append(f"{op:<9} thr {t:.2f}  {S6.fmt(c, len(gt))}")
                gt[f"hit_{op}"] = gt.label.isin(set(df[m & S3.is_tp(df)].maj_label))
            else:
                g = merge_gt(gtall[gtall.file == name])
                seen = np.array([(np.linalg.norm(df[["cx", "cy", "cz"]].to_numpy() - r, axis=1) <= MATCH).any() for r in g[["x", "y", "z"]].to_numpy()])
                gg, acc, tpd = score_csv(df, m, g, seen)
                gg.to_csv(f"{a.out}/{name}_{op}_labels_scored.csv", index=False)
                lines.append(report_csv(op, gg, acc, tpd) + f"  [{int(seen.sum())} of {len(g)} labelled signs had any candidate cluster nearby]")
        if a.kind == "pc3d":
            tp = df[S3.is_tp(df)]
            gt["seen"] = gt.label.isin(set(tp.maj_label))
            gt["p_max"] = gt.label.map(pd.Series(p[S3.is_tp(df).to_numpy()], index=tp.maj_label.to_numpy()).groupby(level=0).max())
            gt.to_csv(f"{a.out}/{name}_sign_objects.csv", index=False)
    if a.kind == "pc3d":
        lines.append(f"\n===== POOLED over {len(a.files)} files, {npool} sign objects")
        for op in pool:
            lines.append(f"{op:<9} {S6.fmt(pool[op], npool)}")
    txt = "\n".join(lines)
    print(txt)
    with open(f"{a.out}/summary.txt", "w", encoding="utf-8") as fo:
        fo.write(txt)


def fit_params(a):
    """Label-free except road points for the sensor height: height of the sensor above road points, and an intensity histogram match to Paris-Lille-3D."""
    Hs, hs = np.zeros(256), []
    for f in a.dev:
        v = read(f)
        keep = np.sqrt(sum((np.asarray(v[a_]).astype("f8") - np.asarray(v[a_ + "_lidar_position"])) ** 2 for a_ in "xyz")) <= RMAX
        Hs += np.bincount(np.asarray(v["intensity"])[keep], minlength=256)
        road = keep & (np.asarray(v["semantic"]) == 7)
        hs.append(float(np.median(np.asarray(v["z_lidar_position"])[road] - np.asarray(v["z"])[road])))
    Ht = np.zeros(256)
    for f in a.ref_ply:
        v = read(f)["reflectance"]
        for i in range(0, len(v), 5_000_000):
            Ht += np.bincount(np.clip(np.rint(np.asarray(v[i:i + 5_000_000])), 0, 255).astype(int), minlength=256)
    cs, ct = (np.cumsum(Hs) - Hs / 2) / Hs.sum(), np.cumsum(Ht) / Ht.sum()
    lut = np.minimum(np.searchsorted(ct, cs), 255).astype(float)
    with open(a.params, "w", encoding="utf-8") as fo:
        json.dump(dict(sensor_h=float(np.median(hs)), lut=lut.tolist(), dev=a.dev, per_file_height=hs), fo)
    print("sensor height per dev file (m):", np.round(hs, 2), "-> used:", round(float(np.median(hs)), 2))
    print("intensity -> reflectance match:", {int(k): int(lut[k]) for k in (1, 3, 5, 10, 20, 40, 60, 100, 150, 255)})


def synth(d, kind, labelled=True):
    """Fake street for the selftest: 8 sign plates on poles, bright patches on a wall, a road."""
    rng = np.random.default_rng(1)
    cols = ["x", "y", "z", "xo", "yo", "zo", "I", "sem"]
    rows = []

    def panel(cx, cy, z0, w, h, step, I, sem):
        xs, zs = np.meshgrid(np.arange(cx - w / 2, cx + w / 2, step), np.arange(z0, z0 + h, step))
        n = xs.size
        rows.append(np.c_[xs.ravel(), cy + rng.normal(0, .01, n), zs.ravel(), np.zeros(n), np.zeros(n), np.full(n, 2.71), np.clip(I + rng.normal(0, 8, n), 0, 255), np.full(n, sem)])
    for i in range(8):
        x = -14 + 4 * i
        panel(x, 6, 2.0, .8, .8, .04, 150, 12)
        rows.append(np.c_[x + rng.normal(0, .02, 300), 6.08 + rng.normal(0, .02, 300), rng.uniform(.3, 2, 300), np.zeros(300), np.zeros(300), np.full(300, 2.71), np.full(300, 20), np.full(300, 5)])
        panel(x, 12, 2.0, .8, .8, .04, 150, 1)
    panel(0, 12.1, .3, 34, 5.5, .1, 40, 1)
    xs, ys = np.meshgrid(np.arange(-14, 14, .1), np.arange(0, 12, .1))
    rows.append(np.c_[xs.ravel(), ys.ravel(), np.zeros(xs.size), np.zeros(xs.size), np.zeros(xs.size), np.full(xs.size, 2.71), np.full(xs.size, 10), np.full(xs.size, 7)])
    R = pd.DataFrame(np.concatenate(rows), columns=cols)
    names = (["x", "y", "z", "x_lidar_position", "y_lidar_position", "z_lidar_position", "intensity", "semantic"] if kind == "pc3d"
             else ["x", "y", "z", "x_origin", "y_origin", "z_origin", "reflectance"])
    types_ = ["float"] * 6 + (["uchar", "uint"] if kind == "pc3d" else ["float"])
    arr = np.zeros(len(R), np.dtype([(n, {"float": "<f4", "uchar": "u1", "uint": "<u4"}[t]) for n, t in zip(names, types_)]))
    for n, c in zip(names, cols):
        arr[n] = R[c].to_numpy()
    path = f"{d}/{kind}.ply"
    with open(path, "wb") as fo:
        fo.write(("ply\nformat binary_little_endian 1.0\nelement vertex %d\n" % len(arr) + "".join(f"property {t} {n}\n" for n, t in zip(names, types_)) + "end_header\n").encode() + arr.tobytes())
    return path


def selftest():
    d = S5.selftest()                                    # synthetic training sections A, B, C with caches
    base = dict(ply=d, work=d, names=["A", "B", "C"], ts=[60, 101], vox=.1, eps=.3, prec=.8, chunk=10 ** 6, sensor_h=2.71, params=None, no_lut=False, gt=None, out=d + "/out")
    a = types.SimpleNamespace(**base, kind="pc3d", files=[synth(d, "pc3d")])
    a.dev, a.ref_ply, a.params = a.files, [f"{d}/A.ply"], d + "/params.json"
    fit_params(a)
    with open(a.params, encoding="utf-8") as f:
        assert abs(json.load(f)["sensor_h"] - 2.71) < .05
    run(a)
    with open(a.out + "/summary.txt", encoding="utf-8") as f:
        pooled = f.read()
    assert "hit   " in pooled and "POOLED" in pooled
    p = synth(d, "pll")
    g = pd.DataFrame([dict(file="pll", x=-14 + 4 * i, y=6, z=2.4, unsure=False, note="") for i in range(8)])
    g.to_csv(d + "/gt.csv", index=False)
    b = types.SimpleNamespace(**base, kind="pll", files=[p]); b.gt = d + "/gt.csv"
    run(b)
    print("APPLY SELFTEST DONE", d)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["fit", "run", "selftest"])
    ap.add_argument("--dev", nargs="+"); ap.add_argument("--ref-ply", nargs="+", dest="ref_ply"); ap.add_argument("--params")
    ap.add_argument("--files", nargs="+"); ap.add_argument("--kind", choices=["pc3d", "pll"], default="pc3d"); ap.add_argument("--no-lut", action="store_true")
    ap.add_argument("--sensor-h", type=float, default=2.71, dest="sensor_h"); ap.add_argument("--gt")
    ap.add_argument("--ply-dir", dest="ply"); ap.add_argument("--work-dir", dest="work"); ap.add_argument("--out", default="out")
    ap.add_argument("--names", nargs="+", default=["Lille1", "Lille2", "Paris"]); ap.add_argument("--ts", type=int, nargs="+", default=[60, 80, 101])
    ap.add_argument("--vox", type=float, default=0.1); ap.add_argument("--eps", type=float, default=0.3); ap.add_argument("--prec", type=float, default=0.8)
    ap.add_argument("--chunk", type=int, default=3_000_000)
    a = ap.parse_args()
    {"fit": fit_params, "run": run, "selftest": lambda _: selftest()}[a.cmd](a)

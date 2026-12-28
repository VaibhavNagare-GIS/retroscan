"""RetroScan step 6: richer context features, scene-normalised brightness, feature ablation, PR curve, two operating points.
Needs the cache from retroscan_step5.py (same --work-dir). The PLY files are not read.
Colab: !python retroscan_step6.py --ply-dir <ply dir> --work-dir <work dir> --classes <ply dir>/classes.xml
"""
import argparse, os, sys
import numpy as np, pandas as pd
from scipy.spatial import cKDTree
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import roc_auc_score
from retroscan_step2 import SIGN, names_from_xml
from retroscan_step3 import is_tp, count, prf, wilson
from retroscan_step5 import BASE, CTX, proba, detect, THR

NEW = ["col_n", "col_above", "col_below", "col_cont", "ring_mean", "ring_n", "pl08", "li08", "pl20", "li20", "vt20", "rel_mean", "rel_p90"]
SWEEP = np.round(np.arange(0.05, 0.96, 0.05), 2)
ROAD, BUILDING = 202020000, 203000000


def shape(P):
    """Planarity, linearity, |normal z| of a point set."""
    if len(P) < 5:
        return np.nan, np.nan, np.nan
    w, v = np.linalg.eigh(np.cov(P.T))                  # ascending
    l3, l2, l1 = np.maximum(w, 0)
    return (l2 - l3) / max(l1, 1e-9), (l1 - l2) / max(l1, 1e-9), abs(v[2, 0])


def more_features(cl, cloud):
    """Label-free context: the vertical column through the cluster, the ring around its face, local shape at two scales."""
    xyz = np.stack([cloud["x"], cloud["y"], cloud["z"]], 1)
    t3, t2, h, refl, rows = cKDTree(xyz), cKDTree(xyz[:, :2]), cloud["h"], cloud["refl"], []
    for r in cl[cl.e1.notna()].itertuples():
        c = np.array([r.cx, r.cy, r.cz])
        ci = t2.query_ball_point(c[:2], 0.25)                # everything stacked above and below the face centre
        hc = h[ci]
        occ = np.unique(np.floor(hc / 0.2).astype(int)) if len(hc) else np.array([], int)
        need = np.arange(2, int((r.zmin - 0.1) / 0.2) + 1)   # 0.2 m height bins between the ground and the face
        i1 = np.array(t3.query_ball_point(c, 1.0), int)
        m = np.hypot(r.nx, r.ny) if r.nx == r.nx else 0
        ring = np.zeros(len(i1), bool)
        if m > 0.3 and len(i1):
            ring = np.abs((xyz[i1] - c) @ np.array([r.nx / m, r.ny / m, 0.0])) > 0.15
        s08 = shape(xyz[t3.query_ball_point(c, 0.8)])
        s20 = shape(xyz[t3.query_ball_point(c, 2.0)])
        rows.append((r.cid, len(ci), hc.max() - r.zmax if len(hc) else np.nan, r.zmin - hc.min() if len(hc) else np.nan,
                     np.isin(need, occ).mean() if len(need) else np.nan, refl[i1][ring].mean() if ring.any() else np.nan,
                     int(ring.sum()), s08[0], s08[1], s20[0], s20[1], s20[2]))
    return pd.DataFrame(rows, columns=["cid"] + NEW[:-2]).astype({"cid": "i8"})


def load(a):
    frames, diag = {}, []
    for n in a.names:
        cache = f"{a.work}/cache/{n}_{os.path.getsize(f'{a.ply}/{n}.ply')}"
        ctx = f"{cache}_ctx_v{a.vox}.npz"
        with np.load(ctx) as zf:
            sc = float(np.percentile(zf["refl"], 90))                  # label-free brightness reference of the scene
        parts = []
        for T in a.ts:
            f1_ = f"{cache}_feat_T{T}_v{a.vox}_e{a.eps}.csv"
            f2 = f"{cache}_feat2_T{T}_v{a.vox}_e{a.eps}.csv"
            if not os.path.exists(f1_):
                sys.exit("run retroscan_step5.py first")
            if not os.path.exists(f2):
                print(f"extra features {n} T={T}", flush=True)
                with np.load(ctx) as zf:
                    more_features(pd.read_csv(f1_), {k: zf[k] for k in zf.files}).to_csv(f2 + ".tmp", index=False)
                os.replace(f2 + ".tmp", f2)
            parts.append(pd.read_csv(f1_).merge(pd.read_csv(f2), on="cid", how="left").assign(section=n, T=T))
        df = pd.concat(parts, ignore_index=True)
        df["rel_mean"], df["rel_p90"], df["scene_p90"] = df.refl_mean / sc, df.refl_p90 / sc, sc
        frames[n] = df[df.e1.notna()].reset_index(drop=True)
        if os.path.exists(f"{cache}_b.npz"):
            with np.load(f"{cache}_b.npz") as B:
                for cid, lab in ((BUILDING, "building"), (ROAD, "road"), (SIGN, "traffic sign")):
                    if cid in B["cls"]:
                        h = B["H"][list(B["cls"]).index(cid)].sum(0).cumsum()
                        diag.append(f"  {n:<7} {lab:<13} p50 {int((h >= h[-1] * .5).argmax()):>3}  p90 {int((h >= h[-1] * .9).argmax()):>3}  "
                                    f"p99 {int((h >= h[-1] * .99).argmax()):>3}")
        diag.append(f"  {n:<7} scene p90 of all band voxels: {sc:.0f}")
    return frames, diag


def fit(df, cols, seed=0):
    return RandomForestClassifier(300, min_samples_leaf=3, class_weight="balanced_subsample", n_jobs=-1,
                                  random_state=seed).fit(df[cols].fillna(-1).to_numpy(), is_tp(df))


def fmt(c, n):
    P, R, F = prf(c, n)
    pl, ph = wilson(c[1], c[1] + c[2])
    rl, rh = wilson(c[1], n)
    return (f"accepted {c[0]:>4}  hit {c[1]:>3}/{n:<3} FP {c[2]:>3} (signboards ignored {c[3]:>3})  "
            f"P {P:.1%} [{pl:.0%}-{ph:.0%}]  R {R:.1%} [{rl:.0%}-{rh:.0%}]  F1 {F:.1%}")


def choose(tr, oof, nobj, mode, prec):
    """Threshold from out-of-fold training predictions: best F1, or best recall subject to precision >= prec."""
    n, best = sum(nobj[s] for s in tr), (-1e9, 0.0)
    for t in THR:
        P, R, F = prf(sum(count(tr[s], detect(tr[s], oof[s], t)) for s in tr), n)
        best = max(best, (F if mode == "f1" else (R if P >= prec else P - 10), t))   # infeasible: highest precision wins; ties: higher t
    return best[1]


def run(frames, cols, nobj, names, prec, seed=0):
    """LOSO. Held-out probabilities per section and the two nested thresholds per section."""
    out = {}
    for s in names:
        tr = {o: frames[o] for o in names if o != s}
        oof = {x: proba(fit(pd.concat([tr[o] for o in tr if o != x]), cols, seed), tr[x], cols) for x in tr}
        p = proba(fit(pd.concat(tr.values()), cols, seed), frames[s], cols)
        out[s] = (p, choose(tr, oof, nobj, "f1", prec), choose(tr, oof, nobj, "prec", prec))
    return out


def pooled(frames, out, names, k):
    return sum(count(frames[s], detect(frames[s], out[s][0], out[s][k])) for s in names)


def main(a):
    objs = pd.read_csv(a.work + "/objects.csv")
    nobj = objs[objs["class"] == SIGN].groupby("dataset").size().to_dict()
    nall = sum(nobj.values())
    frames, diag = load(a)
    cls = names_from_xml(a.classes) if a.classes else {}
    rep = ["===== brightness reference per section (reflectance percentiles from the audit cache) =====", *diag]
    allf = pd.concat(frames.values())
    rep.append("\n===== AUC of the new features (TP cluster vs the rest) =====")
    rep.append("  ".join(f"{c} {roc_auc_score(is_tp(allf), allf[c].fillna(-1)):.2f}" for c in NEW))
    sets = (("base", BASE), ("base + context", BASE + CTX), ("base + context + new", BASE + CTX + NEW))
    res = {}
    rep.append("\n===== LOSO ablation, random forest, threshold = best F1 inside the training sections =====")
    for tag, cols in sets:
        res[tag] = run(frames, cols, nobj, a.names, a.prec)
        rep.append(f"{tag:<22} {fmt(pooled(frames, res[tag], a.names, 1), nall)}")
    tag = sets[-1][0]
    out = res[tag]
    rep.append(f"\n===== {tag}: per section =====")
    for s in a.names:
        for k, lab in ((1, "F1 point"), (2, "precision point")):
            rep.append(f"{s:<7} {lab:<16} thr {out[s][k]:.2f}  {fmt(count(frames[s], detect(frames[s], out[s][0], out[s][k])), nobj[s])}")
    rep.append(f"POOLED  F1 point          {fmt(pooled(frames, out, a.names, 1), nall)}")
    rep.append(f"POOLED  precision point   {fmt(pooled(frames, out, a.names, 2), nall)}   (recall maximised subject to precision >= {a.prec:.0%} in training)")
    rows = []
    for t in SWEEP:
        c = sum(count(frames[s], detect(frames[s], out[s][0], t)) for s in a.names)
        P, R, F = prf(c, nall)
        rows.append(dict(thr=t, accepted=c[0], hit=c[1], fp=c[2], precision=P, recall=R, f1=F))
    pr = pd.DataFrame(rows)
    pr.to_csv(a.work + "/step6_pr.csv", index=False)
    d = pr.sort_values("recall")
    rep.append("\npooled precision-recall sweep (same threshold in every section, held-out probabilities):")
    rep.append(pr.round(3).to_string(index=False))
    ss = []
    for sd in range(1, a.seeds):
        o2 = run(frames, sets[-1][1], nobj, a.names, a.prec, sd)
        P, R, F = prf(pooled(frames, o2, a.names, 1), nall)
        ss.append((P, R, F))
        rep.append(f"seed {sd}: pooled F1 point P {P:.1%} R {R:.1%} F1 {F:.1%}")
    if ss:
        P, R, F = prf(pooled(frames, out, a.names, 1), nall)
        z = np.array(ss + [(P, R, F)])
        rep.append(f"seed spread over {len(z)} seeds: P {z[:, 0].mean():.1%} +/- {z[:, 0].std():.1%}, R {z[:, 1].mean():.1%} +/- {z[:, 1].std():.1%}, "
                   f"F1 {z[:, 2].mean():.1%} +/- {z[:, 2].std():.1%}")
    acc = []
    for s in a.names:
        for k, lab in ((1, "f1"), (2, "precision")):
            df = frames[s].assign(p=out[s][0], tp=is_tp(frames[s]), op=lab, class_name=lambda x: x.maj_class.map(cls))
            acc.append(df[detect(frames[s], out[s][0], out[s][k])][["op", "section", "T", "cx", "cy", "cz", "n", "refl_mean", "p", "maj_class",
                                                                  "class_name", "tp"]])
    A = pd.concat(acc)
    A.to_csv(a.work + "/step6_accepted.csv", index=False)
    for op in ("f1", "precision"):
        fp = A[(A.op == op) & ~A.tp]
        rep.append(f"\nfalse positives at the {op} point by dataset class: " + ", ".join(f"{k} {v}" for k, v in fp.class_name.fillna("?").value_counts().items()))
    miss = []
    for s in a.names:
        f = frames[s].assign(p=out[s][0], tp=is_tp(frames[s]))
        hit = set(f[detect(frames[s], out[s][0], out[s][1]) & f.tp].maj_label)
        cache = f"{a.work}/cache/{s}_{os.path.getsize(f'{a.ply}/{s}.ply')}"
        if os.path.exists(cache + "_b.npz"):
            with np.load(cache + "_b.npz") as zf:
                S = zf["signs"]
        else:
            S = None
        cen = pd.DataFrame({"label": S["label"], "x": S["x"], "y": S["y"], "z": S["z"]}).groupby("label").mean() if S is not None else None
        for _, o in objs[(objs.dataset == s) & (objs["class"] == SIGN)].iterrows():
            if o.label in hit:
                continue
            own = f[f.tp & (f.maj_label == o.label)]
            c = cen.loc[o.label] if cen is not None and o.label in cen.index else None
            miss.append(dict(section=s, label=o.label, n=o.n, b60=o.b60, b101=o.b101, r_med=o.r_med, refl_p90=o.refl_p90, owned_clusters=len(own),
                             best_p=own.p.max() if len(own) else np.nan, best_n=own.n.max() if len(own) else np.nan,
                             cx=c.x if c is not None else np.nan, cy=c.y if c is not None else np.nan, cz=c.z if c is not None else np.nan))
    M = pd.DataFrame(miss, columns=["section", "label", "n", "b60", "b101", "r_med", "refl_p90", "owned_clusters", "best_p", "best_n", "cx", "cy", "cz"])
    M.to_csv(a.work + "/step6_missed.csv", index=False)
    rep.append(f"missed at the F1 point: {len(M)} (no owning cluster {int((M.owned_clusters == 0).sum())}, "
               f"owning cluster scored low {int((M.owned_clusters > 0).sum())}, fewer than 30 bright points {int((M.b60 < 30).sum())})")
    imp = fit(allf, BASE + CTX + NEW).feature_importances_
    rep.append("\nfeature importance (all sections, descriptive): " + ", ".join(
        f"{c} {i:.2f}" for c, i in sorted(zip(BASE + CTX + NEW, imp), key=lambda t: -t[1])[:12]))
    txt = "\n".join(rep)
    with open(a.work + "/step6_report.txt", "w", encoding="utf-8") as fo:
        fo.write(txt)
    print(txt)
    return res, frames


def selftest():
    import types
    from retroscan_step5 import selftest as scene
    d = scene()
    res, frames = main(types.SimpleNamespace(ply=d, work=d, names=["A", "B", "C"], ts=[60, 101], vox=0.1, eps=0.3, classes=None, prec=0.8, seeds=1))
    c = pooled(frames, res["base + context + new"], ["A", "B", "C"], 1)
    assert c[1] >= 22 and c[2] <= 2, c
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
    p.add_argument("--classes")
    p.add_argument("--prec", type=float, default=0.8, help="precision target of the high-precision operating point")
    p.add_argument("--seeds", type=int, default=3, help="random forest seeds for the stability check")
    main(p.parse_args())

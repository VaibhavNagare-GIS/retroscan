"""YEG3D stage 5: E1 leave-one-zone-out and E3 ablation, with the frozen RetroScan recipe (steps 5 and 6 code, unchanged).
Train on the other zones, thresholds chosen inside the training zones only (out-of-fold, two operating points: best F1, best recall with precision >= 0.8).
Leakage rule (decided 10 Dec before results): training clusters and training sign objects within 40 m of the TEST zone's path are removed from training
and from the threshold choice (matters for zones 3 and 6, which touch). Scoring of the test zone is not changed.
Random forest seeds 0, 1, 2 for the full feature set; the two smaller feature sets use seed 0.
  python yeg3d_model.py --root D:\\retroscan\\YEG3D --work D:\\retroscan\\yeg3d_work
  python yeg3d_model.py --selftest"""
import argparse, subprocess, sys, tempfile, time
from pathlib import Path
import numpy as np, pandas as pd
from scipy.spatial import cKDTree
import yeg3d_io as IO
import retroscan_step3 as S3, retroscan_step5 as S5, retroscan_step6 as S6

BUF, PREC, OPS = 40.0, 0.8, ("f1", "precision")


def load_zone(work, root, z, tag=""):
    zd = Path(work) / f"zone{z}"
    return dict(f=pd.read_csv(zd / f"features{tag}.csv"), sg=pd.read_csv(zd / "signs.csv"), sd=pd.read_csv(zd / "segments.csv"),
                off=IO.jload(zd / "meta.json")["offset"], tr=IO.read_traj(IO.traj_path(root, z)))


def git_short_sha():
    try:
        r = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=Path(__file__).resolve().parent, capture_output=True, text=True, timeout=5)
        return r.stdout.strip() if r.returncode == 0 else "unknown"
    except Exception:
        return "unknown"


def loso(Z, cols, seed, inner_buffer=False):
    """Returns {test zone: dict(p=probabilities, thr=(f1 threshold, precision threshold), removed=training rows removed by the buffer)}.
    When inner_buffer=True, also applies the 40 m leakage buffer inside each inner OOF fold (fixes v1 inner Z3/Z6 leakage)."""
    names, res = sorted(Z), {}
    for s in names:
        tree = cKDTree(Z[s]["tr"][:, :2])
        tr, nob, removed = {}, {}, 0
        for o in names:
            if o == s:
                continue
            f, g, off = Z[o]["f"], Z[o]["sg"], Z[o]["off"]
            far = tree.query(np.c_[f.cx + off[0], f.cy + off[1]])[0] >= BUF
            removed += int((~far).sum())
            tr[o] = f[far].reset_index(drop=True)
            nob[o] = int((tree.query(np.c_[g.cx + off[0], g.cy + off[1]])[0] >= BUF).sum())
        tr = {o: f for o, f in tr.items() if S3.is_tp(f).any()}              # a training zone with no sign left after the buffer cannot teach anything
        oof = {}
        for x in tr:
            if inner_buffer:
                xt = cKDTree(Z[x]["tr"][:, :2])
                parts = []
                for o in tr:
                    if o == x:
                        continue
                    fo, oo = tr[o], Z[o]["off"]
                    ok = xt.query(np.c_[fo.cx + oo[0], fo.cy + oo[1]])[0] >= BUF
                    if ok.any():
                        parts.append(fo[ok])
                inner_tr = pd.concat(parts, ignore_index=True)
            else:
                inner_tr = pd.concat([tr[o] for o in tr if o != x])
            oof[x] = S5.proba(S6.fit(inner_tr, cols, seed), tr[x], cols)
        p = S5.proba(S6.fit(pd.concat(tr.values()), cols, seed), Z[s]["f"], cols)
        res[s] = dict(p=p, thr=(S6.choose(tr, oof, nob, "f1", PREC), S6.choose(tr, oof, nob, "prec", PREC)), removed=removed)
    return res


def masks(Z, res, extent_nms=False):
    return {op: {s: S5.detect(Z[s]["f"], res[s]["p"], res[s]["thr"][k], extent_aware=extent_nms) for s in Z} for k, op in enumerate(OPS)}


def pooled(Z, M, op):
    return sum(S3.count(Z[s]["f"], M[op][s]) for s in Z)


def dup_tp_count(Z, M, op):
    return sum(int(S3.is_tp(Z[s]["f"][M[op][s]]).sum()) - int(Z[s]["f"][M[op][s]][S3.is_tp(Z[s]["f"][M[op][s]])].maj_label.nunique()) for s in Z)


def segment_table(Z, M, op, all_segments=False):
    """Per segment: scored sign objects, hit objects, false detections (strict). Detections go to the nearest segment centre.
    When all_segments=True, retains clean zero-sign / zero-FP segments from segments.csv in the bootstrap."""
    rows = []
    for s in Z:
        f, g, sd = Z[s]["f"], Z[s]["sg"], Z[s]["sd"].dropna(subset=["cx", "cy"])
        m, tp = M[op][s], S3.is_tp(Z[s]["f"])
        hit = set(f[m & tp].maj_label)
        seg_of = sd.name.to_numpy()[cKDTree(sd[["cx", "cy"]].to_numpy()).query(f[m & ~tp][["cx", "cy"]].to_numpy())[1]] if (m & ~tp).any() else np.array([])
        a = pd.DataFrame({"seg": g.seg, "n": 1, "hit": g.label.isin(hit).astype(int)})
        b = pd.DataFrame({"seg": seg_of, "fp": 1})
        t = a.groupby("seg")[["n", "hit"]].sum().join(b.groupby("seg").fp.sum(), how="outer").fillna(0)
        if all_segments:
            t = t.reindex(Z[s]["sd"]["name"].tolist(), fill_value=0.0)
        t.index = [f"{s}:{i}" for i in t.index]
        rows.append(t)
    return pd.concat(rows).sort_index()                    # fixed order: the bootstrap must not depend on the order of the zones


def geo_match(Z, M, op, r=1.5, rn=3.0):
    """Secondary, geometry-based score: a sign object is found if an accepted detection lies within r metres of its centre (class labels not used);
    a detection is false if no sign object lies within r. 'near' = false detections within rn metres of a sign object (poles and mounts of real signs)."""
    hit = fp = near = acc = 0
    for s in Z:
        f, g = Z[s]["f"], Z[s]["sg"]
        D, G = f[M[op][s]][["cx", "cy", "cz"]].to_numpy(), g[["cx", "cy", "cz"]].to_numpy()
        acc += len(D)
        if len(D):
            d_, _ = cKDTree(G).query(D)
            fp += int((d_ > r).sum()); near += int(((d_ > r) & (d_ <= rn)).sum())
            hit += sum(1 for x in cKDTree(D).query_ball_point(G, r) if x)
    n = sum(len(Z[s]["sg"]) for s in Z)
    return f"accepted {acc}  signs found {hit}/{n} ({hit / n:.1%})  false {fp} ({(acc - fp) / max(acc, 1):.1%} of detections are within {r} m of a sign)  of the false ones, {near} lie within {rn} m of a sign"


def boot(t, nb=10000, seed=0):
    rng = np.random.default_rng(seed)
    i = rng.integers(0, len(t), (nb, len(t)))
    H, FP, N = (t[c].to_numpy()[i].sum(1) for c in ("hit", "fp", "n"))
    q = lambda v: f"{np.percentile(v, 2.5):.1%} to {np.percentile(v, 97.5):.1%}"
    return f"bootstrap over {len(t)} segments ({nb} resamples, 95%): P {q(H / np.maximum(H + FP, 1))}  R {q(H / np.maximum(N, 1))}  F1 {q(2 * H / np.maximum(2 * H + FP + N - H, 1))}"


def block(Z, res, M, tag):
    names, L = sorted(Z), []
    for k, op in enumerate(OPS):
        L.append(f"-- {tag}, operating point {op}")
        for s in names:
            L.append(f"   zone {s:<2} thr {res[s]['thr'][k]:.2f}  {S6.fmt(S3.count(Z[s]['f'], M[op][s]), len(Z[s]['sg']))}")
        L.append(f"   POOLED        {S6.fmt(pooled(Z, M, op), sum(len(Z[s]['sg']) for s in names))}  dup_tp {dup_tp_count(Z, M, op)}")
    return L


def main(a):
    zs = [z for z in a.zones if (Path(a.work) / f"zone{z}" / f"features{a.tag}.csv").exists()]
    if len(zs) < 3:
        sys.exit(f"need features for at least 3 zones, found {zs}")
    Z = {z: load_zone(a.work, a.root, z, a.tag) for z in zs}
    cols = {"base": S5.BASE, "base+context": S5.BASE + S5.CTX, "full": S5.BASE + S5.CTX + S6.NEW}
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    inner_buf = getattr(a, "inner_buffer", False)
    ext_nms = getattr(a, "extent_nms", False)
    all_seg = getattr(a, "all_segments", False)
    L = [f"E1 run metadata: timestamp={time.strftime('%Y-%m-%d %H:%M:%S')} tag='{a.tag}' git_sha={git_short_sha()} zones={zs} inner_buffer={inner_buf} extent_nms={ext_nms} all_segments={all_seg}",
         f"E1 leave-one-zone-out on zones {zs}" + ("" if len(zs) == 7 else f"   *** PARTIAL: only {len(zs)} folds, not the planned 7 ***"),
         f"buffer {BUF:.0f} m around the test zone's path removed from training (inner_buffer={inner_buf}); random forest 300 trees; operating points: best F1, best recall with precision >= {PREC}", ""]
    L.append("cluster check (share of scored sign objects that have a sign cluster at T=60; this is NOT the plan's ceiling, which needs bright points: see yeg3d_ceiling.py):")
    for z in zs:
        f = Z[z]["f"]
        c = f[S3.is_tp(f) & (f["T"] == 60)].maj_label.nunique()
        L.append(f"   zone {z}: {c}/{len(Z[z]['sg'])} = {c / max(len(Z[z]['sg']), 1):.0%}" + ("   <-- BELOW 85%" if c / max(len(Z[z]["sg"]), 1) < .85 else ""))
    t0, keep = time.time(), {}
    for name, seeds in ((("full", (0,)),) if a.quick else (("full", (0, 1, 2)), ("base+context", (0,)), ("base", (0,)))):
        for seed in seeds:
            res = loso(Z, cols[name], seed, inner_buffer=inner_buf)
            M = masks(Z, res, extent_nms=ext_nms)
            L += ["", f"===== E1/E3 feature set '{name}', seed {seed}  ({time.time() - t0:.0f} s)  training rows removed by the buffer per test zone: " + str({s: res[s]['removed'] for s in zs})] + block(Z, res, M, f"{name} seed {seed}")
            if name == "full" and seed == 0:
                keep = (res, M)
            print(f"{name} seed {seed} done, {time.time() - t0:.0f} s", flush=True)
    res, M = keep
    L += ["", "===== bootstrap (full set, seed 0)"] + [f"   {op}: " + boot(segment_table(Z, M, op, all_segments=all_seg)) for op in OPS]
    L += ["", f"===== secondary geometry-based match (full set, seed 0; class labels and the 50% purity rule not used)"] + [f"   {op}: " + geo_match(Z, M, op) for op in OPS]
    det, sig = [], []
    for s in zs:
        f, g, off = Z[s]["f"], Z[s]["sg"].copy(), Z[s]["off"]
        for k, op in enumerate(OPS):
            m = M[op][s]
            det.append(f[m].assign(zone=s, op=op, p=res[s]["p"][m.to_numpy()], tp=S3.is_tp(f[m]), ux=f[m].cx + off[0], uy=f[m].cy + off[1])[
                ["zone", "op", "T", "ux", "uy", "cz", "n", "refl_mean", "p", "maj_class", "maj_label", "tp"]])
            g[f"hit_{op}"] = g.label.isin(set(f[m & S3.is_tp(f)].maj_label))
        tp = S3.is_tp(f)
        g["has_cluster"] = g.label.isin(set(f[tp].maj_label))
        g["p_max"] = g.label.map(pd.Series(res[s]["p"][tp.to_numpy()], index=f[tp].maj_label.to_numpy()).groupby(level=0).max())
        sig.append(g.assign(zone=s))
    pd.concat(det).to_csv(out / "E1_full_seed0_detections.csv", index=False)
    pd.concat(sig).to_csv(out / "E1_full_seed0_signs.csv", index=False)
    (out / "E1_summary.txt").write_text("\n".join(L), encoding="utf-8")
    print("\n".join(L))


def fake_zones(d):
    """Four fake zones with separable features (self-tests of the model and the rule baseline). Zones 3 and 4 run 2 m apart."""
    rng = np.random.default_rng(0)
    cols = S5.BASE + S5.CTX + S6.NEW
    root, work = Path(d) / "YEG3D", Path(d) / "w"
    for z, y0 in ((1, 0.0), (2, 5000.0), (3, 2000.0), (4, 2002.0)):        # zones 3 and 4 run 2 m apart: the buffer must remove rows
        tp_ = IO.traj_path(root, z)
        tp_.parent.mkdir(parents=True, exist_ok=True)
        IO._write_las(tp_, np.c_[332000 + np.arange(101.0), np.full(101, 5930000 + y0), np.full(101, 671.0)])
        off = [331900.0, 5929900.0 + y0, 600.0]
        rows, signs = [], []
        for k in range(10):
            for T in (60, 80, 101):
                r = {c: rng.normal(2, .5) for c in cols}; r.update(T=T, cx=5 + 10 * k + 100 - 100 + 100, cy=108.0, cz=1.0, maj_class=S3.SIGN, maj_share=1.0, maj_label=1000 + k)
                rows.append(r)
            signs.append(dict(label=1000 + k, cx=105 + 10 * k, cy=108.0, cz=1.0, seg="S1" if k < 5 else "S2"))
        for k in range(200):
            r = {c: rng.normal(0, 1) for c in cols}; r.update(T=60, cx=100 + rng.uniform(0, 100), cy=100 + rng.uniform(-10, 10), cz=1.0, maj_class=10, maj_share=1.0, maj_label=0)
            rows.append(r)
        zd = work / f"zone{z}"
        zd.mkdir(parents=True, exist_ok=True)
        pd.DataFrame(rows).to_csv(zd / "features.csv", index=False)
        pd.DataFrame(signs).to_csv(zd / "signs.csv", index=False)
        pd.DataFrame(dict(name=["S1", "S2"], cx=[125.0, 175.0], cy=[105.0, 105.0])).to_csv(zd / "segments.csv", index=False)
        IO.jdump(dict(offset=off), zd / "meta.json")
    return root, work


def selftest():
    import yeg3d_convert  # noqa: F401  (keeps the import chain honest)
    cols = S5.BASE + S5.CTX + S6.NEW
    root, work = fake_zones(tempfile.mkdtemp())
    a = argparse.Namespace(root=str(root), work=str(work), zones=[1, 2, 3, 4], out=str(work / "res"), tag="", quick=False)
    main(a)
    s = (work / "res" / "E1_summary.txt").read_text()
    Z = {z: load_zone(work, root, z) for z in (1, 2, 3, 4)}
    res = loso(Z, S5.BASE + S5.CTX + S6.NEW, 0)
    M = masks(Z, res)
    c = pooled(Z, M, "f1")
    assert res[3]["removed"] > 0 and res[4]["removed"] > 0 and res[1]["removed"] == 0, {s_: res[s_]["removed"] for s_ in res}    # buffer works only where zones touch
    assert c[1] >= 36 and c[2] <= 4, c                                                                                              # clearly separable fake data: nearly all 40 signs found
    t = segment_table(Z, M, "f1")
    assert t.hit.sum() == c[1] and t.fp.sum() == c[2] and t.n.sum() == 40, (t.sum(), c)                                              # segment table adds up to the pooled count
    assert "bootstrap" in s and (work / "res" / "E1_full_seed0_detections.csv").exists()
    for z in (1, 2, 3, 4):
        (work / f"zone{z}" / "features_t.csv").write_text((work / f"zone{z}" / "features.csv").read_text())
    main(argparse.Namespace(root=str(root), work=str(work), zones=[1, 2, 3, 4], out=str(work / "res_t"), tag="_t", quick=True))
    q = (work / "res_t" / "E1_summary.txt").read_text()
    assert "seed 1" not in q and "geometry-based" in q and "signs found 40/40" in q, q[-600:]
    print("MODEL SELFTEST OK")


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        sys.exit(selftest())
    p = argparse.ArgumentParser()
    p.add_argument("--root", required=True); p.add_argument("--work", required=True)
    p.add_argument("--zones", type=int, nargs="+", default=[1, 2, 3, 4, 5, 6, 7]); p.add_argument("--out")
    p.add_argument("--tag", default="", help="use features<tag>.csv, write results<tag>"); p.add_argument("--quick", action="store_true", help="full feature set, seed 0 only (side experiments)")
    p.add_argument("--inner-buffer", dest="inner_buffer", action="store_true", help="apply 40 m leakage buffer inside inner OOF folds too")
    p.add_argument("--extent-nms", dest="extent_nms", action="store_true", help="use extent-aware 3D NMS radius instead of fixed 0.5 m")
    p.add_argument("--all-segments", dest="all_segments", action="store_true", help="include clean zero-sign segments in bootstrap")
    a = p.parse_args()
    a.root, a.out = str(IO.find_root(a.root)), a.out or str(Path(a.work) / f"results{a.tag}")
    main(a)

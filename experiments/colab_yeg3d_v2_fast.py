"""Fast RetroScan v2 benchmark on YEG3D feature CSVs (runs in minutes on Colab Pro CPU or laptop).
Compares 5 models under 7-fold leave-one-zone-out CV:
  1. RF_v1_repro            (matched features, fixed 0.5 m NMS, 0.05 grid)
  2. RF_v2_raw_plus_ratios  (matched + raw intensity stats + derived ratios, extent NMS, 0.01 grid)
  3. ET_v2                  (ExtraTreesClassifier)
  4. HGB_v2                 (HistGradientBoostingClassifier, native NaN handling)
  5. Ensemble_v2            (soft-vote average of RF_v2 + ET_v2 + HGB_v2)

Usage (Colab Pro):
  python experiments/colab_yeg3d_v2_fast.py --matched-dir /content/drive/MyDrive/retroscan/yeg3d_e2 --raw-dir /content/drive/MyDrive/retroscan/yeg3d_e2_raw --out /content/drive/MyDrive/retroscan/results_v2_fast
  python experiments/colab_yeg3d_v2_fast.py --selftest"""
import argparse, sys, tempfile, time
from pathlib import Path
import numpy as np, pandas as pd
from scipy.spatial import cKDTree
from sklearn.ensemble import RandomForestClassifier, ExtraTreesClassifier, HistGradientBoostingClassifier

SRC_DIR = Path(__file__).resolve().parents[1] / "src" / "retroscan"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import retroscan_step3 as S3
import retroscan_step5 as S5
import retroscan_step6 as S6
import yeg3d_io as IO
import yeg3d_model as YM

THR_V1 = S5.THR
THR_V2 = np.round(np.arange(0.10, 0.91, 0.01), 2)
RAW_COLS = ["raw_refl_mean", "raw_refl_p90", "raw_sat", "raw_rel_mean", "raw_rel_p90"]
RATIO_COLS = [
    "d_aspect", "d_flat", "d_slender", "d_dens", "d_refl_spread",
    "d_face_ring", "d_col_ratio", "d_beh_ratio", "d_frt_ratio", "d_height",
]
BASE_V1_COLS = S5.BASE + S5.CTX + S6.NEW


def add_ratio_features(df):
    out = df.copy()
    out["d_aspect"] = out["e2"] / (out["e1"].abs() + 1e-6)
    out["d_flat"] = out["e3"] / (out["e2"].abs() + 1e-6)
    out["d_slender"] = out["e3"] / (out["e1"].abs() + 1e-6)
    out["d_dens"] = out["n"] / ((out["e1"].abs() * out["e2"].abs()) + 1e-4)
    r_m = out["raw_refl_mean"] if "raw_refl_mean" in out else out["refl_mean"]
    r_p = out["raw_refl_p90"] if "raw_refl_p90" in out else out["refl_p90"]
    out["d_refl_spread"] = r_p - r_m
    out["d_face_ring"] = out["face_p90"] - out["ring_mean"]
    out["d_col_ratio"] = out["col_above"] / (out["col_below"].clip(lower=0) + 0.1)
    out["d_beh_ratio"] = out["beh"] / (out["cop"].clip(lower=0) + 1.0)
    out["d_frt_ratio"] = out["frt"] / (out["cop"].clip(lower=0) + 1.0)
    out["d_height"] = out["zmax"] - out["zmin"]
    return out


def merge_raw_stats(fm, fr, max_dist=0.25):
    """Attach raw-intensity columns from raw features CSV onto matched features CSV by nearest (cx,cy,cz) per T."""
    out = fm.copy()
    for c in RAW_COLS:
        out[c] = np.nan
    for T, idx_m in out.groupby("T").groups.items():
        sub_r = fr[fr["T"] == T]
        if sub_r.empty:
            continue
        tree = cKDTree(sub_r[["cx", "cy", "cz"]].to_numpy("f8"))
        d, j = tree.query(out.loc[idx_m, ["cx", "cy", "cz"]].to_numpy("f8"))
        ok = d <= max_dist
        hit_idx = np.asarray(idx_m)[ok]
        src_r = sub_r.iloc[j[ok]]
        out.loc[hit_idx, "raw_refl_mean"] = src_r["refl_mean"].to_numpy()
        out.loc[hit_idx, "raw_refl_p90"] = src_r["refl_p90"].to_numpy()
        out.loc[hit_idx, "raw_sat"] = src_r["sat"].to_numpy()
        if "rel_mean" in src_r:
            out.loc[hit_idx, "raw_rel_mean"] = src_r["rel_mean"].to_numpy()
        if "rel_p90" in src_r:
            out.loc[hit_idx, "raw_rel_p90"] = src_r["rel_p90"].to_numpy()
    return out


def sign_sample_weights(df):
    """Down-weight signs with multiple T=60/80/101 rows so every sign object counts equally during training."""
    w = np.ones(len(df), dtype="f8")
    tp = S3.is_tp(df).to_numpy()
    if tp.any():
        vc = df.loc[tp, "maj_label"].value_counts()
        w[tp] = 1.0 / df.loc[tp, "maj_label"].map(vc).to_numpy("f8")
    return w


def make_model(kind, seed=0):
    if kind in ("rf_v1", "rf_v2"):
        return RandomForestClassifier(300, min_samples_leaf=3, class_weight="balanced_subsample", n_jobs=-1, random_state=seed)
    if kind == "et_v2":
        return ExtraTreesClassifier(400, min_samples_leaf=2, class_weight="balanced_subsample", n_jobs=-1, random_state=seed)
    if kind == "hgb_v2":
        return HistGradientBoostingClassifier(max_iter=300, learning_rate=0.05, max_leaf_nodes=31, min_samples_leaf=15, class_weight="balanced", random_state=seed)
    raise ValueError(f"unknown model kind: {kind}")


def fit_predict(kind, tr_df, te_df, cols, seed=0, weighted=False):
    y_tr = S3.is_tp(tr_df).to_numpy()
    use_nan = kind == "hgb_v2"
    X_tr = tr_df[cols].to_numpy("f8") if use_nan else tr_df[cols].fillna(-1).to_numpy("f8")
    X_te = te_df[cols].to_numpy("f8") if use_nan else te_df[cols].fillna(-1).to_numpy("f8")
    sw = sign_sample_weights(tr_df) if weighted else None
    clf = make_model(kind, seed)
    clf.fit(X_tr, y_tr, sample_weight=sw)
    return clf.predict_proba(X_te)[:, 1]


def choose_thr(tr, oof, nobj, mode, prec, grid, extent_nms=False, macro_mix=0.0):
    n_tot = sum(nobj[s] for s in tr)
    best = (-1e9, 0.0)
    for t in grid:
        cs = {s: S3.count(tr[s], S5.detect(tr[s], oof[s], t, extent_aware=extent_nms)) for s in tr}
        P, R, F_pool = S3.prf(sum(cs.values()), n_tot)
        if mode == "f1":
            if macro_mix > 0:
                f_zones = [S3.prf(cs[s], nobj[s])[2] for s in tr if nobj[s] > 0]
                score = (1.0 - macro_mix) * F_pool + macro_mix * float(np.mean(f_zones))
            else:
                score = F_pool
        else:
            score = R if P >= prec else P - 10.0
        best = max(best, (score, float(t)))
    return best[1]


def load_zones(matched_dir, raw_dir=None, root=None, work=None, zones=None):
    mdir = Path(matched_dir)
    if zones is None:
        zones = sorted(int(p.name.split("_")[0][4:]) for p in mdir.glob("zone*_features.csv"))
    if len(zones) < 3:
        sys.exit(f"need at least 3 zones in {mdir}, found {zones}")
    has_traj = bool(root and work)
    Z = {}
    for z in zones:
        fm = pd.read_csv(mdir / f"zone{z}_features.csv")
        sg = pd.read_csv(mdir / f"zone{z}_signs.csv")
        if raw_dir:
            rp = Path(raw_dir) / f"zone{z}_features.csv"
            if rp.exists():
                fm = merge_raw_stats(fm, pd.read_csv(rp))
        fm = add_ratio_features(fm)
        entry = {"f": fm, "sg": sg, "off": None, "tr": None}
        if has_traj:
            zd = Path(work) / f"zone{z}"
            entry["off"] = IO.jload(zd / "meta.json")["offset"]
            entry["tr"] = IO.read_traj(IO.traj_path(IO.find_root(root), z))
        Z[z] = entry
    return Z, has_traj


def filter_buf(df, g, off, tree, buf=40.0):
    far = tree.query(np.c_[df.cx + off[0], df.cy + off[1]])[0] >= buf
    nob = int((tree.query(np.c_[g.cx + off[0], g.cy + off[1]])[0] >= buf).sum())
    return df[far].reset_index(drop=True), nob, int((~far).sum())


def eval_models(Z, has_traj, seed=0):
    names = sorted(Z)
    v2_cols = BASE_V1_COLS + [c for c in RAW_COLS if any((c in Z[z]["f"].columns and Z[z]["f"][c].notna().any()) for z in names)] + RATIO_COLS
    configs = [
        ("RF_v1_repro", "rf_v1", BASE_V1_COLS, THR_V1, False, False, 0.0),
        ("RF_v2_raw_plus_ratios", "rf_v2", v2_cols, THR_V2, True, True, 0.5),
        ("ET_v2", "et_v2", v2_cols, THR_V2, True, True, 0.5),
        ("HGB_v2", "hgb_v2", v2_cols, THR_V2, True, True, 0.5),
    ]
    all_res, raw_oof, raw_p = {}, {}, {}
    for label, kind, cols, grid, ext_nms, weighted, mmix in configs:
        t0 = time.time()
        fold_out, oof_store, p_store = {}, {}, {}
        for s in names:
            tree = cKDTree(Z[s]["tr"][:, :2]) if has_traj else None
            tr, nob, removed = {}, {}, 0
            for o in names:
                if o == s:
                    continue
                if has_traj:
                    fo, no, rem = filter_buf(Z[o]["f"], Z[o]["sg"], Z[o]["off"], tree, YM.BUF)
                    removed += rem
                else:
                    fo, no = Z[o]["f"].reset_index(drop=True), len(Z[o]["sg"])
                if S3.is_tp(fo).any():
                    tr[o], nob[o] = fo, no
            oof = {}
            for x in tr:
                if has_traj:
                    xt = cKDTree(Z[x]["tr"][:, :2])
                    parts = []
                    for o in tr:
                        if o == x:
                            continue
                        fo, oo = tr[o], Z[o]["off"]
                        ok = xt.query(np.c_[fo.cx + oo[0], fo.cy + oo[1]])[0] >= YM.BUF
                        if ok.any():
                            parts.append(fo[ok])
                    itr = pd.concat(parts, ignore_index=True)
                else:
                    itr = pd.concat([tr[o] for o in tr if o != x], ignore_index=True)
                oof[x] = fit_predict(kind, itr, tr[x], cols, seed=seed, weighted=weighted)
            p_te = fit_predict(kind, pd.concat(tr.values(), ignore_index=True), Z[s]["f"], cols, seed=seed, weighted=weighted)
            thr_f1 = choose_thr(tr, oof, nob, "f1", YM.PREC, grid, extent_nms=ext_nms, macro_mix=mmix)
            thr_pr = choose_thr(tr, oof, nob, "prec", YM.PREC, grid, extent_nms=ext_nms, macro_mix=mmix)
            fold_out[s] = {"p": p_te, "thr": (thr_f1, thr_pr), "removed": removed}
            oof_store[s] = (tr, nob, oof)
            p_store[s] = p_te
        all_res[label] = (fold_out, ext_nms, round(time.time() - t0, 1))
        if kind in ("rf_v2", "et_v2", "hgb_v2"):
            raw_oof[kind] = oof_store
            raw_p[kind] = p_store
    # Ensemble_v2: equal soft-vote average of rf_v2, et_v2, hgb_v2
    t0 = time.time()
    ens_out = {}
    for s in names:
        tr, nob, _ = raw_oof["rf_v2"][s]
        oof_e = {x: (raw_oof["rf_v2"][s][2][x] + raw_oof["et_v2"][s][2][x] + raw_oof["hgb_v2"][s][2][x]) / 3.0 for x in tr}
        p_e = (raw_p["rf_v2"][s] + raw_p["et_v2"][s] + raw_p["hgb_v2"][s]) / 3.0
        thr_f1 = choose_thr(tr, oof_e, nob, "f1", YM.PREC, THR_V2, extent_nms=True, macro_mix=0.5)
        thr_pr = choose_thr(tr, oof_e, nob, "prec", YM.PREC, THR_V2, extent_nms=True, macro_mix=0.5)
        ens_out[s] = {"p": p_e, "thr": (thr_f1, thr_pr), "removed": all_res["RF_v2_raw_plus_ratios"][0][s]["removed"]}
    all_res["Ensemble_v2"] = (ens_out, True, round(time.time() - t0, 1))
    return all_res


def run(a):
    Z, has_traj = load_zones(a.matched_dir, a.raw_dir, a.root, a.work, a.zones)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    L = [
        f"RetroScan YEG3D v2 fast comparison (timestamp={time.strftime('%Y-%m-%d %H:%M:%S')}, git_sha={YM.git_short_sha()})",
        f"zones={sorted(Z)} trajectory_buffer_40m={'ON (outer + inner)' if has_traj else 'OFF'}",
    ]
    if not has_traj:
        L.append("[WARNING] exact trajectory files not provided, Z3/Z6 40 m buffer skipped (provide --root and --work for strict buffer)")
    all_res = eval_models(Z, has_traj, seed=a.seed)
    best_name, best_f1 = None, -1.0
    n_all = sum(len(Z[z]["sg"]) for z in Z)
    for label, (fold_out, ext_nms, secs) in all_res.items():
        M = YM.masks(Z, fold_out, extent_nms=ext_nms)
        L.append(f"\n===== {label} (extent_nms={ext_nms}, {secs} s) =====")
        for op in YM.OPS:
            c = YM.pooled(Z, M, op)
            dup = YM.dup_tp_count(Z, M, op)
            _, _, f1 = S3.prf(c, n_all)
            L.append(f"  POOLED {op:<9} {S6.fmt(c, n_all)}  dup_tp {dup}")
            L.append(f"    geo_match: {YM.geo_match(Z, M, op)}")
            if op == "f1" and f1 > best_f1 and label != "RF_v1_repro":
                best_f1, best_name = f1, label
    fold_out, ext_nms, _ = all_res[best_name]
    M_best = YM.masks(Z, fold_out, extent_nms=ext_nms)
    det, sig = [], []
    for s in sorted(Z):
        f, g = Z[s]["f"], Z[s]["sg"].copy()
        for op in YM.OPS:
            m = M_best[op][s]
            det.append(f[m].assign(zone=s, op=op, p=fold_out[s]["p"][m.to_numpy()], tp=S3.is_tp(f[m])))
            g[f"hit_{op}"] = g["label"].isin(set(f[m & S3.is_tp(f)]["maj_label"]))
        sig.append(g.assign(zone=s))
    nonempty_det = [x for x in det if not x.empty]
    (pd.concat(nonempty_det, ignore_index=True) if nonempty_det else pd.DataFrame(columns=["zone", "op", "T", "cx", "cy", "cz", "n", "refl_mean", "p", "maj_class", "maj_label", "tp"])).to_csv(out / "E1_v2_best_detections.csv", index=False)
    pd.concat(sig, ignore_index=True).to_csv(out / "E1_v2_best_signs.csv", index=False)
    L.append(f"\nBest v2 model (by best-F1): {best_name} ({best_f1:.1%})")
    (out / "E1_v2_comparison.txt").write_text("\n".join(L), encoding="utf-8")
    print("\n".join(L))


def selftest():
    d = tempfile.mkdtemp()
    root, work = YM.fake_zones(d)
    mdir, rdir = Path(d) / "matched", Path(d) / "raw"
    mdir.mkdir(); rdir.mkdir()
    for z in (1, 2, 3, 4):
        f = pd.read_csv(Path(work) / f"zone{z}" / "features.csv")
        f.to_csv(mdir / f"zone{z}_features.csv", index=False)
        f.assign(sat=0.5, refl_mean=200.0, refl_p90=255.0).to_csv(rdir / f"zone{z}_features.csv", index=False)
        pd.read_csv(Path(work) / f"zone{z}" / "signs.csv").to_csv(mdir / f"zone{z}_signs.csv", index=False)
    run(argparse.Namespace(matched_dir=str(mdir), raw_dir=str(rdir), root=None, work=None, zones=None, out=str(Path(d) / "out"), seed=0))
    txt = (Path(d) / "out" / "E1_v2_comparison.txt").read_text(encoding="utf-8")
    assert "[WARNING]" in txt and "Ensemble_v2" in txt and "dup_tp" in txt, txt
    assert (Path(d) / "out" / "E1_v2_best_detections.csv").exists()
    print("COLAB_YEG3D_V2_FAST SELFTEST OK")


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        sys.exit(selftest())
    ap = argparse.ArgumentParser()
    ap.add_argument("--matched-dir", required=True)
    ap.add_argument("--raw-dir")
    ap.add_argument("--root", help="optional YEG3D root for exact 40 m trajectory buffer")
    ap.add_argument("--work", help="optional yeg3d_work folder containing zoneN/meta.json offsets")
    ap.add_argument("--zones", type=int, nargs="+")
    ap.add_argument("--out", required=True)
    ap.add_argument("--seed", type=int, default=0)
    run(ap.parse_args())

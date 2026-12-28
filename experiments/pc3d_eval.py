"""Self-contained RetroScan evaluator for Paris-CARLA-3D real point clouds (Soufflot0..5.ply).
Supports:
  - official split: train Soufflot1,2,4,5 -> test Soufflot0,3 (27 test signs)
  - lofo split: 6-fold leave-one-file-out CV across all 6 files (93 signs)
Compares raw intensity vs v1_frozen LUT vs tail_preserve LUT (when --ref-hist is supplied)
and RandomForest vs HistGradientBoostingClassifier.
  python experiments/pc3d_eval.py --pc3d-dir D:\\Competitions\\NHAI\\AI-VB-2027\\DATA\\pc3d --out out_pc3d --mode both
  python experiments/pc3d_eval.py --selftest"""
import argparse, sys, tempfile, time
from pathlib import Path
import numpy as np, pandas as pd
from sklearn.ensemble import RandomForestClassifier, HistGradientBoostingClassifier

SRC_DIR = Path(__file__).resolve().parents[1] / "src" / "retroscan"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import retroscan_apply as A
import retroscan_step2 as S2
import retroscan_step3 as S3
import retroscan_step5 as S5
import retroscan_step6 as S6
import yeg3d_calibrate as CAL
import yeg3d_io as IO
import features_v2 as F2

ROAD_PC3D = 7
TRAIN_OFF = ["Soufflot1", "Soufflot2", "Soufflot4", "Soufflot5"]
TEST_OFF = ["Soufflot0", "Soufflot3"]


def find_pc3d_files(pc3d_dir):
    return sorted(Path(pc3d_dir).rglob("Soufflot*.ply"))


def extract_one(ply_path, cache_dir, lut_mode="raw", ref_hist=None, ts=(60, 80, 101), chunk=3_000_000):
    name = Path(ply_path).stem
    cf = Path(cache_dir) / f"{name}_{lut_mode}_feat.csv"
    sf = Path(cache_dir) / f"{name}_{lut_mode}_signs.csv"
    if cf.exists() and sf.exists():
        return pd.read_csv(cf), pd.read_csv(sf)
    raw = A.read(str(ply_path))
    keep = np.sqrt(sum((np.asarray(raw[c]).astype("f8") - np.asarray(raw[c + "_lidar_position"])) ** 2 for c in "xyz")) <= A.RMAX
    road_m = keep & (np.asarray(raw["semantic"]) == ROAD_PC3D)
    h = float(np.median(np.asarray(raw["z_lidar_position"])[road_m] - np.asarray(raw["z"])[road_m])) if road_m.any() else 2.5
    lut = None
    if lut_mode != "raw" and ref_hist is not None:
        Hs = np.bincount(np.clip(np.rint(np.asarray(raw["intensity"])[keep]), 0, 255).astype(int), minlength=256).astype(float)
        Ht = np.array(IO.jload(ref_hist)["hist"], float)
        lut = CAL.match_tail_preserve(Hs, Ht) if lut_mode == "tail_preserve" else CAL.match(Hs, Ht)
    del raw
    v, gt, _ = A.load(str(ply_path), "pc3d", lut=None)
    raw_i = v["reflectance"].astype("f4").copy()
    if lut is not None:
        v["reflectance"] = lut[np.clip(np.rint(v["reflectance"]), 0, 255).astype(int)]
    S2.SENSOR_H = S3.SENSOR_H = S5.SENSOR_H = A.SENSOR_H = h
    hs = v["z"] - (v["z_origin"] - S2.SENSOR_H)
    tmin = min(ts)
    cand_m = (hs >= S2.HMIN) & (hs <= S2.HMAX) & (v["reflectance"] >= tmin)
    if not cand_m.any():
        pd.DataFrame().to_csv(cf, index=False); gt.to_csv(sf, index=False)
        return pd.DataFrame(), gt
    C = S2.candidates(v, tmin, chunk)
    cand_raw = raw_i[cand_m]
    cloud = S5.build_ctx(v, 0.1, chunk)
    if cloud is None:
        pd.DataFrame().to_csv(cf, index=False); gt.to_csv(sf, index=False)
        return pd.DataFrame(), gt
    sc = float(np.percentile(cloud["refl"], 90))
    parts = []
    for T in ts:
        if (C["reflectance"] >= T).sum() < 3:
            continue
        cl = S3.cluster(C, T, 0.1, 0.3, 10, raw_refl=cand_raw)
        if cl.empty:
            continue
        cl = cl.merge(S5.ctx_features(cl, cloud, T), on="cid", how="left")
        cl = cl.merge(S6.more_features(cl, cloud), on="cid", how="left")
        cl = cl.merge(F2.v2_features_for_clusters(C, T, 0.1, 0.3, 10, cl), on="cid", how="left")
        parts.append(cl.assign(T=T))
    if not parts:
        pd.DataFrame().to_csv(cf, index=False); gt.to_csv(sf, index=False)
        return pd.DataFrame(), gt
    df = pd.concat(parts, ignore_index=True)
    df["rel_mean"], df["rel_p90"], df["scene_p90"] = df.refl_mean / max(sc, 1e-6), df.refl_p90 / max(sc, 1e-6), sc
    df = df[df.e1.notna()].reset_index(drop=True)
    df.to_csv(cf, index=False)
    gt.to_csv(sf, index=False)
    return df, gt


def fit_prob(kind, tr_df, te_df, cols, seed=0):
    if te_df.empty or tr_df.empty or not S3.is_tp(tr_df).any():
        return np.zeros(len(te_df))
    y = S3.is_tp(tr_df).to_numpy()
    if kind == "hgb":
        clf = HistGradientBoostingClassifier(max_iter=200, learning_rate=0.05, min_samples_leaf=10, class_weight="balanced", random_state=seed)
        clf.fit(tr_df[cols].to_numpy("f8"), y)
        return clf.predict_proba(te_df[cols].to_numpy("f8"))[:, 1]
    clf = RandomForestClassifier(300, min_samples_leaf=3, class_weight="balanced_subsample", n_jobs=-1, random_state=seed)
    clf.fit(tr_df[cols].fillna(-1).to_numpy("f8"), y)
    return clf.predict_proba(te_df[cols].fillna(-1).to_numpy("f8"))[:, 1]


def choose_f1(tr_d, oof, nobj, extent_aware=True):
    n = sum(nobj[s] for s in tr_d)
    best = (-1e9, 0.0)
    for t in S5.THR:
        _, _, f1 = S3.prf(sum(S3.count(tr_d[s], S5.detect(tr_d[s], oof[s], t, extent_aware=extent_aware)) for s in tr_d), n)
        best = max(best, (f1, float(t)))
    return best[1]


def eval_split(data, train_names, test_names, kind, cols):
    tr_d = {k: data[k][0] for k in train_names if not data[k][0].empty}
    nobj = {k: len(data[k][1]) for k in data}
    oof = {}
    for x in tr_d:
        others = [tr_d[o] for o in tr_d if o != x]
        if others:
            oof[x] = fit_prob(kind, pd.concat(others, ignore_index=True), tr_d[x], cols)
    thr_f1 = choose_f1(tr_d, oof, nobj, extent_aware=True) if oof else 0.5
    tr_all = pd.concat(tr_d.values(), ignore_index=True)
    tot, n_tot = np.zeros(4, int), sum(nobj[k] for k in test_names)
    for te in test_names:
        f = data[te][0]
        if f.empty:
            continue
        p = fit_prob(kind, tr_all, f, cols)
        m = S5.detect(f, p, thr_f1, extent_aware=True)
        tot += S3.count(f, m)
    return tot, n_tot, thr_f1


def run(a):
    files = a.files or find_pc3d_files(a.pc3d_dir)
    if not files:
        sys.exit(f"No Soufflot*.ply files found in {a.pc3d_dir}")
    out = Path(a.out)
    cache = Path(a.cache_dir) if getattr(a, "cache_dir", None) else (out / "cache")
    cache.mkdir(parents=True, exist_ok=True)
    out.mkdir(parents=True, exist_ok=True)
    modes = ["raw"]
    if a.ref_hist:
        modes += ["v1_frozen", "tail_preserve"]
    cols_base = S5.BASE + S5.CTX + S6.NEW
    cols_v2 = cols_base + ["raw_refl_mean", "raw_refl_p90", "raw_sat"] + F2.V2_COLS
    L = [f"Paris-CARLA-3D RetroScan Evaluation (timestamp={time.strftime('%Y-%m-%d %H:%M:%S')}, files={[Path(f).stem for f in files]})"]
    for lm in modes:
        data = {Path(f).stem: extract_one(f, cache, lut_mode=lm, ref_hist=a.ref_hist, ts=tuple(a.ts)) for f in files}
        use_cols = [c for c in cols_v2 if any((c in df.columns and df[c].notna().any()) for df, _ in data.values())]
        L.append(f"\n===== LUT mode: {lm} =====")
        for kind in ("rf", "hgb"):
            if a.mode in ("official", "both") and all(k in data for k in TRAIN_OFF + TEST_OFF):
                c, n, th = eval_split(data, TRAIN_OFF, TEST_OFF, kind, use_cols)
                L.append(f"  official ({kind}, thr {th:.2f}): {S6.fmt(c, n)}")
            if a.mode in ("lofo", "both"):
                names = sorted(data)
                tot, n_tot = np.zeros(4, int), 0
                for s in names:
                    tr = [x for x in names if x != s]
                    c, n, _ = eval_split(data, tr, [s], kind, use_cols)
                    tot += c; n_tot += n
                L.append(f"  lofo-{len(names)} ({kind}): {S6.fmt(tot, n_tot)}")
    (out / "pc3d_summary.txt").write_text("\n".join(L), encoding="utf-8")
    print("\n".join(L))


def selftest():
    d = tempfile.mkdtemp()
    files = []
    for i in range(3):
        sub = Path(d) / f"f{i}"
        sub.mkdir()
        p = Path(A.synth(str(sub), "pc3d"))
        dst = Path(d) / f"Soufflot{i}.ply"
        p.replace(dst)
        files.append(dst)
    run(argparse.Namespace(pc3d_dir=d, files=files, out=str(Path(d) / "out"), mode="lofo", ref_hist=None, ts=[60, 101]))
    txt = (Path(d) / "out" / "pc3d_summary.txt").read_text(encoding="utf-8")
    assert "lofo-3 (rf)" in txt and "lofo-3 (hgb)" in txt, txt
    print("PC3D_EVAL SELFTEST OK")


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        sys.exit(selftest())
    ap = argparse.ArgumentParser()
    ap.add_argument("--pc3d-dir", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--cache-dir", help="optional directory for extracted per-file CSV caches (defaults to <out>/cache)")
    ap.add_argument("--mode", choices=["official", "lofo", "both"], default="both")
    ap.add_argument("--ref-hist", help="optional pll3d_reflectance_hist.json for v1_frozen vs tail_preserve LUT")
    ap.add_argument("--ts", type=int, nargs="+", default=[60, 80, 101])
    a = ap.parse_args()
    a.files = None
    run(a)

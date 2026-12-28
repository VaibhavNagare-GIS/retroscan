"""E2: the Paris-Lille-3D model, unchanged, applied to YEG3D. Runs in Colab (it needs the cached Paris-Lille-3D training features in the work folder).
Trains exactly as retroscan_apply.train (all three Paris-Lille-3D sections, thresholds from out-of-fold predictions there), then scores each YEG3D zone
from the features the lab PC made (intensity already mapped to the Paris-Lille-3D scale, local ground height). No YEG3D label is used for training or thresholds.
Inputs folder holds zone1_features.csv, zone1_signs.csv, ... zone7_*.csv (made by the pack command in the instructions).
  python yeg3d_e2.py --ply-dir $P/ply --work-dir $P/work --inputs $P/yeg3d_e2 --out $P/out_e2
  python yeg3d_e2.py --selftest"""
import argparse, sys, tempfile, types
from pathlib import Path
import numpy as np, pandas as pd
from sklearn.metrics import roc_auc_score, average_precision_score
import retroscan_apply as A, retroscan_step3 as S3, retroscan_step5 as S5, retroscan_step6 as S6


def score(rf, cols, thr, feats, nsigns, out=None):
    pool, lines, n_all = {"f1": np.zeros(4, int), "precision": np.zeros(4, int)}, [], 0
    for z in sorted(feats):
        df, n = feats[z], nsigns[z]
        p = S5.proba(rf, df, cols)
        n_all += n
        y = S3.is_tp(df).to_numpy()
        lines.append(f"zone {z} cluster ranking, threshold free: ROC AUC {roc_auc_score(y, p):.3f}, average precision {average_precision_score(y, p):.3f}")
        for op, t in (("f1", thr[0]), ("precision", thr[1])):
            m = S5.detect(df, p, t)
            c = S3.count(df, m)
            pool[op] += c
            lines.append(f"zone {z} {op:<9} thr {t:.2f}  {S6.fmt(c, n)}")
            if out:
                df[m].assign(p=p[m], op=op, zone=z)[["zone", "op", "T", "cx", "cy", "cz", "n", "refl_mean", "p", "maj_class", "maj_label"]].to_csv(Path(out) / f"zone{z}_{op}_detections.csv", index=False)
    lines.append("")
    lines += [f"POOLED {op:<9} {S6.fmt(pool[op], n_all)}" for op in pool]
    return lines


def main(a):
    rf, cols, thr = A.train(types.SimpleNamespace(ply=a.ply, work=a.work, names=a.names, ts=a.ts, vox=0.1, eps=0.3, prec=a.prec))
    zs = sorted(int(p.name.split("_")[0][4:]) for p in Path(a.inputs).glob("zone*_features.csv"))
    feats = {z: pd.read_csv(Path(a.inputs) / f"zone{z}_features.csv") for z in zs}
    nsigns = {z: len(pd.read_csv(Path(a.inputs) / f"zone{z}_signs.csv")) for z in zs}
    Path(a.out).mkdir(parents=True, exist_ok=True)
    L = [f"E2 unchanged Paris-Lille-3D model on YEG3D zones {zs}; model trained on {a.names}; thresholds from Paris-Lille-3D training predictions: F1 point {thr[0]:.2f}, precision point {thr[1]:.2f}", ""] + score(rf, cols, thr, feats, nsigns, a.out)
    (Path(a.out) / "E2_summary.txt").write_text("\n".join(L))
    print("\n".join(L))


def selftest():
    d = S5.selftest()
    base = types.SimpleNamespace(ply=d, work=d, names=["A", "B", "C"], ts=[60, 101], vox=.1, eps=.3, prec=.8)
    frames, _ = S6.load(base)
    inp = Path(d) / "e2in"
    inp.mkdir()
    objs = pd.read_csv(d + "/objects.csv")
    n = int((objs[objs["class"] == A.SIGN].dataset == "A").sum())
    frames["A"].to_csv(inp / "zone1_features.csv", index=False)
    pd.DataFrame({"label": range(n), "cx": 0.0, "cy": 0.0, "cz": 0.0}).to_csv(inp / "zone1_signs.csv", index=False)
    main(argparse.Namespace(ply=d, work=d, names=["A", "B", "C"], ts=[60, 101], prec=.8, inputs=str(inp), out=d + "/e2out"))
    s = (Path(d) / "e2out" / "E2_summary.txt").read_text()
    assert "POOLED f1" in s and "hit" in s
    print("E2 SELFTEST OK")


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        sys.exit(selftest())
    p = argparse.ArgumentParser()
    p.add_argument("--ply-dir", dest="ply", required=True); p.add_argument("--work-dir", dest="work", required=True); p.add_argument("--inputs", required=True)
    p.add_argument("--out", required=True); p.add_argument("--names", nargs="+", default=["Lille1", "Lille2", "Paris"]); p.add_argument("--prec", type=float, default=0.8); p.add_argument("--ts", type=int, nargs="+", default=[60, 80, 101])
    main(p.parse_args())

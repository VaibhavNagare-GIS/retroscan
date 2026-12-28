"""Why does a sign object get no sign cluster? For every scored sign object without a true-positive cluster, look at the clusters within 1.5 m of its centre
(3D, any threshold T) and say what is there. Read only (features.csv + signs.csv). Output: results/missed_signs.csv and a short table.
  python yeg3d_missed.py --work D:\\retroscan\\yeg3d_work
  python yeg3d_missed.py --selftest"""
import argparse, sys, tempfile
from pathlib import Path
import numpy as np, pandas as pd
from scipy.spatial import cKDTree
import yeg3d_io as IO
from retroscan_step2 import SIGN

NAMES = {0: "BikeLane", 1: "Building", 2: "Crosswalk", 3: "Fence", 4: "HighVegetation", 5: "LowVegetation", 6: "Marking", 7: "Median", 8: "NotClassified", 9: "OtherRoad",
         10: "Pole", 11: "Road", 12: "SharedPathway", 13: "Sidewalk", 14: "Sign", 15: "Signal", 16: "Vehicle", 17: "Walkway", 0: "Unlabelled", SIGN: "Sign"}
R = 1.5


def diagnose(f, g):
    tp = (f.maj_class == SIGN) & (f.maj_share >= 0.5)
    miss = g[~g.label.isin(set(f[tp].maj_label))]
    tree = cKDTree(f[["cx", "cy", "cz"]].to_numpy())
    rows = []
    for _, s in miss.iterrows():
        idx = tree.query_ball_point([s.cx, s.cy, s.cz], R)
        c = f.iloc[idx]
        if c.empty:
            rows.append(dict(label=s.label, what="no cluster within 1.5 m (at any T)", cls="", share=np.nan, n_cluster=0, n_sign=s.n))
            continue
        b = c.sort_values("n", ascending=False).iloc[0]                     # biggest cluster near the sign
        mine = (c.maj_label == s.label).any()
        other_sign = ((c.maj_class == SIGN) & (c.maj_label != s.label) & (c.maj_share >= 0.5)).any()
        what = "another sign object owns the cluster (merged signs)" if other_sign else ("cluster is mostly this sign but under the 50% purity rule" if mine else "bright non-sign points dominate the cluster")
        rows.append(dict(label=s.label, what=what, cls=NAMES.get(int(b.maj_class), str(b.maj_class)), share=float(b.maj_share), n_cluster=int(b.n), n_sign=s.n))
    return pd.DataFrame(rows)


def run(work, zones):
    out, L = [], []
    for z in zones:
        zd = Path(work) / f"zone{z}"
        r = diagnose(pd.read_csv(zd / "features.csv"), pd.read_csv(zd / "signs.csv"))
        out.append(r.assign(zone=z))
        L.append(f"zone {z}: {len(r)} sign objects without a sign cluster")
    r = pd.concat(out, ignore_index=True)
    L += ["", f"all zones: {len(r)} sign objects have no sign cluster at any T. What is there:", r.what.value_counts().to_string(), "",
          "class of the biggest nearby cluster (for the non-empty cases):", r[r.cls != ""].cls.value_counts().to_string(), "",
          f"median size: sign {r.n_sign.median():.0f} points, biggest nearby cluster {r[r.n_cluster > 0].n_cluster.median():.0f} points"]
    Path(work, "results").mkdir(exist_ok=True)
    r.to_csv(Path(work) / "results" / "missed_signs.csv", index=False)
    (Path(work) / "results" / "missed_summary.txt").write_text("\n".join(L))
    print("\n".join(L))


def selftest():
    rng = np.random.default_rng(0)
    base = dict(maj_share=1.0, n=100, T=60)
    f = pd.DataFrame([dict(cx=0, cy=0, cz=0, maj_class=SIGN, maj_label=1, **base),            # sign 1: found
                      dict(cx=10, cy=0, cz=0, maj_class=SIGN, maj_label=9, **base),           # cluster of sign 9 sits on sign 2: merged
                      dict(cx=20, cy=0, cz=0, maj_class=10, maj_label=0, **base),             # pole cluster on sign 3
                      dict(cx=30.5, cy=0, cz=0, maj_class=SIGN, maj_label=4, maj_share=0.4, n=100, T=60)])   # mostly sign 4 but under 50%
    g = pd.DataFrame([dict(label=l, cx=x, cy=0.0, cz=0.0, n=500) for l, x in ((1, 0), (2, 10.2), (3, 20.1), (4, 30), (5, 100))])
    r = diagnose(f, g).set_index("label")
    assert 1 not in r.index and r.loc[2, "what"].startswith("another sign") and r.loc[3, "what"].startswith("bright non-sign") and r.loc[3, "cls"] == "Pole"
    assert r.loc[4, "what"].startswith("cluster is mostly") and r.loc[5, "what"].startswith("no cluster"), r
    print("MISSED SELFTEST OK")


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        sys.exit(selftest())
    p = argparse.ArgumentParser()
    p.add_argument("--work", required=True); p.add_argument("--zones", type=int, nargs="+", default=[1, 2, 3, 4, 5, 6, 7])
    a = p.parse_args()
    run(a.work, a.zones)

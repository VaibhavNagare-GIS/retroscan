"""Rule baseline (no machine learning) with the same leave-one-zone-out protocol and the same 40 m buffer as yeg3d_model.py.
The rules are the frozen RetroScan rule grid (retroscan_step3.GRID): size, shape, flatness, minimum height and brightness limits, tuned on the training zones only
(best F1, then fewer detections), then applied unchanged to the test zone. Shows what the random forest adds.
  python yeg3d_rules.py --root D:\\retroscan\\YEG3D --work D:\\retroscan\\yeg3d_work
  python yeg3d_rules.py --selftest"""
import argparse, sys, tempfile
from pathlib import Path
import numpy as np, pandas as pd
from scipy.spatial import cKDTree
import yeg3d_io as IO
from yeg3d_model import load_zone, fake_zones, BUF
import retroscan_step3 as S3, retroscan_step6 as S6

TS = (60, 80, 101)


def loso_rules(Z):
    res = {}
    for s in sorted(Z):
        tree = cKDTree(Z[s]["tr"][:, :2])
        frames, nob, secs = {}, {}, []
        for o in sorted(Z):
            if o == s:
                continue
            f, g, off = Z[o]["f"], Z[o]["sg"], Z[o]["off"]
            f = f[tree.query(np.c_[f.cx + off[0], f.cy + off[1]])[0] >= BUF]
            nob[o] = int((tree.query(np.c_[g.cx + off[0], g.cy + off[1]])[0] >= BUF).sum())
            for T in TS:
                frames[(o, T)] = f[f["T"] == T].reset_index(drop=True)
            secs.append(o)
        th = S3.best(frames, secs, nob, TS)
        ft = Z[s]["f"]
        ft = ft[ft["T"] == th["T"]]
        res[s] = (th, S3.count(ft, S3.accept(ft, th)))
    return res


def main(a):
    zs = [z for z in a.zones if (Path(a.work) / f"zone{z}" / "features.csv").exists()]
    Z = {z: load_zone(a.work, a.root, z) for z in zs}
    res = loso_rules(Z)
    n = sum(len(Z[z]["sg"]) for z in zs)
    L = [f"Rule baseline, leave-one-zone-out on zones {zs}, rules tuned on training zones only (buffer {BUF:.0f} m)"]
    for z in zs:
        th, c = res[z]
        L.append(f"zone {z}  rules {th}\n   {S6.fmt(c, len(Z[z]['sg']))}")
    L.append("\nPOOLED  " + S6.fmt(sum(c for _, c in res.values()), n))
    out = Path(a.work) / "results"
    out.mkdir(exist_ok=True)
    (out / "RULES_summary.txt").write_text("\n".join(L))
    print("\n".join(L))


def selftest():
    root, work = fake_zones(tempfile.mkdtemp())
    main(argparse.Namespace(root=str(root), work=str(work), zones=[1, 2, 3, 4]))
    assert (Path(work) / "results" / "RULES_summary.txt").exists()
    print("RULES SELFTEST OK")


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        sys.exit(selftest())
    p = argparse.ArgumentParser()
    p.add_argument("--root", required=True); p.add_argument("--work", required=True); p.add_argument("--zones", type=int, nargs="+", default=[1, 2, 3, 4, 5, 6, 7])
    a = p.parse_args()
    a.root = str(IO.find_root(a.root))
    main(a)

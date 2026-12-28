"""Plan stage 4 ceiling check, exact version: share of scored sign objects that have at least 10 points (the minimum cluster size) INSIDE the candidate height
band (0.4 to 6 m above the local road, as the detector sees it) at or above T on the Paris-Lille-3D scale, for several T, per zone and pooled, plus the Paris-Lille percentile rank of each T. Uses only sign points and brightness, never a model score.
Plan rule: if fewer than 85% of sign objects have enough bright points at T=60, lower T to the next lower percentile rank.
  python yeg3d_ceiling.py --work D:\\retroscan\\yeg3d_work --hist D:\\retroscan\\pll3d_reflectance_hist.json
  python yeg3d_ceiling.py --selftest"""
import argparse, sys, tempfile
from pathlib import Path
import numpy as np, pandas as pd
import yeg3d_io as IO
from retroscan_apply import DT
from retroscan_step2 import SIGN, HMIN, HMAX
from yeg3d_ground import lookup_ground

LAD, NMIN = (30, 40, 50, 60, 70, 80, 90, 101), 10


def zone_counts(w, z, chunk=8_000_000, hmin=HMIN, hmax=HMAX):
    zd = Path(w) / f"zone{z}"
    lut = np.array(IO.jload(Path(w) / "calib" / "lut.json")["zones"][str(z)], "f4")
    sg = pd.read_csv(zd / "signs.csv")
    with np.load(Path(w) / "calib" / f"ground_zone{z}.npz") as g:
        keys, hh = g["keys"], g["h"]
    acc = {T: np.zeros(int(sg.label.max()) + 1, np.int64) for T in LAD}
    mm = np.memmap(zd / "points.dat", DT, "r")
    try:
        for i in range(0, len(mm), chunk):
            c = mm[i:i + chunk]
            c = np.array(c[c["class"] == SIGN])
            if len(c):
                hloc, _ = lookup_ground(keys, hh, c["x_origin"], c["y_origin"], c["z_origin"])
                hs = c["z"].astype("f8") - (c["z_origin"].astype("f8") - hloc)             # height above the local road, as in yeg3d_featurize
                inb = (hs >= hmin) & (hs <= hmax)
                r = lut[np.clip(np.rint(c["reflectance"]), 0, 255).astype(int)]
                for T in LAD:
                    acc[T] += np.bincount(c["label"][inb & (r >= T)].astype(np.int64), minlength=len(acc[T]))
    finally:
        del mm
    return {T: int((acc[T][sg.label.to_numpy()] >= NMIN).sum()) for T in LAD}, len(sg)


def run(work, hist, zones):
    H = np.array(IO.jload(hist)["hist"], float)
    rank = {T: H[:T].sum() / H.sum() for T in LAD}
    res = {z: zone_counts(work, z) for z in zones}
    tot = sum(n for _, n in res.values())
    L = ["ceiling: share of scored sign objects with at least %d points at or above T (matched scale)" % NMIN,
         "T                      " + "  ".join(f"{T:>6}" for T in LAD),
         "Paris-Lille rank of T  " + "  ".join(f"{rank[T]:>6.1%}" for T in LAD)]
    for z in zones:
        c, n = res[z]
        L.append(f"zone {z} ({n:>3} signs)    " + "  ".join(f"{c[T] / n:>6.1%}" for T in LAD))
    L.append(f"POOLED ({tot} signs)   " + "  ".join(f"{sum(res[z][0][T] for z in zones) / tot:>6.1%}" for T in LAD))
    pooled60 = sum(res[z][0][60] for z in zones) / tot
    L.append(f"pooled ceiling at T=60: {pooled60:.1%}  ->  " + ("meets the 85% rule, keep T = 60, 80, 101" if pooled60 >= .85 else "BELOW 85%: the plan says lower T to the next lower percentile rank (pick from the table above)"))
    Path(work, "results").mkdir(exist_ok=True)
    Path(work, "results", "ceiling.txt").write_text("\n".join(L))
    print("\n".join(L))


def selftest():
    import yeg3d_convert as C, yeg3d_ground as G
    d = tempfile.mkdtemp()
    root, work = IO.fake_root(d), d + "/w"
    C.main(argparse.Namespace(root=str(root), work=work, zone=1, force=False))
    G.run(root, work, [1])
    IO.jdump(dict(mode="global", zones={"1": list(range(256))}), work + "/calib/lut.json")
    h = np.ones(256)
    IO.jdump(dict(hist=h.tolist()), d + "/h.json")
    run(work, d + "/h.json", [1])
    c, n = zone_counts(work, 1)
    assert n == 3 and c[60] == 3 and c[101] == 3, (c, n)        # fake signs are about 190 bright, 400 points each, 1.5 to 2.3 m above the road
    assert zone_counts(work, 1, hmin=5.0)[0][60] == 0, "points outside the height band must not count"
    print("CEILING SELFTEST OK")


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        sys.exit(selftest())
    p = argparse.ArgumentParser()
    p.add_argument("--work", required=True); p.add_argument("--hist", required=True); p.add_argument("--zones", type=int, nargs="+", default=[1, 2, 3, 4, 5, 6, 7])
    a = p.parse_args()
    run(a.work, a.hist, a.zones)

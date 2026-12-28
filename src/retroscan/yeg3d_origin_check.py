"""Is the trajectory a good stand-in for the scanner position? Looks at road points only (label 11): horizontal distance from the scanner position.
A roof scanner cannot see the road directly below it, so with accurate positions there is a sharp empty zone close to the vehicle. If the share of road points
under 3 m or 5 m differs a lot between zones, or is large, the positions are smeared and range/angle features are less trustworthy. Diagnostic only, no pass or fail.
  python yeg3d_origin_check.py --work D:\\retroscan\\yeg3d_work
  python yeg3d_origin_check.py --selftest"""
import argparse, sys, tempfile
from pathlib import Path
import numpy as np
import yeg3d_io as IO
from retroscan_apply import DT

BINS = np.arange(0, 20.01, 0.25)


def zone_stats(p, chunk=8_000_000):
    mm = np.memmap(p, DT, "r")
    h = np.zeros(len(BINS) - 1)
    for i in range(0, len(mm), chunk):
        c = np.array(mm[i:i + chunk])
        c = c[c["class"] == 11]
        h += np.histogram(np.hypot(c["x"].astype("f8") - c["x_origin"], c["y"].astype("f8") - c["y_origin"]), BINS)[0]
    del mm
    cdf = np.cumsum(h) / h.sum()
    q = lambda p_: BINS[1:][np.searchsorted(cdf, p_)]
    return dict(n=int(h.sum()), under3=float(cdf[11]), under5=float(cdf[19]), d1=q(.01), d5=q(.05), d50=q(.5))


def run(work, zones):
    L = ["horizontal distance of road points from the scanner position (m)", "zone   road points   share<3m   share<5m   1%-point   5%-point   median"]
    for z in zones:
        s = zone_stats(Path(work) / f"zone{z}" / "points.dat")
        L.append(f"{z:>4} {s['n']:>13,} {s['under3']:>10.2%} {s['under5']:>10.2%} {s['d1']:>10.2f} {s['d5']:>10.2f} {s['d50']:>8.2f}")
    Path(work, "results").mkdir(exist_ok=True)
    Path(work, "results", "origin_check.txt").write_text("\n".join(L))
    print("\n".join(L))


def selftest():
    import yeg3d_convert as C
    d = tempfile.mkdtemp()
    root = IO.fake_root(d)
    C.main(argparse.Namespace(root=str(root), work=d + "/w", zone=1, force=False))
    s = zone_stats(Path(d) / "w" / "zone1" / "points.dat")
    assert s["n"] > 1000 and 0 < s["under5"] < 0.5 and s["d50"] > 5, s
    run(d + "/w", [1])
    print("ORIGIN SELFTEST OK")


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        sys.exit(selftest())
    p = argparse.ArgumentParser()
    p.add_argument("--work", required=True); p.add_argument("--zones", type=int, nargs="+", default=[1, 2, 3, 4, 5, 6, 7])
    a = p.parse_args()
    run(a.work, a.zones)

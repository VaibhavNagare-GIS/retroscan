"""Save the reflectance histogram (256 bins) of the Paris-Lille-3D training sections to a small json.
Only points within --rmax metres of the scanner are counted (default 20, the same cut RetroScan and the YEG3D conversion use),
so the two histograms describe the same range window. Needed for the label-free intensity match (YEG3D plan, stage 3) and for E2.
Colab:  !python $P/pll3d_reflectance_hist.py $P/ply/Lille1.ply $P/ply/Lille2.ply $P/ply/Paris.ply --out $P/pll3d_reflectance_hist.json
Check:  !python $P/pll3d_reflectance_hist.py --selftest"""
import argparse, json, os, sys, tempfile
import numpy as np
import retroscan_audit as A


def hist(files, rmax):
    A.NEED = []
    H, per, tot = np.zeros(256), {}, {}
    for f in files:
        v = A.open_ply(f)
        h, n = np.zeros(256), 0
        for i in range(0, len(v), 5_000_000):
            s = v[i:i + 5_000_000]
            m = np.sqrt(sum((np.asarray(s[a]).astype("f8") - np.asarray(s[a + "_origin"])) ** 2 for a in "xyz")) <= rmax
            r = np.asarray(s["reflectance"])[m]
            h += np.bincount(np.clip(np.rint(r), 0, 255).astype(int), minlength=256)
            n += len(s)
        per[os.path.basename(f)], tot[os.path.basename(f)] = h.tolist(), n
        H += h
    return H, per, tot


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        import retroscan_apply as P
        d = tempfile.mkdtemp()
        f = P.synth(d, "pll")                                  # fake street, scanner at (0,0,2.71); some points lie beyond 20 m and a 5 m cut must remove many
        H20, _, tot = hist([f], 20.0); H5, _, _ = hist([f], 5.0)
        assert tot[os.path.basename(f)] >= H20.sum() > H5.sum() > 0, (tot, H20.sum(), H5.sum())
        print("HIST SELFTEST OK", int(H20.sum()), int(H5.sum()))
        sys.exit()
    ap = argparse.ArgumentParser(); ap.add_argument("files", nargs="+"); ap.add_argument("--out", required=True); ap.add_argument("--rmax", type=float, default=20.0)
    a = ap.parse_args()
    H, per, tot = hist(a.files, a.rmax)
    cdf = np.cumsum(H) / H.sum()
    with open(a.out, "w") as fo:
        json.dump(dict(hist=H.tolist(), per_file=per, points=int(H.sum()), points_in_files=tot, rmax=a.rmax), fo)
    print("points within", a.rmax, "m:", int(H.sum()), "of", sum(tot.values()), "| value at percentile 50/90/99/99.9:", [int(np.searchsorted(cdf, q)) for q in (.5, .9, .99, .999)])

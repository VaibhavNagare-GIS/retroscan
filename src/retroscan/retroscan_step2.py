"""RetroScan step 2. Needs the cache that retroscan_audit.py made (same --work-dir).
(a) per ground-truth sign object: how many bright points sit in the sensor-based height band,
    so we know the recall ceiling of ANY brightness+height detector before building one;
(b) cache the candidate points (height band + brightness floor) for the clustering step.
Colab: !python retroscan_step2.py --ply-dir <dir with the .ply and classes.xml> --work-dir <same work dir>
"""
import argparse, os, re, shutil, sys
import numpy as np, pandas as pd
from numpy.lib.recfunctions import repack_fields
from retroscan_audit import open_ply, SENSOR_H

SIGN, BOARD = 302020600, 302020700     # traffic sign, signboard (classes.xml, checked against the audit)
TS, NS = (60, 80, 101, 120), (10, 30, 80)     # brightness thresholds, minimum bright points per object
KEEP = ["x", "y", "z", "x_origin", "y_origin", "z_origin", "reflectance", "label", "class"]
HMIN, HMAX = 0.4, 6.0                  # m above ground, as in the paper, but ground = sensor height model


def local(src, n):
    """ponytail: same copy rule as retroscan_audit.main, merge if a third script needs it."""
    sz = os.path.getsize(src)
    if not src.startswith("/content/drive"):
        return src, sz
    p = f"/content/ply_local/{n}_{sz}.ply"
    if not os.path.exists(p):
        os.makedirs("/content/ply_local", exist_ok=True)
        if shutil.disk_usage("/content").free < sz * 1.2:
            sys.exit("not enough local disk to copy " + src)
        shutil.copy(src, p + ".part")
        os.replace(p + ".part", p)
    return p, sz


def objects(S, name):
    """One row per ground-truth sign object, from the cached sign points."""
    hs = S["z"] - (S["z_origin"] - SENSOR_H)
    df = pd.DataFrame({"class": S["class"], "label": S["label"], "refl": S["reflectance"], "x": S["x"], "y": S["y"],
                       "z": S["z"], "r": np.sqrt(sum((S[a].astype("f4") - S[a + "_origin"]) ** 2 for a in "xyz")),
                       "band": (hs >= HMIN) & (hs <= HMAX)})
    df["sat"] = df.refl == 255
    k = ["class", "label"]
    ptp = lambda s: s.max() - s.min()
    o = df.groupby(k).agg(n=("refl", "size"), refl_p50=("refl", "median"), sat=("sat", "mean"), r_med=("r", "median"),
                          in_band=("band", "sum"), dx=("x", ptp), dy=("y", ptp), dz=("z", ptp))
    o["refl_p90"] = df.groupby(k).refl.quantile(0.9)
    for t in TS:
        o[f"b{t}"] = df[df.band & (df.refl >= t)].groupby(k).size()
    o = o.fillna(0).reset_index()
    o["width"] = np.hypot(o.dx, o.dy)
    o.insert(0, "dataset", name)
    return o


def ceiling(o):
    """Objects reachable by any detector that needs N or more bright points in the band."""
    rows = []
    for (d, c), g in o.groupby(["dataset", "class"]):
        for t in TS:
            rows.append([d, c, t, len(g)] + [int((g[f"b{t}"] >= n).sum()) for n in NS])
    return pd.DataFrame(rows, columns=["dataset", "class", "T", "objects"] + [f">={n}pts" for n in NS])


def candidates(v, tmin, chunk, cap=30_000_000):
    out, tot = [], 0
    for i in range(0, len(v), chunk):
        print(f"  candidates {i // chunk + 1}/{-(-len(v) // chunk)}", flush=True)
        s = v[i:i + chunk]
        m = ((s["z"] - (s["z_origin"] - SENSOR_H)) >= HMIN) & ((s["z"] - (s["z_origin"] - SENSOR_H)) <= HMAX) \
            & (s["reflectance"] >= tmin)
        if m.any():
            out.append(repack_fields(s[m][KEEP]))
            tot += int(m.sum())
        if tot > cap:
            sys.exit(f"over {cap} candidates, raise --tmin")
    return np.concatenate(out)


def names_from_xml(path):
    with open(path, encoding="utf-8") as f:
        return {int(a): b for a, b in re.findall(r'<class id="(\d+)" en="([^"]*)"', f.read())}


def main(a):
    names = names_from_xml(f"{a.ply}/classes.xml")
    objs, rep = [], []
    for n in a.names:
        src = f"{a.ply}/{n}.ply"
        sz = os.path.getsize(src)
        cache = f"{a.work}/cache/{n}_{sz}"
        if not os.path.exists(cache + "_b.npz"):
            sys.exit(f"no audit cache for {n}, run retroscan_audit.py first")
        with np.load(cache + "_b.npz") as zf:
            objs.append(objects(zf["signs"], n))
        cf = f"{cache}_cand_t{a.tmin}.npz"
        if not os.path.exists(cf):
            path, _ = local(src, n)
            v = open_ply(path)
            C = candidates(v, a.tmin, a.chunk)
            np.savez(cf + ".tmp.npz", cand=C)
            os.replace(cf + ".tmp.npz", cf)
            del v, C
        with np.load(cf) as zf:
            C = zf["cand"]
        t = pd.read_csv(cache + "_classes.csv").set_index("class")
        vc = pd.Series(C["class"]).value_counts()
        rep.append(f"\n===== {n}: {len(C):,} candidates (height band, reflectance >= {a.tmin}) =====")
        rep.append(f"traffic sign points kept {vc.get(SIGN, 0) / t.n_points[SIGN]:.1%}, "
                   f"signboard points kept {vc.get(BOARD, 0) / t.n_points[BOARD]:.1%}")
        rep.append("top candidate classes (these are the false positive sources):")
        for c, k in vc.head(8).items():
            rep.append(f"  {c} {names.get(c, '?'):<22} {k:>10,}  ({k / t.n_points[c]:.1%} of that class)")
    o = pd.concat(objs)
    o.to_csv(a.work + "/objects.csv", index=False)
    rep.append("\n===== recall ceiling: ground-truth objects with at least N points in band and >= T reflectance =====")
    rep.append(ceiling(o).to_string(index=False))
    s = o[o["class"] == SIGN].groupby("dataset")[["n", "in_band", "width", "dz", "r_med", "refl_p50", "refl_p90", "sat"]]
    rep.append("\ntraffic sign objects, 10th / 50th / 90th percentile:")
    rep.append(s.quantile([0.1, 0.5, 0.9]).round(2).to_string())
    txt = "\n".join(rep)
    with open(a.work + "/step2_report.txt", "w", encoding="utf-8") as fo:
        fo.write(txt)
    print(txt)


def selftest():
    """Two fake objects with known counts, then assert the table."""
    dt = np.dtype([(n, "<f4") for n in ["x", "y", "z", "x_origin", "y_origin", "z_origin"]] +
                  [("reflectance", "u1"), ("label", "<u4"), ("class", "<u4")])
    S = np.zeros(10, dt)
    S["z_origin"], S["x"] = 2.71, np.arange(10)
    S["z"] = 1.0                                    # 1 m above ground: inside the band
    S["class"], S["label"] = SIGN, [1] * 6 + [2] * 4
    S["reflectance"] = [255, 200, 130, 70, 30, 30, 10, 10, 10, 120]
    o = objects(S, "t").set_index("label")
    assert o.n.tolist() == [6, 4] and o.b60.tolist() == [4, 1] and o.b101.tolist() == [3, 1] and o.sat[1] == 1 / 6
    S["z"][:6] = 20.0                               # now object 1 is outside the band
    assert objects(S, "t").set_index("label").b60.tolist() == [0, 1]
    print("SELFTEST OK")


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        sys.exit(selftest())
    p = argparse.ArgumentParser()
    p.add_argument("--ply-dir", dest="ply", required=True)
    p.add_argument("--work-dir", dest="work", required=True)
    p.add_argument("--names", nargs="+", default=["Lille1", "Lille2", "Paris"])
    p.add_argument("--chunk", type=int, default=3_000_000)
    p.add_argument("--tmin", type=int, default=60, help="brightness floor for candidate points")
    main(p.parse_args())

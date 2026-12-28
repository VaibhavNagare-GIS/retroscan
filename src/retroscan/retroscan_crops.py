"""RetroScan audit crops: one small PLY per case (false positives, misses, a few true positives) to check by eye in CloudCompare.
Colab: !python retroscan_crops.py --ply-dir <ply dir> --work-dir <work dir> --accepted <work>/step5_accepted.csv --missed <work>/step5_missed.csv
Writes <work>/crops/*.ply and <work>/audit_cases.csv (fill the verdict and notes columns, send the CSV back).
"""
import argparse, glob, os, re, sys
import numpy as np, pandas as pd
from scipy.spatial import cKDTree
from retroscan_audit import open_ply, SENSOR_H
from retroscan_step2 import local, SIGN

R = 3.5                        # crop radius in metres
OUT = np.dtype([("x", "<f4"), ("y", "<f4"), ("z", "<f4"), ("reflectance", "u1"), ("class", "<u4"), ("label", "<u4")])


def build_cases(a):
    acc, mis = pd.read_csv(a.accepted), pd.read_csv(a.missed)
    if "op" in acc:
        acc = acc[acc.op == a.op]
    rows = []

    def take(d, k):
        return d.sample(min(k, len(d)), random_state=0)
    fp = acc[~acc.tp]
    for g, d in (("FP", take(fp, 40)), ("TP", take(acc[acc.tp], 10))):
        rows += [dict(group=g, section=r.section, label=np.nan, x=r.cx, y=r.cy, z=r.cz, predicted=r.class_name, p=r.p, T=r.T, n=r.n)
                 for r in d.itertuples()]
    if "cx" not in mis or mis.cx.isna().any():       # centroids of ground-truth sign objects from the audit cache
        cen = {}
        for s in mis.section.unique():
            S = np.load(glob.glob(f"{a.work}/cache/{s}_*_b.npz")[0])["signs"]
            S = S[S["class"] == SIGN]
            cen[s] = pd.DataFrame({"label": S["label"], "x": S["x"], "y": S["y"], "z": S["z"]}).groupby("label").mean()
        mis = mis.assign(cx=[cen[r.section].loc[r.label].x for r in mis.itertuples()], cy=[cen[r.section].loc[r.label].y for r in mis.itertuples()],
                         cz=[cen[r.section].loc[r.label].z for r in mis.itertuples()])
    bright = (mis.owned_clusters > 0) | (mis.b60 >= 30)       # bright points exist, so a brightness detector had a chance
    must = {(x.split(":")[0], int(x.split(":")[1])) for x in a.must}          # e.g. Lille2:182 Paris:231
    force = mis[[(r.section, int(r.label)) in must for r in mis.itertuples()]]
    pick = pd.concat([take(mis[bright], 20), force]).drop_duplicates(["section", "label"])
    for g, d in (("MISSb", pick), ("MISSd", take(mis[~bright & ~mis.index.isin(pick.index)], 12))):
        rows += [dict(group=g, section=r.section, label=r.label, x=r.cx, y=r.cy, z=r.cz, predicted="", p=r.best_p, T=np.nan, n=r.n)
                 for r in d.itertuples()]
    df = pd.DataFrame(rows)
    df.insert(0, "case", [f"{g}_{i:02d}" for i, g in enumerate(df.group)])
    return df.assign(verdict="", facing="", bright_face="", notes="")


def write_ply(path, A):
    hdr = ("ply\nformat binary_little_endian 1.0\nelement vertex %d\nproperty float x\nproperty float y\nproperty float z\n"
           "property uchar reflectance\nproperty uint class\nproperty uint label\nend_header\n" % len(A))
    with open(path, "wb") as f:
        f.write(hdr.encode() + A.tobytes())


def crop(df, a):
    os.makedirs(a.work + "/crops", exist_ok=True)
    for s, d in df.groupby("section"):
        v = open_ply(local(f"{a.ply}/{s}.ply", s)[0])
        ctr = d[["x", "y", "z"]].to_numpy("f8")
        got = {c: [] for c in d.case}
        for i in range(0, len(v), a.chunk):
            print(f"  {s} {i // a.chunk + 1}/{-(-len(v) // a.chunk)}", flush=True)
            ch = v[i:i + a.chunk]
            P = np.stack([ch["x"], ch["y"], ch["z"]], 1).astype("f8")
            for case, idx in zip(d.case, cKDTree(P).query_ball_point(ctr, R)):
                if idx:
                    q = ch[np.array(idx)]
                    q = q[(q["z"] - (q["z_origin"] - SENSOR_H)) >= 0.15]          # drop the ground
                    A = np.zeros(len(q), OUT)
                    for k in OUT.names:
                        A[k] = q[k]
                    got[case].append(A)
        for r in d.itertuples():
            A = np.concatenate(got[r.case]) if got[r.case] else np.zeros(0, OUT)
            name = re.sub(r"[^A-Za-z0-9_.-]+", "_", f"{r.case}_{s}_{r.predicted or 'missed'}")
            write_ply(f"{a.work}/crops/{name}.ply", A)


def selftest():
    import tempfile, types
    d = tempfile.mkdtemp()
    cols = [("x", "float"), ("y", "float"), ("z", "float"), ("x_origin", "float"), ("y_origin", "float"), ("z_origin", "float"),
            ("GPS_time", "double"), ("reflectance", "uchar"), ("label", "uint"), ("class", "uint")]
    dt = np.dtype([(k, {"float": "<f4", "double": "<f8", "uchar": "u1", "uint": "<u4"}[t]) for k, t in cols])
    rng = np.random.default_rng(0)
    A = np.zeros(20000, dt)
    A["x"], A["y"], A["z"] = rng.uniform(0, 20, 20000), rng.uniform(0, 20, 20000), rng.uniform(0, 5, 20000)
    A["z_origin"], A["reflectance"], A["label"], A["class"] = 2.71, 100, 7, SIGN
    hdr = "ply\nformat binary_little_endian 1.0\nelement vertex %d\n" % len(A) + "".join(f"property {t} {k}\n" for k, t in cols) + "end_header\n"
    open(f"{d}/S.ply", "wb").write(hdr.encode() + A.tobytes())
    os.makedirs(d + "/cache")
    np.savez(f"{d}/cache/S_1_b.npz", signs=A[A["label"] == 7])
    pd.DataFrame([dict(section="S", T=60, cx=10.0, cy=10.0, cz=2.0, n=50, refl_mean=100.0, p=0.9, maj_class=1, class_name="floor lamp", tp=False)]
                 ).to_csv(d + "/acc.csv", index=False)
    pd.DataFrame([dict(section="S", label=7, n=20000, b60=100, b101=10, owned_clusters=1, best_p=0.1)]).to_csv(d + "/mis.csv", index=False)
    a = types.SimpleNamespace(ply=d, work=d, accepted=d + "/acc.csv", missed=d + "/mis.csv", chunk=10 ** 6, op="f1", must=[])
    df = build_cases(a)
    crop(df, a)
    df.to_csv(d + "/audit_cases.csv", index=False)
    fs = sorted(glob.glob(d + "/crops/*.ply"))
    assert len(fs) == 2 and len(df) == 2, fs
    raw = open(fs[0], "rb").read()
    n = int(re.search(rb"element vertex (\d+)", raw).group(1))
    assert len(raw) - raw.index(b"end_header\n") - 11 == n * OUT.itemsize and 0 < n < 20000
    print("SELFTEST OK")


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        selftest()
        sys.exit(0)
    p = argparse.ArgumentParser()
    p.add_argument("--ply-dir", dest="ply", required=True)
    p.add_argument("--work-dir", dest="work", required=True)
    p.add_argument("--accepted", required=True)
    p.add_argument("--missed", required=True)
    p.add_argument("--chunk", type=int, default=3_000_000)
    p.add_argument("--op", default="f1", help="which operating point of step6_accepted.csv to audit")
    p.add_argument("--must", nargs="*", default=[], help="misses to include whatever the sampling, as section:label, e.g. Lille2:182")
    a = p.parse_args()
    df = build_cases(a)
    crop(df, a)
    df.to_csv(a.work + "/audit_cases.csv", index=False)
    print(df.groupby("group").size().to_string(), "\ncrops written to", a.work + "/crops")

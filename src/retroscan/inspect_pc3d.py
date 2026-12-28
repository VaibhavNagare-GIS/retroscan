"""Read-only check of Paris-CARLA-3D real PLY files. Prints what the converter needs. Writes nothing.
Colab: !python inspect_pc3d.py f1.ply f2.ply ...   (semantic id 12 = TrafficSign, 6 = RoadLine, 7 = Road, per the dataset readme)"""
import sys, numpy as np
from scipy.spatial import cKDTree

TY = {"float": "<f4", "double": "<f8", "uchar": "u1", "char": "i1", "ushort": "<u2", "short": "<i2",
      "uint": "<u4", "int": "<i4", "float32": "<f4", "float64": "<f8", "uint8": "u1", "int32": "<i4",
      "uint32": "<u4", "uint16": "<u2", "int16": "<i2", "int8": "i1"}
SIGN, LINE, ROAD = 12, 6, 7

def read_ply(p):
    with open(p, "rb") as f:
        hdr = []
        while True:
            l = f.readline().decode("latin1").strip(); hdr.append(l)
            if l == "end_header": break
        off = f.tell()
    if "binary_little_endian" not in " ".join(hdr): sys.exit("not binary little endian: " + hdr[1])
    n = int([h for h in hdr if h.startswith("element vertex")][0].split()[2])
    dt = np.dtype([(h.split()[2], TY[h.split()[1]]) for h in hdr if h.startswith("property")])
    return np.memmap(p, dtype=dt, mode="r", offset=off, shape=(n,)), hdr

def objects(P, link=0.3):
    t = cKDTree(P); par = np.arange(len(P))
    def f(i):
        while par[i] != i: par[i] = par[par[i]]; i = par[i]
        return i
    for a, b in t.query_pairs(link): par[f(a)] = f(b)
    return np.array([f(i) for i in range(len(P))])

for p in sys.argv[1:]:
    V, hdr = read_ply(p); print("=====", p, "| points:", len(V)); print("fields:", V.dtype.names)
    I = np.asarray(V["intensity"]); sem = np.asarray(V["semantic"])
    print("intensity dtype", I.dtype, "min/max", I.min(), I.max(), "pcts 1/50/90/99/99.9", np.percentile(I, [1, 50, 90, 99, 99.9]).round(1))
    u, c = np.unique(sem, return_counts=True); print("semantic counts:", dict(zip(u.tolist(), c.tolist())))
    for k, nm in ((ROAD, "road"), (LINE, "roadline"), (SIGN, "sign")):
        a = I[sem == k]
        if len(a): print(f"intensity {nm}: n={len(a)} median={np.median(a):.1f} p90={np.percentile(a, 90):.1f}")
    m = sem == SIGN
    if m.any():
        P = np.c_[V["x"][m], V["y"][m], V["z"][m]]; r = objects(P); ids, cnt = np.unique(r, return_counts=True)
        print("sign objects (0.3 m linking):", len(ids), "| points/object 10/50/90 pct:", np.percentile(cnt, [10, 50, 90]).round(0))

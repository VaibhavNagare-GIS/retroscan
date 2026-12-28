"""Read-only PLY check (binary or ASCII). Prints fields, value ranges, label counts, and sign statistics. Writes nothing.
Colab examples:
  !python inspect_ply.py a.ply                                   (first look: field names and ranges)
  !python inspect_ply.py a.ply --label semantic --sign 12 --ref 7 6        (Paris-CARLA-3D: 12 sign, 7 road, 6 road line)
  !python inspect_ply.py a.ply --label <name> --sign <id> --intensity <name>   (YEG3D: names come from the first look)"""
import argparse, numpy as np
from scipy.spatial import cKDTree

TY = {"float": "<f4", "double": "<f8", "uchar": "u1", "char": "i1", "ushort": "<u2", "short": "<i2", "uint": "<u4", "int": "<i4",
      "float32": "<f4", "float64": "<f8", "uint8": "u1", "int8": "i1", "uint16": "<u2", "int16": "<i2", "uint32": "<u4", "int32": "<i4"}

def read(p):
    with open(p, "rb") as f:
        h = []
        while not h or h[-1] != "end_header": h.append(f.readline().decode("latin1").strip())
        off = f.tell()
    n = int([x for x in h if x.startswith("element vertex")][0].split()[2])
    props = [(x.split()[2], x.split()[1]) for x in h if x.startswith("property") and "list" not in x]
    if "format ascii" in h[1]:
        a = np.loadtxt(p, skiprows=len(h), max_rows=n, ndmin=2)
        return {k: a[:, i] for i, (k, _) in enumerate(props)}, h
    V = np.memmap(p, dtype=np.dtype([(k, TY[t]) for k, t in props]), mode="r", offset=off, shape=(n,))
    return {k: np.asarray(V[k]) for k, _ in props}, h

def objects(P, link=0.3):
    par = np.arange(len(P))
    def f(i):
        while par[i] != i: par[i] = par[par[i]]; i = par[i]
        return i
    for a, b in cKDTree(P).query_pairs(link): par[f(a)] = f(b)
    return np.array([f(i) for i in range(len(P))])

ap = argparse.ArgumentParser(); ap.add_argument("files", nargs="+"); ap.add_argument("--label"); ap.add_argument("--sign", type=int)
ap.add_argument("--ref", type=int, nargs="*", default=[]); ap.add_argument("--intensity", default="intensity"); a = ap.parse_args()
for p in a.files:
    D, h = read(p); n = len(next(iter(D.values()))); print("=====", p, "| points:", n); print("comments:", [x for x in h if x.startswith(("comment", "obj_info"))][:6])
    sub = np.random.default_rng(0).choice(n, min(n, 2_000_000), replace=False)
    for k, v in D.items(): print(f"{k:22s} {v.dtype}  min {v.min():.3g}  p1/50/99/99.9 {np.percentile(v[sub], [1, 50, 99, 99.9]).round(2).tolist()}  max {v.max():.3g}")
    if not a.label: continue
    L = D[a.label].astype(np.int64); u, c = np.unique(L, return_counts=True); print("label counts:", dict(zip(u.tolist(), c.tolist())))
    I = D[a.intensity]
    for k in a.ref + ([a.sign] if a.sign is not None else []):
        v = I[L == k]
        if len(v): print(f"class {k}: n={len(v)} median={np.median(v):.1f} p90={np.percentile(v, 90):.1f} at_max_intensity={(v == I.max()).mean() * 100:.1f}%")
    if a.sign is not None and (L == a.sign).any():
        m = L == a.sign; r = objects(np.c_[D["x"][m], D["y"][m], D["z"][m]]); ids, cnt = np.unique(r, return_counts=True)
        print("sign objects (0.3 m linking):", len(ids), "| points/object 10/50/90 pct:", np.percentile(cnt, [10, 50, 90]).round(0).tolist())

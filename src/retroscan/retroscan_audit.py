"""RetroScan audit, step 1. Reads Lille1/Lille2/Paris PLY files, changes no method.

Colab: run as a subprocess so an out-of-memory kill cannot take down the notebook:
    !python retroscan_audit.py --ply-dir <dir with Lille1.ply...> --work-dir <Drive dir>
Re-run after any disconnect: finished steps load from <work-dir>/cache and are skipped.
"""
import argparse, os, shutil, sys
import numpy as np, pandas as pd

NB = 25                      # 1 m range bins, last bin catches everything beyond
SENSOR_H = 2.71              # m above ground, from the dataset paper
# Counts from the Paris-Lille-3D paper, Table 3: name -> {dataset: (objects, points)}.
# Used only to find class ids by matching counts, so no id is guessed.
EXPECT = {
    "traffic sign": {"Lille1": (82, 113.6e3), "Lille2": (39, 69.89e3), "Paris": (17, 30.75e3)},
    "signboard":    {"Lille1": (20, 68.34e3), "Lille2": (12, 43.14e3), "Paris": (3, 13.41e3)},
}
ROAD = {"Lille1": 34.80e6, "Lille2": 11.82e6, "Paris": 19.68e6}      # road points, Table 3
NP = {"float": "f4", "float32": "f4", "double": "f8", "float64": "f8", "uchar": "u1", "uint8": "u1",
      "char": "i1", "int8": "i1", "ushort": "u2", "uint16": "u2", "short": "i2", "int16": "i2",
      "uint": "u4", "uint32": "u4", "int": "i4", "int32": "i4"}
NEED = ["x", "y", "z", "x_origin", "y_origin", "z_origin", "reflectance", "label", "class"]


def open_ply(path):
    """Memory-map a binary little-endian PLY, so RAM use stays small whatever the file size."""
    with open(path, "rb") as f:
        hdr = []
        while True:
            line = f.readline().decode("ascii", "ignore").strip()
            hdr.append(line)
            if line == "end_header" or not line and len(hdr) > 200:
                break
        off = f.tell()
    if "binary_little_endian" not in " ".join(hdr):
        sys.exit(f"{path}: not binary little endian, header was {hdr[:3]}")
    props, n, in_vertex = [], 0, False
    for l in hdr:
        t = l.split()
        if l.startswith("element"):
            in_vertex = t[1] == "vertex"
            n = int(t[2]) if in_vertex else n
        elif l.startswith("property") and in_vertex:
            if t[1] == "list":
                sys.exit("list property in vertex element, not supported")
            props.append((t[2], "<" + NP[t[1]]))
    miss = [k for k in NEED if k not in dict(props)]
    if miss:
        sys.exit(f"{path}: missing fields {miss}; file has {[p[0] for p in props]}")
    return np.memmap(path, np.dtype(props), "r", off, (n,))


def pass_a(v, chunk):
    """Class and object table plus z range. Reads every row once, a few MB of RAM per chunk."""
    obj, zmin, zmax = {}, 1e9, -1e9
    for i in range(0, len(v), chunk):
        print(f"  pass A {i // chunk + 1}/{-(-len(v) // chunk)}", flush=True)
        s = v[i:i + chunk]
        k, c = np.unique((s["class"].astype("u8") << 32) | s["label"].astype("u8"), return_counts=True)
        for a, b in zip(k.tolist(), c.tolist()):
            obj[a] = obj.get(a, 0) + b
        zmin, zmax = min(zmin, float(s["z"].min())), max(zmax, float(s["z"].max()))
    k = np.array(list(obj), "u8")
    d = pd.DataFrame({"class": (k >> np.uint64(32)).astype("i8"), "label": (k & np.uint64(0xFFFFFFFF)).astype("i8"),
                      "n": list(obj.values())})
    t = d.groupby("class").agg(n_points=("n", "sum"), n_objects=("label", "nunique")).reset_index()
    return t, zmin, zmax


def find_ids(t, name, ids):
    """Class ids for signs and road: explicit ids win, else match Table 3 counts, else stop."""
    if ids:
        return ids[:-1], ids[-1]
    sign = []
    for k, e in EXPECT.items():
        m = t[(t.n_objects == e[name][0]) & ((t.n_points / e[name][1] - 1).abs() < 0.02)]
        if len(m) != 1:
            sys.exit(f"{name}: could not match '{k}' by counts, candidates {m['class'].tolist()}. "
                     f"Pass --ids <sign ids...> <road id> after checking work/cache/{name}_*_classes.csv")
        sign.append(int(m["class"].iloc[0]))
    m = t[(t.n_points / ROAD[name] - 1).abs() < 0.02]
    if len(m) != 1:
        sys.exit(f"{name}: could not match road by counts, candidates {m['class'].tolist()}")
    return sign, int(m["class"].iloc[0])


def pass_b(v, sign, road, zmin, zmax, chunk):
    """Range x reflectance histogram per class, z histogram, all sign points, road z sample."""
    ze = np.arange(np.floor(zmin), np.ceil(zmax) + 0.05, 0.05)
    zh, H, S, R = np.zeros(len(ze) - 1, np.int64), {}, [], []
    for i in range(0, len(v), chunk):
        print(f"  pass B {i // chunk + 1}/{-(-len(v) // chunk)}", flush=True)
        s = v[i:i + chunk]
        c = s["class"].astype("i8")
        r = np.sqrt(sum((s[a].astype("f4") - s[a + "_origin"]) ** 2 for a in "xyz"))
        flat_base = np.minimum(r.astype("i4"), NB - 1) * 256 + s["reflectance"].astype("i4")
        uc, inv = np.unique(c, return_inverse=True)
        cnt = np.bincount(inv.ravel() * (NB * 256) + flat_base, minlength=len(uc) * NB * 256)
        for k, cid in enumerate(uc.tolist()):
            H[cid] = H.get(cid, 0) + cnt[k * NB * 256:(k + 1) * NB * 256].reshape(NB, 256)
        zh += np.histogram(s["z"], ze)[0]
        m = np.isin(c, sign)
        if m.any():
            S.append(np.array(s[m]))
        j = np.flatnonzero(c == road)[::50]    # ponytail: every 50th road point, enough for a 50 m cell mean
        R.append(np.c_[s["x_origin"][j], s["y_origin"][j], s["z"][j], s["z_origin"][j]])
    return dict(ze=ze, zh=zh, cls=np.array(list(H)), H=np.array(list(H.values())),
                signs=np.concatenate(S), road=np.concatenate(R))


def med_by_bin(h):
    """Median reflectance per range bin from a (NB,256) histogram. NaN where empty."""
    cs = np.cumsum(h, 1)
    n = cs[:, -1]
    return np.where(n > 0, (cs >= n[:, None] / 2).argmax(1), np.nan), n


def report(name, t, ids, B, gpct):
    sign_ids, road_id = ids
    out = [f"\n===== {name} =====", f"matched sign ids {sign_ids}, road id {road_id}"]
    out.append(t.sort_values("n_points", ascending=False).head(6).to_string(index=False))
    H = dict(zip(B["cls"].tolist(), B["H"]))
    tot = sum(h.sum() for h in H.values())
    out.append(f"points with range >= 20 m: {sum(h[20:].sum() for h in H.values()) / tot:.4%}")
    ze, zc = B["ze"], np.cumsum(B["zh"])
    zg = float(ze[np.searchsorted(zc, zc[-1] * gpct / 100)])
    rd = B["road"]
    cell = pd.DataFrame({"a": rd[:, 0] // 50, "b": rd[:, 1] // 50, "z": rd[:, 2]}).groupby(["a", "b"]).z.mean()
    out.append(f"global ground z at p{gpct}: {zg:.2f} m. Road z relief across 50 m cells: "
               f"{cell.max() - cell.min():.2f} m (std {cell.std():.2f}). "
               f"Median sensor height over road: {np.median(rd[:, 3] - rd[:, 2]):.2f} m (paper says {SENSOR_H})")
    S = B["signs"]
    hg, hs = S["z"] - zg, S["z"] - (S["z_origin"] - SENSOR_H)
    f = lambda m: f"{m.mean():.1%}"
    for cid in sign_ids:
        q = S["class"] == cid
        a, rf = S[q], S["reflectance"][q]
        bg, bs = (hg[q] >= 0.4) & (hg[q] <= 6), (hs[q] >= 0.4) & (hs[q] <= 6)
        out.append(f"class {cid}: {len(a)} pts. refl median {np.median(rf):.0f}, p90 {np.percentile(rf, 90):.0f}, "
                   f">=101 {f(rf >= 101)}, ==255 {f(rf == 255)}, >60 {f(rf > 60)}")
        out.append(f"   pass height (global ground) {f(bg)}, +refl>60 {f(bg & (rf > 60))} | "
                   f"pass height (sensor-based) {f(bs)}, +refl>60 {f(bs & (rf > 60))}")
    return "\n".join(out)


def main(a):
    os.makedirs(a.work + "/cache", exist_ok=True)
    names = sorted(a.names, key=lambda n: os.path.getsize(f"{a.ply}/{n}.ply"))   # small files first
    rep, curves = [], {}
    for n in names:
        src = f"{a.ply}/{n}.ply"
        sz = os.path.getsize(src)
        cache = f"{a.work}/cache/{n}_{sz}"      # size in the name, so a different file can never reuse this cache
        if not os.path.exists(cache + "_b.npz"):
            local = src
            if src.startswith("/content/drive"):    # Drive is slow for memmap, so copy once to local disk
                local = f"/content/ply_local/{n}_{sz}.ply"
                if not os.path.exists(local):
                    os.makedirs("/content/ply_local", exist_ok=True)
                    if shutil.disk_usage("/content").free < sz * 1.2:
                        sys.exit("not enough local disk to copy " + src)
                    shutil.copy(src, local + ".part")
                    os.replace(local + ".part", local)   # a crash mid-copy leaves only .part
            v = open_ply(local)
            print(n, len(v), "points", flush=True)
            if not os.path.exists(cache + "_classes.csv"):
                t, zmin, zmax = pass_a(v, a.chunk)
                t.to_csv(cache + "_classes.csv", index=False)
                pd.Series({"zmin": zmin, "zmax": zmax}).to_csv(cache + "_z.csv")
            t = pd.read_csv(cache + "_classes.csv")
            z = pd.read_csv(cache + "_z.csv", index_col=0).iloc[:, 0]
            ids = find_ids(t, n, a.ids)
            B = pass_b(v, ids[0], ids[1], z.zmin, z.zmax, a.chunk)
            np.savez(cache + "_b.tmp.npz", ids=np.array(ids[0] + [ids[1]]), **B)   # atomic: tmp then rename
            os.replace(cache + "_b.tmp.npz", cache + "_b.npz")
            del v
        t = pd.read_csv(cache + "_classes.csv")
        with np.load(cache + "_b.npz") as zf:
            B = {k: zf[k] for k in zf.files}
        ids = [int(i) for i in B.pop("ids")]
        rep.append(report(n, t, (ids[:-1], ids[-1]), B, a.gpct))
        H = dict(zip(B["cls"].tolist(), B["H"]))
        for lab, cid in [("road", ids[-1])] + [(f"sign {c}", c) for c in ids[:-1]]:
            curves[f"{n} {lab}"] = med_by_bin(H[cid])[0]
    pd.DataFrame(curves).to_csv(a.work + "/median_reflectance_by_range.csv", index_label="range_bin_m")
    txt = "\n".join(rep)
    with open(a.work + "/audit_report.txt", "w", encoding="utf-8") as fo:
        fo.write(txt)
    print(txt)


def selftest():
    """The one check: tiny fake PLYs through the whole script, then assert known answers."""
    import tempfile, types
    d, rng = tempfile.mkdtemp(), np.random.default_rng(0)
    cols = [("x", "float"), ("y", "float"), ("z", "float"), ("x_origin", "float"), ("y_origin", "float"),
            ("z_origin", "float"), ("GPS_time", "double"), ("reflectance", "uchar"), ("label", "uint"), ("class", "uint")]
    dt = np.dtype([(n, "<" + NP[t]) for n, t in cols])
    for n in EXPECT["signboard"]:
        m, a = 60000, None
        a = np.zeros(m, dt)
        a["x_origin"] = np.sort(rng.uniform(0, 500, m)); a["z_origin"] = 2.71
        a["x"] = a["x_origin"] + rng.uniform(2, 19, m); a["y"] = rng.uniform(-5, 5, m)
        a["class"], a["label"], a["reflectance"] = 100, 1, 60
        a["z"] = 0
        s_ = np.arange(m) % 100 == 0          # 1% sign points: class 7 bright, class 8 dim
        a["class"][s_] = 7 + (np.arange(m)[s_] // 100) % 2
        a["label"][s_] = 10 + (np.arange(m)[s_] // 100) % 4
        a["z"][s_] = 2.0
        a["reflectance"][s_] = np.where(a["class"][s_] == 7, 200, 30)
        h = "ply\nformat binary_little_endian 1.0\nelement vertex %d\n" % m + "".join(
            f"property {t} {c}\n" for c, t in cols) + "end_header\n"
        with open(f"{d}/{n}.ply", "wb") as fo:
            fo.write(h.encode() + a.tobytes())
    main(types.SimpleNamespace(ply=d, work=d + "/w", names=list(EXPECT["signboard"]), chunk=20000, gpct=2.0, ids=[7, 8, 100]))
    with np.load(__import__("glob").glob(d + "/w/cache/Paris_*_b.npz")[0]) as B:
        sg = B["signs"]
    assert set(np.unique(sg["class"])) == {7, 8}
    assert np.median(sg["reflectance"][sg["class"] == 7]) == 200 and np.median(sg["reflectance"][sg["class"] == 8]) == 30
    t = pd.DataFrame({"class": [1, 2, 3], "n_points": [34.8e6, 113.6e3, 68.34e3], "n_objects": [1, 82, 20]})
    assert find_ids(t, "Lille1", None) == ([2, 3], 1)
    print("SELFTEST OK")


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        sys.exit(selftest())
    p = argparse.ArgumentParser()
    p.add_argument("--ply-dir", dest="ply", required=True)
    p.add_argument("--work-dir", dest="work", required=True)
    p.add_argument("--names", nargs="+", default=["Lille1", "Lille2", "Paris"])
    p.add_argument("--chunk", type=int, default=3_000_000)
    p.add_argument("--gpct", type=float, default=2.0, help="percentile used as global ground; match your notebook")
    p.add_argument("--ids", type=int, nargs="+", help="override: sign ids then road id")
    main(p.parse_args())

"""YEG3D helpers shared by the stage scripts (facts, convert, calibrate). Read only on the dataset.
Also holds fake_root(): a tiny fake YEG3D folder used by the self-tests."""
import json, re, struct
from pathlib import Path
import numpy as np, pandas as pd


def jload(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def jdump(obj, p, **kw):
    with open(p, "w", encoding="utf-8") as f:
        json.dump(obj, f, **kw)


def find_root(root):
    """The folder that directly holds 'Zone 1' ... 'Zone 7'. Accepts the folder itself or an outer folder (a zip often extracts as YEG3D\\YEG3D)."""
    r = Path(root)
    if not r.is_dir():
        raise SystemExit(f"Folder not found: {r}")
    for c in [r] + sorted(p for p in r.iterdir() if p.is_dir()):
        if any(p.is_dir() for p in c.glob("Zone *")):
            return c
    raise SystemExit(f"No 'Zone N' folders in {r} or directly inside it. Folders found: {[p.name for p in r.iterdir()][:12]}")


def zone_dir(root, z):
    return Path(root) / f"Zone {z}"


def seg_files(root, z):
    d = zone_dir(root, z) / "Annotated Files" / "ply_per_segment" / "Annotations"
    return sorted(d.glob("*.ply"), key=lambda p: [int(t) for t in re.findall(r"\d+", p.stem)])


def sign_ply(root, z, seg):
    return zone_dir(root, z) / "Annotated Files" / "ply_per_class" / "Annotations" / seg / "Sign.ply"


def traj_path(root, z):
    return zone_dir(root, z) / "Sensors' Raw Data" / "LiDAR_trajectory.las"


def ply_header(p):
    """(property names, vertex count, number of header lines). Reads only the header."""
    props, n, k, ascii_ = [], 0, 0, False
    with open(p, "rb") as f:
        for line in f:
            k += 1
            t = line.split()
            if t[:1] == [b"format"]:
                ascii_ = t[1] == b"ascii"
            elif t[:2] == [b"element", b"vertex"]:
                n = int(t[2])
            elif t[:1] == [b"property"]:
                props.append(t[-1].decode())
            elif t[:1] == [b"end_header"]:
                break
            if k > 100:
                raise ValueError(f"{p}: no end_header in 100 lines")
    if not ascii_:
        raise ValueError(f"{p}: not an ASCII PLY")
    return props, n, k


def read_ply(p):
    """ASCII PLY -> DataFrame of float64 (coordinates must stay 64-bit: UTM northings do not fit float32)."""
    props, n, k = ply_header(p)
    if n == 0:
        return pd.DataFrame({c: np.zeros(0) for c in props})
    df = pd.read_csv(p, skiprows=k, sep=r"\s+", header=None, names=props, dtype="float64")
    if len(df) != n:
        raise ValueError(f"{p}: header says {n} points, read {len(df)}")
    return df


def read_traj(p):
    """LAS 1.2 to 1.4 trajectory (point formats 0 to 10) -> (N,3) float64 x y z. Only X Y Z are used."""
    b = Path(p).read_bytes()
    if b[:4] != b"LASF":
        raise ValueError(f"{p}: not a LAS file")
    ver = (b[24], b[25])
    off, = struct.unpack_from("<I", b, 96)
    rl, = struct.unpack_from("<H", b, 105)
    n = struct.unpack_from("<Q", b, 247)[0] if ver >= (1, 4) else struct.unpack_from("<I", b, 107)[0]
    sc, of = struct.unpack_from("<3d", b, 131), struct.unpack_from("<3d", b, 155)
    if off + n * rl > len(b):
        raise ValueError(f"{p}: header says {n} points of {rl} B but file is too short")
    a = np.frombuffer(b, np.dtype([("xyz", "<i4", 3), ("rest", f"V{rl - 12}")]), n, off)["xyz"]
    return a.astype("f8") * sc + of


def _write_las(p, xyz):
    """Minimal LAS 1.4 format 6 writer (self-test only)."""
    sc, of = (0.01,) * 3, (float(np.floor(xyz[:, 0].min())), float(np.floor(xyz[:, 1].min())), 0.0)
    h = bytearray(375)
    h[:4] = b"LASF"; h[24], h[25] = 1, 4
    struct.pack_into("<H", h, 94, 375); struct.pack_into("<I", h, 96, 375); h[104] = 6; struct.pack_into("<H", h, 105, 30)
    struct.pack_into("<3d", h, 131, *sc); struct.pack_into("<3d", h, 155, *of); struct.pack_into("<Q", h, 247, len(xyz))
    rec = np.zeros(len(xyz), np.dtype([("xyz", "<i4", 3), ("rest", "V18")]))
    rec["xyz"] = np.rint((xyz - of) / sc).astype("<i4")
    Path(p).write_bytes(bytes(h) + rec.tobytes())


def fake_root(d, seed=1):
    """Two fake zones. Trajectory 100 m long at z 671 (sensor 2.5 m above a flat road at 668.5), UTM-like coordinates.
    Zone 1 has two 50 m segments that overlap by 4 m (exact duplicate points), signs: one in range, one split across the
    segment border, one 30 m away (beyond range), one 20-point fragment. Zone 2 is 1 km north and has one sign."""
    rng = np.random.default_rng(seed)
    root = Path(d) / "YEG3D"

    def put(path, arr, cols):
        path.parent.mkdir(parents=True, exist_ok=True)
        hdr = "ply\nformat ascii 1.0\nelement vertex %d\n" % len(arr) + "".join(f"property {t} {c}\n" for t, c in cols) + "end_header\n"
        with open(path, "w", newline="\n") as f:
            f.write(hdr)
            if len(arr):
                np.savetxt(f, arr, fmt="%.6f " * (len(cols) - 1) + "%d" if cols[-1][0] == "int" else "%.6f")

    def plate(cx, cy, z0, I):
        xs, zs = np.meshgrid(np.arange(cx - .4, cx + .4, .04), np.arange(z0, z0 + .8, .04))
        return np.c_[xs.ravel(), np.full(xs.size, cy) + rng.normal(0, .005, xs.size), zs.ravel(), np.clip(I + rng.normal(0, 5, xs.size), 0, 255).round(), np.full(xs.size, 14)]

    def road(x0, x1, y0):
        xs, ys = np.meshgrid(np.arange(x0, x1, .25), np.arange(y0 - 15, y0 + 15, .25))
        return np.c_[xs.ravel(), ys.ravel(), np.full(xs.size, 668.5), np.full(xs.size, 10.0), np.full(xs.size, 11)]

    cols = [("float", "x"), ("float", "y"), ("float", "z"), ("float", "intensity"), ("int", "label")]
    for z, y0 in ((1, 5933400.0), (2, 5934400.0)):
        x0 = 332000.0
        traj_path(root, z).parent.mkdir(parents=True, exist_ok=True)
        _write_las(traj_path(root, z), np.c_[x0 + np.arange(101.0), np.full(101, y0), np.full(101, 671.0)])
        pole = np.c_[x0 + 10 + rng.normal(0, .03, 200), np.full(200, y0 + 6) + rng.normal(0, .03, 200), rng.uniform(668.5, 672, 200), np.full(200, 20.0), np.full(200, 10)]
        s1 = [road(x0, x0 + 54, y0), pole, plate(x0 + 25, y0 + 8, 670.0, 200)]
        s2 = [road(x0 + 50, x0 + 100, y0), plate(x0 + 75, y0 + 8, 670.0, 180)]
        if z == 1:
            border = plate(x0 + 50, y0 + 8, 670.0, 190)               # split across the border
            s1.append(border[border[:, 0] < x0 + 50.2]); s2.append(border[border[:, 0] >= x0 + 49.8])
            s1.append(plate(x0 + 40, y0 + 30, 670.0, 220))             # 30 m from the path: beyond range
            s2.append(plate(x0 + 90, y0 - 8, 670.0, 150)[:20])         # 20 point fragment
        A1, A2 = np.concatenate(s1), np.concatenate(s2)
        A1 = A1[A1[:, 0] < x0 + 54]; A2 = A2[A2[:, 0] >= x0 + 50]
        A1 = np.unique(A1, axis=0); A2 = np.unique(A2, axis=0)       # both hold the exact points of the 4 m overlap
        for name, A in ((f"Zone{z}-1-1", A1), (f"Zone{z}-1-2", A2)):
            A = A[rng.permutation(len(A))]
            put(zone_dir(root, z) / "Annotated Files" / "ply_per_segment" / "Annotations" / f"{name}.ply", A, cols)
            S = A[A[:, 4] == 14][:, :4]
            put(sign_ply(root, z, name), S, cols[:4])
    return root

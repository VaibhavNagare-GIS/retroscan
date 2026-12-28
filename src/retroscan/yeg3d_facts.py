"""YEG3D stage 1: facts from headers and trajectories only (reads a few KB per file, writes one text file).
  python yeg3d_facts.py --root D:\\retroscan\\YEG3D --out D:\\retroscan\\yeg3d_work\\facts.txt
  python yeg3d_facts.py --selftest"""
import argparse, sys, tempfile
from pathlib import Path
import numpy as np
from scipy.spatial import cKDTree
import yeg3d_io as IO

EXPECT_SIGN_SEGS = {1: 16, 2: 31, 3: 9, 4: 65, 5: 39, 6: 63, 7: 26}     # from the user's YEG3D_Signs_Summary.txt
SCENE_COLS, SIGN_COLS = ["x", "y", "z", "intensity", "label"], ["x", "y", "z", "intensity"]


def pair_lines(a, b, Ta, Tb):
    d = cKDTree(Ta).query(Tb)[0].min()
    out = [f"   zone {a} to zone {b}: {d:,.0f} m" + ("   <-- FLAG" if d < 50 else "")]
    if d < 50:                                              # how much of each path lies within 40 m (two 20 m cuts) of the other
        na, nb = int((cKDTree(Tb).query(Ta)[0] < 40).sum()), int((cKDTree(Ta).query(Tb)[0] < 40).sum())
        out.append(f"      zone {a}: {na} of {len(Ta)} trajectory samples ({na / len(Ta):.0%}) within 40 m of zone {b}; zone {b}: {nb} of {len(Tb)} ({nb / len(Tb):.0%}) within 40 m of zone {a}")
    return out


def facts(root, zones, expect):
    L, T, tot, tot_sign = [], {}, 0, 0
    for z in zones:
        files = IO.seg_files(root, z)
        n_pts, n_sign, seg_sign, bad = 0, 0, 0, []
        for p in files:
            props, n, _ = IO.ply_header(p)
            n_pts += n
            if props != SCENE_COLS:
                bad.append((p.name, props))
            sp = IO.sign_ply(root, z, p.stem)
            if sp.exists():
                sprops, sn, _ = IO.ply_header(sp)
                if sprops != SIGN_COLS:
                    bad.append((str(sp.name), sprops))
                n_sign += sn
                seg_sign += sn > 0
        tr = IO.read_traj(IO.traj_path(root, z))
        T[z] = tr
        path = float(np.linalg.norm(np.diff(tr, axis=0), axis=1).sum())
        ex = expect.get(z) if expect else None
        L.append(f"Zone {z}: {len(files)} segments, {n_pts:,} points (headers), segments with Sign points {seg_sign}"
                 + (f" (expected {ex}: {'OK' if ex == seg_sign else 'MISMATCH'})" if ex is not None else "") + f", Sign points {n_sign:,}")
        L.append(f"   trajectory {len(tr)} samples, x {tr[:, 0].min():.1f} to {tr[:, 0].max():.1f}, y {tr[:, 1].min():.1f} to {tr[:, 1].max():.1f}, "
                 f"z {tr[:, 2].min():.1f} to {tr[:, 2].max():.1f}, length if samples are in drive order {path:.0f} m"
                 + (f"; UNEXPECTED FIELDS {bad[:3]}" if bad else "; fields as expected"))
        tot += n_pts
        tot_sign += n_sign
    L.append(f"TOTAL points {tot:,} (paper says about 682 million), Sign points {tot_sign:,} (my estimate from file sizes was about 2.2 million)")
    L.append("Closest approach between zone trajectories (m). Under 50 m means the 20 m cuts of two zones could overlap (leakage risk):")
    for i, a in enumerate(zones):
        for b in zones[i + 1:]:
            L += pair_lines(a, b, T[a], T[b])
    return "\n".join(L)


def selftest():
    root = IO.fake_root(tempfile.mkdtemp())
    t = facts(root, [1, 2], {1: 2, 2: 2})                    # each fake zone has 2 segments with Sign points, zones are 1000 m apart
    print(t)
    assert "MISMATCH" not in t and "FLAG" not in t and "zone 1 to zone 2: 1,000 m" in t
    assert facts(root, [1], {1: 3}).count("MISMATCH") == 1   # a wrong expectation must be caught
    t = np.c_[np.arange(100.0), np.zeros(100), np.zeros(100)]
    pl = pair_lines(1, 2, t, t + [0, 10, 0])                 # two paths 10 m apart: flagged, every sample within 40 m
    assert "FLAG" in pl[0] and "100 of 100" in pl[1] and "FLAG" not in pair_lines(1, 2, t, t + [0, 500, 0])[0], pl
    outer = root.parent                                       # user case: outer YEG3D folder that contains the real YEG3D folder
    assert IO.find_root(root) == root and IO.find_root(outer) == root
    print("FACTS SELFTEST OK")


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        sys.exit(selftest())
    p = argparse.ArgumentParser()
    p.add_argument("--root", required=True); p.add_argument("--out", required=True); p.add_argument("--zones", type=int, nargs="+", default=list(range(1, 8)))
    a = p.parse_args()
    a.root = str(IO.find_root(a.root))
    print(f'dataset folder: {a.root}')
    txt = facts(a.root, a.zones, EXPECT_SIGN_SEGS if a.zones == list(range(1, 8)) else None)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(txt)
    print(txt)

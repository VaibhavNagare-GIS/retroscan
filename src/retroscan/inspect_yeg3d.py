"""Read-only structure check of the extracted YEG3D folder. Writes nothing, reads only headers and first lines.
Windows:  python inspect_yeg3d.py D:\\retroscan\\YEG3D > D:\\retroscan\\yeg3d_structure.txt     then upload yeg3d_structure.txt"""
import os, struct, sys, collections

root = sys.argv[1]
zones = sorted(d for d in os.listdir(root) if d.lower().startswith("zone"))
print("ZONES:", zones)

def ply_header(p):
    with open(p, "rb") as f:
        h = []
        while len(h) < 60:
            l = f.readline().decode("latin1").strip(); h.append(l)
            if l == "end_header": break
    return h

def las_header(p):
    with open(p, "rb") as f:
        b = f.read(375)
    if b[:4] != b"LASF": return "not a LAS file"
    ver, hs, off, fmt, rl, n32 = (b[24], b[25]), *struct.unpack_from("<H", b, 94), *struct.unpack_from("<I", b, 96), b[104], *struct.unpack_from("<H", b, 105), *struct.unpack_from("<I", b, 107)
    sc, of, bb = struct.unpack_from("<3d", b, 131), struct.unpack_from("<3d", b, 155), struct.unpack_from("<6d", b, 179)
    n = struct.unpack_from("<Q", b, 247)[0] if ver >= (1, 4) and len(b) >= 255 else n32
    return f"LAS {ver[0]}.{ver[1]} point format {fmt}, record {rl} B, points {n}, scale {sc}, offset {of}, max/min x,y,z {bb}"

for z in zones:
    zp = os.path.join(root, z); cnt = collections.defaultdict(lambda: [0, 0.0]); ex = collections.defaultdict(list); dirs = set()
    for dp, dn, fn in os.walk(zp):
        rel = os.path.relpath(dp, zp)
        if rel.count(os.sep) <= 2: dirs.add(rel)
        for f in fn:
            e = os.path.splitext(f)[1].lower(); s = os.path.getsize(os.path.join(dp, f)) / 1e6
            cnt[e][0] += 1; cnt[e][1] += s
            if len(ex[e]) < 3: ex[e].append(os.path.relpath(os.path.join(dp, f), root) + f" ({s:.1f} MB)")
    print(f"\n===== {z}"); print("  extensions (count, MB):", {k: (v[0], round(v[1])) for k, v in cnt.items()})
    print("  folders (depth <= 3):", sorted(dirs)[:40])
    for e, l in ex.items(): print(f"  example {e}:", *l, sep="\n      ")
    if z == zones[0]:
        for dp, dn, fn in os.walk(zp):
            for f in sorted(fn):
                p = os.path.join(dp, f); e = f.lower()
                if e.endswith(".las"): print("  LAS", f, "->", las_header(p))
        scene = [os.path.join(dp, f) for dp, dn, fn in os.walk(zp) for f in fn if f.lower().endswith(".ply") and "per_class" not in dp and "Sign" not in f]
        sign = [os.path.join(dp, f) for dp, dn, fn in os.walk(zp) for f in fn if f == "Sign.ply"]
        for tag, lst in (("SCENE-WISE PLY", scene[:1]), ("SIGN PLY", sign[:1])):
            for p in lst: print(f"  {tag} {os.path.relpath(p, root)}\n    header:", *ply_header(p), sep="\n      ")
        for dp, dn, fn in os.walk(zp):
            for f in fn:
                if f.lower().endswith(".txt") and ("Sign" in f or "per_class" not in dp):
                    p = os.path.join(dp, f)
                    print("  TXT", os.path.relpath(p, root), "first lines:", open(p, errors="replace").read(300).splitlines()[:3]); break
            else: continue
            break
        for dp, dn, fn in os.walk(zp):
            for f in fn:
                if f.lower().endswith(".csv"):
                    print("  CSV", f, "first lines:", open(os.path.join(dp, f), errors="replace").read(400).splitlines()[:3])

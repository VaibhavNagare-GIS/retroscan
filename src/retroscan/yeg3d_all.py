"""One command for the unattended run: featurize every zone (small to large, one separate process per zone so memory is released), then E1/E3 model.
Safe to stop and start again: finished zones and finished blocks are skipped, a failed zone is retried once, then the run goes on with the others.
Keeps Windows awake while it runs. Open <work>\\STATUS.txt in the morning.
  python yeg3d_all.py --root D:\\retroscan\\YEG3D --work D:\\retroscan\\yeg3d_work
  python yeg3d_all.py --selftest"""
import argparse, subprocess, sys, tempfile, time
from pathlib import Path
import yeg3d_io as IO

HERE = Path(__file__).resolve().parent


def awake(on):
    try:
        import ctypes
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000001 if on else 0x80000000)    # ES_CONTINUOUS | ES_SYSTEM_REQUIRED, no admin needed
    except Exception:
        pass


def sh(args, log):
    with open(log, "a", encoding="utf-8") as f:
        f.write(f"\n===== {time.strftime('%Y-%m-%d %H:%M:%S')} {' '.join(map(str, args))}\n")
        f.flush()
        return subprocess.run([sys.executable, *map(str, args)], cwd=HERE, stdout=f, stderr=subprocess.STDOUT).returncode


def main(a):
    w = Path(a.work)
    (w / "logs").mkdir(exist_ok=True)
    miss = [f"zone {z}: {n}" for z in a.zones for n, p in (("meta.json (run yeg3d_convert.py)", w / f"zone{z}" / "meta.json"), ("calib\\ground_zone%d.npz (run yeg3d_ground.py)" % z, w / "calib" / f"ground_zone{z}.npz")) if not p.exists()]
    if not (w / "calib" / "lut.json").exists():
        miss.append("calib\\lut.json (run yeg3d_calibrate.py)")
    if miss:
        sys.exit("missing inputs:\n  " + "\n  ".join(miss))
    awake(True)
    t0, st = time.time(), {}
    for z in a.zones:
        zd = w / f"zone{z}"
        if (zd / "features.csv").exists() and not a.force:
            st[z] = "done earlier"
            continue
        for attempt in (1, 2):
            t1 = time.time()
            rc = sh(["yeg3d_featurize.py", "--root", a.root, "--work", a.work, "--zone", z, *(["--force"] if a.force else [])], w / "logs" / f"feat_zone{z}.txt")
            st[z] = f"done in {time.time() - t1:.0f} s" if rc == 0 and (zd / "features.csv").exists() else f"FAILED (exit {rc}), see logs\\feat_zone{z}.txt"
            print(f"zone {z}: {st[z]}", flush=True)
            if rc == 0:
                break
    ok = [z for z in a.zones if (w / f"zone{z}" / "features.csv").exists()]
    rc = sh(["yeg3d_model.py", "--root", a.root, "--work", a.work, "--zones", *ok], w / "logs" / "model.txt") if len(ok) >= 3 else -1
    awake(False)
    lines = [f"finished {time.strftime('%Y-%m-%d %H:%M:%S')}, {time.time() - t0:.0f} s", *(f"zone {z}: {s}" for z, s in st.items()),
             f"model (E1/E3): {'done, see results\\E1_summary.txt' if rc == 0 else 'FAILED or not run (needs 3+ zones), see logs\\model.txt'}",
             "ALL OK" if rc == 0 and len(ok) == len(a.zones) else "NEEDS ATTENTION"]
    (w / "STATUS.txt").write_text("\n".join(lines))
    print("\n".join(lines))


def selftest():
    import yeg3d_convert as C, yeg3d_ground as G
    d = tempfile.mkdtemp()
    root, work = IO.fake_root(d), d + "/w"
    for z in (1, 2):
        C.main(argparse.Namespace(root=str(root), work=work, zone=z, force=False))
    G.run(root, work, [1, 2])
    IO.jdump(dict(mode="global", zones={"1": list(range(256)), "2": list(range(256))}), work + "/calib/lut.json")
    IO.jdump(dict(hc=2.5), work + "/calib/hc.json")
    a = argparse.Namespace(root=str(root), work=work, zones=[1, 2], force=False)
    main(a)
    s = Path(work, "STATUS.txt").read_text()
    assert "zone 1: done in" in s and "zone 2: done in" in s and "NEEDS ATTENTION" in s, s     # model needs 3+ zones, so this fake run must say so, not crash
    main(a)
    assert "done earlier" in Path(work, "STATUS.txt").read_text()
    try:
        main(argparse.Namespace(root=str(root), work=work, zones=[1, 9], force=False))
        raise AssertionError("missing zone not caught")
    except SystemExit as e:
        assert "zone 9" in str(e)
    print("ALL-RUNNER SELFTEST OK")


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        sys.exit(selftest())
    p = argparse.ArgumentParser()
    p.add_argument("--root", required=True); p.add_argument("--work", required=True); p.add_argument("--zones", type=int, nargs="+", default=[3, 1, 7, 2, 5, 6, 4]); p.add_argument("--force", action="store_true", help="redo zones that are already featurized")
    a = p.parse_args()
    a.root = str(IO.find_root(a.root))
    main(a)

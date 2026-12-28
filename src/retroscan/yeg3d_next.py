"""One command for the remaining side experiments and baselines: extras (_const, _lowT, and any missing earlier tag), rule baseline, origin check.
Safe to restart. Writes STATUS_next.txt in the work folder.
  python yeg3d_next.py --root D:\\retroscan\\YEG3D --work D:\\retroscan\\yeg3d_work
  python yeg3d_next.py --selftest"""
import argparse, sys, time
from pathlib import Path
from yeg3d_all import sh, awake


def run(steps, work):
    w = Path(work)
    (w / "logs").mkdir(exist_ok=True)
    awake(True)
    out, t0 = [], time.time()
    for name, args in steps:
        rc = sh(args, w / "logs" / f"next_{name}.txt")
        out.append(f"{name}: {'done' if rc == 0 else 'FAILED, see logs\\next_' + name + '.txt'} ({time.time() - t0:.0f} s)")
        print(out[-1], flush=True)
    awake(False)
    (w / "STATUS_next.txt").write_text("\n".join(out))
    return all(" done " in o or o.split(": ")[1].startswith("done") for o in out)


if __name__ == "__main__":
    import tempfile
    if sys.argv[1:] == ["--selftest"]:
        d = tempfile.mkdtemp()
        assert run([("origin_selftest", ["yeg3d_origin_check.py", "--selftest"])], d) and "done" in (Path(d) / "STATUS_next.txt").read_text()
        assert not run([("bad", ["yeg3d_origin_check.py", "--nonsense"])], d)
        print("NEXT SELFTEST OK")
        sys.exit()
    p = argparse.ArgumentParser()
    p.add_argument("--root", required=True); p.add_argument("--work", required=True)
    a = p.parse_args()
    run([("extras", ["yeg3d_extras.py", "--root", a.root, "--work", a.work]), ("rules", ["yeg3d_rules.py", "--root", a.root, "--work", a.work]),
         ("origin", ["yeg3d_origin_check.py", "--work", a.work])], a.work)

"""Side experiments, run after the main run, never replacing it. Each one featurizes all zones with a tag and runs the model (full feature set, seed 0).
  raw   : E4, no intensity match (raw sensor values on the same thresholds)      -> results_raw
  hc_lo / hc_hi : scanner height Hc minus / plus 0.4 m (sensitivity)             -> results_hc_lo, results_hc_hi
  const : no local ground correction, one height per zone                         -> results_const
  lowT  : extra lower brightness thresholds 40 and 50 (for dim signs)             -> results_lowT
  gate  : size gate relaxed from 3 m / 30000 points to 6 m / 100000 points       -> results_gate
Safe to restart. Opens STATUS_extras.txt at the end.
  python yeg3d_extras.py --root D:\\retroscan\\YEG3D --work D:\\retroscan\\yeg3d_work"""
import argparse, sys, time
from pathlib import Path
import yeg3d_io as IO
from yeg3d_all import sh, awake


def main(a):
    w = Path(a.work)
    hc = IO.jload(w / "calib" / "hc.json")["hc"]
    plan = {"_const": ["--ground", "constant"], "_lowT": ["--ts", "40", "50", "60", "80", "101"], "_gate": ["--gate-xy", "6", "--gate-z", "6", "--gate-n", "100000"], "_raw": ["--lut", "identity"], "_hc_lo": ["--hc", f"{hc - 0.4:.2f}"], "_hc_hi": ["--hc", f"{hc + 0.4:.2f}"]}
    awake(True)
    st, t0 = [], time.time()
    for tag, extra in plan.items():
        for z in a.zones:
            if not (w / f"zone{z}" / f"features{tag}.csv").exists():
                for _ in (1, 2):
                    if sh(["yeg3d_featurize.py", "--root", a.root, "--work", a.work, "--zone", z, "--tag", tag, *extra], w / "logs" / f"feat{tag}_zone{z}.txt") == 0:
                        break
        rc = sh(["yeg3d_model.py", "--root", a.root, "--work", a.work, "--tag", tag, "--quick"], w / "logs" / f"model{tag}.txt")
        st.append(f"{tag}: {'done, see results' + tag + chr(92) + 'E1_summary.txt' if rc == 0 else 'FAILED, see logs'} ({time.time() - t0:.0f} s)")
        print(st[-1], flush=True)
    awake(False)
    (w / "STATUS_extras.txt").write_text("\n".join(st))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--root", required=True); p.add_argument("--work", required=True); p.add_argument("--zones", type=int, nargs="+", default=[3, 1, 7, 2, 5, 6, 4])
    a = p.parse_args()
    a.root = str(IO.find_root(a.root))
    main(a)

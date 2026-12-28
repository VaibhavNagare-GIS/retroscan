"""RetroScan step 7: brightness of each detection versus incidence angle and range, computed from raw points.
Tests which correction (none, 1/cos, range squared) makes a sign's brightness repeatable, writes georeferenced detections.
Colab: !python retroscan_step7.py --ply-dir <ply dir> --work-dir <work dir> --accepted <work>/step6_accepted.csv
"""
import argparse, json, sys
import numpy as np, pandas as pd
from scipy.spatial import cKDTree
from scipy.stats import spearmanr
from retroscan_audit import open_ply
from retroscan_step2 import local

OFFSET = {"Lille1": (711164.0, 7064875.0), "Lille2": (711164.0, 7064875.0), "Paris": (650976.0, 6861466.0)}   # RGF93 / Lambert-93, dataset description
R = 1.3
ABINS, RBINS = [0, 15, 30, 45, 60, 75, 91], [0, 5, 8, 11, 14, 21]
VARS = ["raw", "ang", "d2", "both"]
KS = (0.0, 0.25, 0.5, 0.63, 0.75, 1.0)           # exponents k tried for the incidence correction: reflectance / cos(incidence)^k


def gather(a, df):
    """Raw points within R of every detection centre; one streaming pass per section."""
    out = {}
    for s, d in df.groupby("section"):
        v = open_ply(local(f"{a.ply}/{s}.ply", s)[0])
        ctr = d[["cx", "cy", "cz"]].to_numpy("f8")
        got = [[] for _ in ctr]
        for i in range(0, len(v), a.chunk):
            print(f"  {s} {i // a.chunk + 1}/{-(-len(v) // a.chunk)}", flush=True)
            ch = v[i:i + a.chunk]
            P = np.stack([ch["x"], ch["y"], ch["z"]], 1).astype("f8")
            for k, idx in enumerate(cKDTree(P).query_ball_point(ctr, R)):
                if idx:
                    got[k].append(ch[np.array(idx)])
        out.update({ix: (np.concatenate(g) if g else None) for ix, g in zip(d.index, got)})
    return out


def top(x):
    """Mean of the brightest quarter: robust to dark symbols and edge points on the face."""
    return float(np.mean(x[x >= np.percentile(x, 75)])) if len(x) else np.nan


def face(P, c, T):
    """Plane from the bright points, then every point on that plane with its range and cos(incidence)."""
    X = np.stack([P["x"], P["y"], P["z"]], 1).astype("f8") - c
    br = (P["reflectance"] >= T) & (np.linalg.norm(X, axis=1) <= 0.8)
    if br.sum() < 20:
        return None
    m = X[br].mean(0)
    n = np.linalg.eigh(np.cov(X[br].T))[1][:, 0]
    if np.hypot(n[0], n[1]) < 0.866:                          # plane more than 30 degrees from vertical
        return None
    u = np.array([-n[1], n[0], 0.0]) / np.hypot(n[0], n[1])
    Y = X - m
    f = (np.abs(Y @ n) <= 0.08) & (np.abs(Y @ u) <= 0.9) & (np.abs(Y[:, 2]) <= 0.9)
    if f.sum() < 30:
        return None
    F = P[f]
    vec = np.stack([F["x_origin"] - F["x"], F["y_origin"] - F["y"], F["z_origin"] - F["z"]], 1).astype("f8")
    r = np.linalg.norm(vec, axis=1)
    return F["reflectance"].astype("f8"), r, np.abs(vec @ n) / r


def describe(P, row):
    got = face(P, np.array([row.cx, row.cy, row.cz]), row.T)
    if got is None:
        return None
    refl, r, cos = got
    o = dict(n_face=len(refl), sat_share=float((refl == 255).mean()), theta_med=float(np.degrees(np.arccos(np.median(cos)))), r_med=float(np.median(r)))
    o["rho_cos"] = spearmanr(refl, cos)[0] if len(refl) > 5 else np.nan
    o["rho_r"] = spearmanr(refl, r)[0] if len(refl) > 5 else np.nan
    ok = (refl < 255) & (cos >= 0.3)                         # unsaturated, incidence up to about 72 degrees
    adj = {"raw": refl, "ang": refl / cos, "d2": refl * (r / 10) ** 2, "both": refl * (r / 10) ** 2 / cos}
    for k in VARS:
        o["desc_" + k] = top(adj[k][ok])
        for split, key in (("r", r), ("c", cos)):            # split-half by range and by incidence
            med = np.median(key[ok]) if ok.any() else 0.0
            lo, hi = ok & (key <= med), ok & (key > med)
            o[f"{k}_{split}_lo"] = top(adj[k][lo]) if lo.sum() >= 30 else np.nan
            o[f"{k}_{split}_hi"] = top(adj[k][hi]) if hi.sum() >= 30 else np.nan
    if ok.sum() > 10:                                         # residual trend of the corrected values with incidence and range
        rc, cc, rr = refl[ok], cos[ok], r[ok]
        for i, k in enumerate(KS):
            v = rc / cc ** k
            o[f"dp{i}"], o[f"tc{i}"], o[f"tr{i}"] = top(v), spearmanr(v, cc)[0], spearmanr(v, rr)[0]
        v = rc * (rr / 10) ** 2
        o["tc_d2"], o["tr_d2"] = spearmanr(v, cc)[0], spearmanr(v, rr)[0]
    deg = np.degrees(np.arccos(cos))
    for i in range(len(ABINS) - 1):
        m = (deg >= ABINS[i]) & (deg < ABINS[i + 1])
        o[f"a{i}"] = float(np.percentile(refl[m], 75)) if m.sum() >= 20 else np.nan
    near = cos >= 0.866
    for i in range(len(RBINS) - 1):
        m = near & (r >= RBINS[i]) & (r < RBINS[i + 1])
        o[f"r{i}"] = float(np.percentile(refl[m], 75)) if m.sum() >= 20 else np.nan
    return o


def geo(df):
    E = df.cx + df.section.map(lambda s: OFFSET.get(s, (0.0, 0.0))[0])
    N = df.cy + df.section.map(lambda s: OFFSET.get(s, (0.0, 0.0))[1])
    out = df.assign(E=E, N=N)
    try:
        from pyproj import Transformer
        lon, lat = Transformer.from_crs(2154, 4326, always_xy=True).transform(E.to_numpy(), N.to_numpy())
        out = out.assign(lon=lon, lat=lat)
    except ImportError:
        print("pyproj missing: run  pip install pyproj  to get lon/lat")
    return out


def report(D):
    T = D[D.tp]
    rep = [f"===== {len(D)} detections described ({len(T)} true, {len(D) - len(T)} false); saturation: "
           f"{(T.sat_share > 0.1).mean():.0%} of true detections have more than 10% of face points at 255, {(T.sat_share > 0.3).mean():.0%} more than 30% ====="]
    rep.append("\nincidence-angle response (true detections): median over signs of the 75th percentile of reflectance in each bin")
    for i in range(len(ABINS) - 1):
        x = T[f"a{i}"].dropna()
        rep.append(f"  {ABINS[i]:>2}-{ABINS[i + 1] - 1 if ABINS[i + 1] < 91 else 90} deg: {x.median():6.1f}   ({len(x)} signs)")
    rep.append("\nrange response at near-normal incidence (cos >= 0.866), same statistic")
    for i in range(len(RBINS) - 1):
        x = T[f"r{i}"].dropna()
        rep.append(f"  {RBINS[i]:>2}-{RBINS[i + 1]:>2} m: {x.median():6.1f}   ({len(x)} signs)")
    rep.append(f"\nmedian per-sign Spearman correlation of reflectance with cos(incidence): {T.rho_cos.median():+.2f}, with range: {T.rho_r.median():+.2f}")
    rep.append("\nsplit-half repeatability: Spearman rho across true detections between the descriptor from the lower and upper half of the face points")
    rep.append("  (higher = the correction makes a sign's brightness more repeatable)   split by range | split by incidence")
    for k in VARS:
        s = []
        for sp in ("r", "c"):
            d = T[[f"{k}_{sp}_lo", f"{k}_{sp}_hi"]].dropna()
            s.append(f"{spearmanr(d.iloc[:, 0], d.iloc[:, 1])[0]:+.2f} (n={len(d)})" if len(d) > 4 else "n/a")
        rep.append(f"  {k:<5} {s[0]:<16} {s[1]}")
    rep.append("  raw = reflectance as stored; ang = divided by cos(incidence); d2 = times (range/10)^2 (the old paper's term); both = d2 and ang")
    rep.append("\nresidual trend (the clean test): median per-sign Spearman correlation of the corrected reflectance with cos(incidence) and with range; 0 = fully corrected")
    rep.append("  correction              vs cos(inc)   vs range")
    for i, k in enumerate(KS):
        rep.append(f"  / cos^{k:<4}               {T[f'tc{i}'].median():+.2f}         {T[f'tr{i}'].median():+.2f}")
    rep.append(f"  x range^2 (old term)     {T.tc_d2.median():+.2f}         {T.tr_d2.median():+.2f}")
    tc = [T[f"tc{i}"].median() for i in range(len(KS))]
    rep.append(f"  best exponent on all true detections: k = {KS[int(np.argmin(np.abs(tc)))]}")
    rep.append("  leave-one-section-out: k chosen on the other sections, residual trend with cos on the held-out section (k chosen | none | k=1)")
    for s in sorted(T.section.unique()):
        tr, te = T[T.section != s], T[T.section == s]
        if len(tr) and len(te):
            j = int(np.argmin([abs(tr[f"tc{i}"].median()) for i in range(len(KS))]))
            rep.append(f"    {s:<7} k={KS[j]:<4} {te[f'tc{j}'].median():+.2f} | {te.tc0.median():+.2f} | {te[f'tc{len(KS) - 1}'].median():+.2f}   (n={len(te)})")
    rep.append(f"  signs with any near-normal view (0 to 29 deg): {int((T.a0.notna() | T.a1.notna()).sum())} of {len(T)}; median viewing angle {T.theta_med.median():.0f} deg")
    rep.append("\ntrue versus false detections, medians: " + "; ".join(
        f"{c} {T[c].median():.2f} vs {D[~D.tp][c].median():.2f}" for c in ("desc_raw", "sat_share", "rho_cos", "theta_med", "r_med")))
    return "\n".join(rep)


def main(a):
    acc = pd.read_csv(a.accepted)
    if "op" in acc:
        acc = acc[acc.op == a.op]
    acc = acc.reset_index(drop=True)
    pts = gather(a, acc)
    rows = []
    for i, r in enumerate(acc.itertuples()):
        o = describe(pts[i], r) if pts[i] is not None else None
        rows.append({**acc.loc[i].to_dict(), **(o or {}), "described": o is not None})
    D = geo(pd.DataFrame(rows))
    D.to_csv(a.work + "/step7_detections.csv", index=False)
    feats = [{"type": "Feature", "geometry": {"type": "Point", "coordinates": [r.lon, r.lat]},
              "properties": {"section": r.section, "p": round(r.p, 3), "desc": None if r.desc_raw != r.desc_raw else round(r.desc_raw, 1)}}
             for r in D.itertuples() if hasattr(r, "lon")]
    if feats:
        with open(a.work + "/step7_detections.geojson", "w", encoding="utf-8") as fo:
            json.dump({"type": "FeatureCollection", "features": feats}, fo)
    txt = report(D[D.described])
    txt += f"\n\nnot described (no plane or too few points): {int((~D.described).sum())} of {len(D)}"
    with open(a.work + "/step7_report.txt", "w", encoding="utf-8") as fo:
        fo.write(txt)
    print(txt)
    return D


def selftest():
    import types
    from retroscan_step6 import selftest as scene
    d = scene()
    D = main(types.SimpleNamespace(ply=d, work=d, accepted=d + "/step6_accepted.csv", op="f1", chunk=10 ** 6))
    assert D.described.mean() > 0.8 and D.sat_share.notna().any() and D.desc_raw.notna().sum() >= 20, D.described.mean()
    print("SELFTEST OK")


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        selftest()
        sys.exit(0)
    p = argparse.ArgumentParser()
    p.add_argument("--ply-dir", dest="ply", required=True)
    p.add_argument("--work-dir", dest="work", required=True)
    p.add_argument("--accepted", required=True)
    p.add_argument("--op", default="f1")
    p.add_argument("--chunk", type=int, default=3_000_000)
    main(p.parse_args())

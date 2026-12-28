"""RetroScan v2 geometric features (Weinmann 2015 eigenvalue descriptors + plane fit quality).
Reuses the exact voxel-DBSCAN clustering rules from retroscan_step3 so cluster ids align.
  python features_v2.py --selftest"""
import sys
import numpy as np, pandas as pd
from sklearn.cluster import DBSCAN
import retroscan_step3 as S3

V2_COLS = [
    "w_planarity", "w_linearity", "w_sphericity", "w_omnivariance", "w_anisotropy",
    "w_surface_var", "w_aspect_ratio", "w_flatness", "w_pt_density",
    "w_plane_rmse", "w_plane_inlier_3cm",
]


def shape_v2(P, e1=None, e2=None, e3=None):
    """Compute Weinmann (2015) eigenvalue features and plane-fit residuals for an (N, 3) point cloud."""
    if P is None or len(P) < 5:
        return {k: np.nan for k in V2_COLS}
    X = np.asarray(P, dtype="f8")
    c = X - X.mean(axis=0)
    w, v = np.linalg.eigh((c.T @ c) / len(c))
    l3, l2, l1 = np.maximum(w, 0.0)
    if l1 <= 1e-12:
        return {k: np.nan for k in V2_COLS}
    lsum = max(l1 + l2 + l3, 1e-12)
    if e1 is None or e2 is None or e3 is None:
        ext = np.diff(np.percentile(c @ v, [1, 99], axis=0), axis=0)[0]
        e3, e2, e1 = float(ext[0]), float(ext[1]), float(ext[2])
    orth = c @ v[:, 0]
    omni = float(np.cbrt(max(l1 * l2 * l3, 0.0)))
    return {
        "w_planarity": float((l2 - l3) / l1),
        "w_linearity": float((l1 - l2) / l1),
        "w_sphericity": float(l3 / l1),
        "w_omnivariance": omni,
        "w_anisotropy": float((l1 - l3) / l1),
        "w_surface_var": float(l3 / lsum),
        "w_aspect_ratio": float(e2 / max(e1, 1e-6)),
        "w_flatness": float(e3 / max(e2, 1e-6)),
        "w_pt_density": float(len(X) / max(e1 * e2, 1e-4)),
        "w_plane_rmse": float(np.sqrt(np.mean(orth ** 2))),
        "w_plane_inlier_3cm": float(np.mean(np.abs(orth) <= 0.03)),
    }


def v2_features_for_clusters(C, T, vox, eps, nany, cl_df):
    """Compute V2_COLS for each cluster id in cl_df using exact points C[reflectance >= T]."""
    Ct = C[C["reflectance"] >= T]
    if len(Ct) == 0 or cl_df.empty:
        return pd.DataFrame(columns=["cid"] + V2_COLS)
    p = np.stack([Ct["x"], Ct["y"], Ct["z"]], 1).astype("f8")
    ijk = np.floor(p / vox).astype("i8")
    ijk -= ijk.min(0)
    n3 = ijk.max(0) + 1
    _, inv = np.unique((ijk[:, 0] * n3[1] + ijk[:, 1]) * n3[2] + ijk[:, 2], return_inverse=True)
    inv = inv.ravel()
    cnt = np.bincount(inv)
    cen = np.stack([np.bincount(inv, p[:, k]) / cnt for k in range(3)], 1)
    lab = DBSCAN(eps=eps, min_samples=3, n_jobs=-1).fit_predict(cen)[inv]
    keep_cids = set(cl_df.loc[cl_df["e1"].notna(), "cid"].astype(int).tolist())
    ext_map = {
        int(r.cid): (float(r.e1), float(r.e2), float(r.e3))
        for r in cl_df.loc[cl_df["e1"].notna(), ["cid", "e1", "e2", "e3"]].itertuples(index=False)
    }
    rows = []
    for cid in sorted(keep_cids):
        m = lab == cid
        if int(m.sum()) < nany:
            continue
        e1, e2, e3 = ext_map[cid]
        feats = shape_v2(p[m], e1=e1, e2=e2, e3=e3)
        feats["cid"] = cid
        rows.append(feats)
    if not rows:
        return pd.DataFrame(columns=["cid"] + V2_COLS)
    return pd.DataFrame(rows, columns=["cid"] + V2_COLS).astype({"cid": "i8"})


def selftest():
    rng = np.random.default_rng(42)
    xs, zs = np.meshgrid(np.linspace(-0.4, 0.4, 25), np.linspace(0.0, 0.8, 25))
    plate = np.c_[xs.ravel(), rng.normal(0.0, 0.005, xs.size), zs.ravel()]
    blob = rng.normal(0.0, 0.35, (625, 3))
    fp = shape_v2(plate)
    fb = shape_v2(blob)
    assert fp["w_planarity"] > 0.90 and fp["w_plane_inlier_3cm"] > 0.95 and fp["w_sphericity"] < 0.01, fp
    assert fb["w_sphericity"] > 0.40 and fb["w_plane_inlier_3cm"] < 0.25, fb
    assert all(np.isnan(v) for v in shape_v2(np.zeros((3, 3))).values())
    print("FEATURES_V2 SELFTEST OK")


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        sys.exit(selftest())

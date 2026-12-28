"""Regression test suite verifying all 2026-12-28 audit fixes and repository hygiene."""
import argparse, subprocess, sys, tempfile
from pathlib import Path
import numpy as np, pandas as pd

REPO = Path(__file__).resolve().parents[1]
SRC = REPO / "src" / "retroscan"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import yeg3d_calibrate as CAL
import yeg3d_convert as CONV
import yeg3d_featurize as FEAT
import yeg3d_ground as GRD
import yeg3d_io as IO
import yeg3d_missed as MISS
import yeg3d_model as YM
import retroscan_step3 as S3
import retroscan_step5 as S5
import features_v2 as F2


def test_lut_tail_preservation():
    Hs = np.r_[np.full(50, 1000.0), np.full(206, 5.0)]
    Ht = np.r_[np.full(100, 1000.0), np.full(1, 50.0), np.zeros(155)]
    v1 = CAL.match(Hs, Ht)
    v2 = CAL.match_tail_preserve(Hs, Ht)
    assert v1[255] <= 105
    assert v2[255] == 255
    assert np.all(np.diff(v2) >= 0)
    assert v2[255] > v2[200] > v2[150]


def test_raw_sat_preserved():
    d = tempfile.mkdtemp()
    root = IO.fake_root(d)
    work = str(Path(d) / "w")
    # Force saturated points on zone 1 sign plates
    for p in IO.seg_files(root, 1):
        df = IO.read_ply(p)
        df.loc[df["label"] == 14, "intensity"] = 255.0
        hdr = f"ply\nformat ascii 1.0\nelement vertex {len(df)}\nproperty float x\nproperty float y\nproperty float z\nproperty float intensity\nproperty int label\nend_header\n"
        with open(p, "w", newline="\n", encoding="utf-8") as f:
            f.write(hdr)
            np.savetxt(f, df.to_numpy(), fmt="%.6f %.6f %.6f %.6f %d")
    CONV.main(argparse.Namespace(root=str(root), work=work, zone=1, force=False))
    GRD.run(root, work, [1])
    crushing_lut = [min(i, 104) for i in range(256)]
    IO.jdump({"mode": "global", "zones": {"1": crushing_lut}}, f"{work}/calib/lut.json")
    a = argparse.Namespace(
        root=str(root), work=work, zone=1, force=False, hc=2.5, tag="_rawsat",
        lut="matched", ground="local", gate_n=30000, gate_xy=3.0, gate_z=3.0,
        tile=50.0, margin=12.0, ts=[60, 80, 101], vox=0.1, eps=0.3, chunk=3_000_000,
        preserve_raw_stats=True, v2_features=True,
    )
    FEAT.run(a)
    df = pd.read_csv(f"{work}/zone1/features_rawsat.csv")
    tp = df[S3.is_tp(df)]
    assert (tp["sat"] == 0.0).all()
    assert (tp["raw_sat"] > 0.5).all()
    assert "w_plane_inlier_3cm" in df.columns


def test_inner_oob_buffer():
    d = tempfile.mkdtemp()
    root, work = YM.fake_zones(d)
    Z = {z: YM.load_zone(work, root, z) for z in (1, 2, 3, 4)}
    calls_v1, calls_v2 = [], []
    orig_fit = YM.S6.fit

    def spy_fit(target_list):
        def _fit(df, cols, seed=0):
            target_list.append(len(df))
            return orig_fit(df, cols, seed)
        return _fit

    YM.S6.fit = spy_fit(calls_v1)
    try:
        YM.loso(Z, YM.S5.BASE + YM.S5.CTX + YM.S6.NEW, 0, inner_buffer=False)
        YM.S6.fit = spy_fit(calls_v2)
        YM.loso(Z, YM.S5.BASE + YM.S5.CTX + YM.S6.NEW, 0, inner_buffer=True)
    finally:
        YM.S6.fit = orig_fit
    # For outer test zone 1 (first 3 inner fits: x=2, x=3, x=4), inner_buffer=True drops overlapping Z3/Z4 rows
    assert calls_v1[:3] == [460, 460, 460], calls_v1
    assert calls_v2[:3] == [460, 230, 230], calls_v2
    assert sum(calls_v2) < sum(calls_v1)


def test_extent_aware_nms():
    df = pd.DataFrame([
        {"cx": 0.0, "cy": 0.0, "cz": 1.0, "e1": 1.8},
        {"cx": 0.8, "cy": 0.0, "cz": 1.0, "e1": 1.8},
    ])
    p = np.array([0.9, 0.8])
    assert int(S5.detect(df, p, 0.5, rad=0.5, extent_aware=False).sum()) == 2
    assert int(S5.detect(df, p, 0.5, rad=0.5, extent_aware=True).sum()) == 1


def test_missed_names_bike_lane():
    assert MISS.NAMES[0] == "BikeLane"


def test_all_segments_bootstrap():
    d = tempfile.mkdtemp()
    root, work = YM.fake_zones(d)
    for z in (1, 2, 3, 4):
        sd = pd.read_csv(Path(work) / f"zone{z}" / "segments.csv")
        sd = pd.concat([sd, pd.DataFrame([{"name": "S_CLEAN", "cx": 150.0, "cy": 105.0}])], ignore_index=True)
        sd.to_csv(Path(work) / f"zone{z}" / "segments.csv", index=False)
    Z = {z: YM.load_zone(work, root, z) for z in (1, 2, 3, 4)}
    res = YM.loso(Z, YM.S5.BASE + YM.S5.CTX + YM.S6.NEW, 0)
    M = YM.masks(Z, res)
    t_v1 = YM.segment_table(Z, M, "f1", all_segments=False)
    t_all = YM.segment_table(Z, M, "f1", all_segments=True)
    assert len(t_all) == len(t_v1) + 4


def test_empty_tile_and_ctx_guards():
    empty_cloud = np.zeros(5, dtype=np.dtype([
        ("x", "<f4"), ("y", "<f4"), ("z", "<f4"),
        ("x_origin", "<f4"), ("y_origin", "<f4"), ("z_origin", "<f4"),
        ("reflectance", "<f4"),
    ]))
    empty_cloud["z"] = 100.0
    S5.SENSOR_H = 2.5
    assert S5.build_ctx(empty_cloud, 0.1, 1000) is None
    d = tempfile.mkdtemp()
    root = IO.fake_root(d)
    work = str(Path(d) / "w")
    CONV.main(argparse.Namespace(root=str(root), work=work, zone=1, force=False))
    GRD.run(root, work, [1])
    IO.jdump({"mode": "global", "zones": {"1": list(range(256))}}, f"{work}/calib/lut.json")
    FEAT.run(argparse.Namespace(
        root=str(root), work=work, zone=1, force=False, hc=2.5, tag="_empty",
        lut="matched", ground="local", gate_n=30000, gate_xy=3.0, gate_z=3.0,
        tile=50.0, margin=12.0, ts=[256], vox=0.1, eps=0.3, chunk=3_000_000,
    ))
    assert IO.jload(f"{work}/zone1/features_meta_empty.json")["clusters"] == 0


def test_no_bitpack_overflow():
    P = np.array([
        [-500.25, 50000.50, -100.00],
        [50000.00, -50000.00, 2500.75],
    ])
    I = np.array([10.0, 255.0])
    K = CONV.keys(P, I)
    assert K.shape == (2, 4)
    assert len(np.unique(CONV.kview(K))) == 2
    gk = GRD.skey_rows(P[:, 0], P[:, 1], P[:, 2])
    ord_ = np.argsort(GRD.skey_void(gk))
    hv, found = GRD.lookup_ground(gk[ord_], np.array([2.1, 3.4])[ord_], P[:, 0], P[:, 1], P[:, 2])
    assert found.all() and np.allclose(hv, [2.1, 3.4])


def test_features_v2_plane_vs_noise():
    rng = np.random.default_rng(7)
    xs, zs = np.meshgrid(np.linspace(-0.4, 0.4, 20), np.linspace(0.0, 0.8, 20))
    plate = np.c_[xs.ravel(), rng.normal(0.0, 0.004, xs.size), zs.ravel()]
    noise = rng.normal(0.0, 0.4, (400, 3))
    fp, fn = F2.shape_v2(plate), F2.shape_v2(noise)
    assert fp["w_plane_inlier_3cm"] > 0.9 and fp["w_planarity"] > 0.9 and fp["w_sphericity"] < 0.05
    assert fn["w_plane_inlier_3cm"] < 0.3 and fn["w_sphericity"] > 0.3


def test_repo_security_hygiene():
    r = subprocess.run(["git", "-C", str(REPO), "ls-files"], capture_output=True, text=True, check=True)
    files = [x.strip() for x in r.stdout.splitlines() if x.strip()]
    bad_ext = {".ply", ".las", ".laz", ".pcap", ".dat", ".npz", ".npy", ".bin", ".pkl"}
    nd_csvs = {
        "audit_cases_old_step5_blank.csv",
        "objects.csv",
        "step3_accepted.csv",
        "step5_accepted.csv",
        "step5_missed.csv",
        "step6_accepted.csv",
        "step6_missed.csv",
        "step7_detections.csv",
    }
    for f in files:
        p = Path(f)
        assert p.suffix.lower() not in bad_ext, f"Forbidden dataset/cache extension tracked: {f}"
        assert p.name.lower() not in {"kaggle.json", ".env"} and not p.name.lower().startswith("conference_"), f"Forbidden file tracked: {f}"
        assert not p.name.lower().startswith("gmail"), f"Personal email PDF tracked: {f}"
        if "paris_lille" in p.as_posix().lower():
            assert p.name.lower() not in nd_csvs, f"CC BY-NC-ND per-object CSV tracked: {f}"
    readme = (REPO / "README.md").read_text(encoding="utf-8")
    assert "Abstract ID 42" not in readme, "README.md must remain independent of conference/abstract submissions"


def test_colab_v2_without_raw_dir():
    exp_dir = str(REPO / "experiments")
    if exp_dir not in sys.path:
        sys.path.insert(0, exp_dir)
    import colab_yeg3d_v2_fast as CV2
    d = tempfile.mkdtemp()
    _, work = YM.fake_zones(d)
    mdir = Path(d) / "matched"
    mdir.mkdir()
    for z in (1, 2, 3, 4):
        pd.read_csv(Path(work) / f"zone{z}" / "features.csv").to_csv(mdir / f"zone{z}_features.csv", index=False)
        pd.read_csv(Path(work) / f"zone{z}" / "signs.csv").to_csv(mdir / f"zone{z}_signs.csv", index=False)
    CV2.run(argparse.Namespace(matched_dir=str(mdir), raw_dir=None, root=None, work=None, zones=None, out=str(Path(d) / "out"), seed=0))
    txt = (Path(d) / "out" / "E1_v2_comparison.txt").read_text(encoding="utf-8")
    assert "Ensemble_v2" in txt and "[WARNING]" in txt


def test_no_em_or_en_dashes_in_docs():
    doc_files = list(REPO.glob("*.md")) + list((REPO / "docs").glob("*.md")) + list((REPO / "docs").glob("*.mmd")) + list((REPO / "web").glob("*.md"))
    bad = []
    for p in doc_files:
        t = p.read_text(encoding="utf-8")
        if "\u2014" in t or "\u2013" in t:
            bad.append(str(p))
    assert not bad, f"Found em/en dash in: {bad}"

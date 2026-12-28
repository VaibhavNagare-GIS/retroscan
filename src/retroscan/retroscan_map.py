"""RetroScan map: web map (HTML) and static figure (PNG) of the detections, coloured by relative brightness.
Colab: !pip install -q folium pyproj
       !python retroscan_map.py --detections <work>/step7_detections.csv --out <work>/maps [--truth]
Brightness = dp3 from step 7 (reflectance / cos(incidence)^0.63, top quarter of the face points), split into thirds. --truth rings the false detections.
"""
import argparse, os
import numpy as np, pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

CITY = {"Lille1": "Lille", "Lille2": "Lille", "Paris": "Paris"}
OFFSET = {"Lille": (711164.0, 7064875.0), "Paris": (650976.0, 6861466.0)}      # RGF93 / Lambert-93, dataset description
COL = {"low": "#2c7bb6", "medium": "#fdae61", "high": "#d7191c"}


def prepare(a):
    D = pd.read_csv(a.detections)
    D = D[D.described.astype(bool)].copy() if "described" in D else D
    col = "dp3" if "dp3" in D else "desc_raw"
    D["bright"] = D[col]
    D["city"] = D.section.map(CITY)
    lo, hi = D.bright.quantile([1 / 3, 2 / 3])
    D["cls"] = np.where(D.bright <= lo, "low", np.where(D.bright <= hi, "medium", "high"))
    if "lon" not in D or D.lon.isna().any():
        from pyproj import Transformer
        E = D.cx + D.city.map(lambda c: OFFSET[c][0])
        N = D.cy + D.city.map(lambda c: OFFSET[c][1])
        D["lon"], D["lat"] = Transformer.from_crs(2154, 4326, always_xy=True).transform(E.to_numpy(), N.to_numpy())
    return D, col, lo, hi


def html_map(D, city, path, truth, col):
    import folium
    d = D[D.city == city]
    m = folium.Map(location=[d.lat.mean(), d.lon.mean()], zoom_start=16, tiles="OpenStreetMap")
    for r in d.itertuples():
        txt = (f"{r.section}<br>brightness ({col}): {r.bright:.0f}<br>probability: {r.p:.2f}<br>viewing angle: {r.theta_med:.0f} deg, range: {r.r_med:.1f} m"
               f"<br>saturated face points: {r.sat_share:.0%}<br>face points: {r.n_face}")
        if truth:
            txt += f"<br>correct: {bool(r.tp)}; dataset class: {r.class_name}"
        folium.CircleMarker([r.lat, r.lon], radius=7, color="black" if (truth and not r.tp) else COL[r.cls], weight=3 if (truth and not r.tp) else 1,
                            fill=True, fill_color=COL[r.cls], fill_opacity=0.9, popup=folium.Popup(txt, max_width=260)).add_to(m)
    legend = ("<div style='position:fixed;bottom:25px;left:25px;z-index:9999;background:white;padding:8px;border:1px solid #888;font-size:13px'>"
              "<b>Relative brightness</b> (angle corrected)<br>" + "".join(f"<span style='color:{COL[k]}'>&#9679;</span> {k}<br>" for k in COL) +
              ("<span style='border:2px solid black;border-radius:50%'>&nbsp;&nbsp;</span> false detection<br>" if truth else "") + "</div>")
    m.get_root().html.add_child(folium.Element(legend))
    m.fit_bounds([[d.lat.min(), d.lon.min()], [d.lat.max(), d.lon.max()]])
    m.save(path)


def png_map(D, city, path, truth, col):
    d = D[D.city == city]
    fig, ax = plt.subplots(figsize=(6.5, 4.2))
    for k in COL:
        s = d[d.cls == k]
        ax.scatter(s.cx, s.cy, s=34, c=COL[k], edgecolors="k", linewidths=0.4, label=k)
    if truth and (~d.tp).any():
        s = d[~d.tp]
        ax.scatter(s.cx, s.cy, s=90, facecolors="none", edgecolors="k", linewidths=1.2, label="false detection")
    ax.set_aspect("equal")
    ax.set_xlabel("x (m, dataset local)")
    ax.set_ylabel("y (m, dataset local)")
    ax.set_title(f"{city}: detections by relative brightness ({col}, thirds)", fontsize=10)
    ax.legend(fontsize=8, title="brightness", title_fontsize=8)
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=200)
    plt.close(fig)


def main(a):
    os.makedirs(a.out, exist_ok=True)
    D, col, lo, hi = prepare(a)
    for city in D.city.unique():
        html_map(D, city, f"{a.out}/retroscan_map_{city}.html", a.truth, col)
        png_map(D, city, f"{a.out}/retroscan_detections_{city}.png", a.truth, col)
    print(f"{len(D)} detections; brightness column {col}; thirds split at {lo:.0f} and {hi:.0f}; written to {a.out}")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--detections", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--truth", action="store_true", help="ring the false detections (uses ground truth, evaluation figure only)")
    main(p.parse_args())

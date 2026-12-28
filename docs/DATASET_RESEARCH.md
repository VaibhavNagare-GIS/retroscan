# Verified Public LiDAR Dataset Research (Traffic Signs and Intensity)

Last verified: 2026-12-28. Rules: do not commit or redistribute raw point clouds; verify license terms before downloading or publishing derived outputs.

## Active and Recommended Benchmarks

| Dataset | Sensor & Location | Sign Class & Intensity | License | Size & Effort | Status & Links |
|---|---|---|---|---|---|
| **Paris-Lille-3D** | Velodyne HDL-32E (30 deg tilt), Lille & Paris, France | Traffic sign (`302020600`, 138 objects) + reflectance + per-point origin | CC BY-NC-ND 3.0 (no redistribution) | ~144M pts (3 train sections); done | Completed (Oct 2026). [Portal](https://npm3d.fr/paris-lille-3d), [Paper](https://doi.org/10.1177/0278364918767506) |
| **YEG3D** | HESAI XT32M1X, Edmonton, Canada | Sign (`14`, 900 scored objects <= 20 m) + intensity (`0..255`, normalization method `[U]`) + trajectory `.las` | CC BY 4.0 | 25.6 GB zip, 672,265,626 header pts (~682M cited in paper, diff `[U]`) | Completed v1 (Dec 2026), upgrading v2. [Zenodo](https://doi.org/10.5281/zenodo.20561546), [Paper](https://doi.org/10.1038/s41597-026-07830-y) |
| **Paris-CARLA-3D (Real)** | Velodyne HDL-32E (45 deg tilt), Paris, France | `TrafficSign` (class 12, 93 objects, 27 test) + intensity + per-point origin | CC BY-NC-ND 3.0 (no redistribution) | 6 binary PLY files (3.0 GB total, **already on local disk**) | Ready (`experiments/pc3d_eval.py`). Note: firmware shift alters intensity scale between drives. [Portal](https://npm3d.fr/paris-carla-3d), [Paper](https://doi.org/10.3390/rs13224713) |
| **PandaSet** | Hesai Pandar64 + solid-state, San Francisco, USA | `Signs` semantic class + intensity + poses | **CC BY 4.0** (most permissive open license) | Medium; `.pkl.gz` sweep-to-cloud reader needed | Top candidate for 3rd/4th benchmark. [Site](https://pandaset.org/), [Devkit](https://github.com/scaleapi/pandaset-devkit), [HF Mirror](https://huggingface.co/datasets/georghess/pandaset) |
| **SemanticKITTI** | Velodyne HDL-64E, Karlsruhe, Germany | `traffic-sign` class + remission intensity + poses | CC BY-NC-SA 4.0 | ~80 GB (KITTI Odometry `.bin`) + 179 MB labels; high effort (scan-by-scan) | Best post-conference journal benchmark. [Portal](https://semantic-kitti.org/), [KITTI Odometry](http://www.cvlibs.net/datasets/kitti/eval_odometry.php) |
| **KITTI-360** | Velodyne HDL-64E + SICK LMS 200, Karlsruhe, Germany | `traffic sign` class + intensity + poses/accumulated scans | CC BY-NC-SA 3.0 | Large; medium-high effort | Strong alternative to SemanticKITTI. [Portal](http://www.cvlibs.net/datasets/kitti-360/), [Scripts](https://github.com/autonomousvision/kitti360Scripts) |
| **SemanticPOSS** | Hesai Pandora 40-beam, Beijing campus, China | Traffic sign (IDs 10, 11, 12) + intensity (KITTI format) | CC BY-NC-SA 3.0 | Smaller than KITTI; medium effort | Good cross-sensor Hesai test (campus scale). [Site](http://www.poss.pku.edu.cn), [arXiv](https://arxiv.org/abs/2002.09147) |
| **Waymo Open (3D SemSeg)** | Custom 5-LiDAR rig, US cities | `TYPE_SIGN` + intensity + elongation | Waymo Non-Commercial | Very large (GCP); high effort | Optional future benchmark. [Portal](https://waymo.com/open/) |
| **TUM 3DSensorDB / A2D2** | MLS + CityGML LOD3, Ingolstadt, Germany | Repeat-scan radiometric stability; raw cloud public download `[U]` | Open code (`sensordb`) | Research lead | Best lead for repeat-pass brightness stability. [GitHub](https://github.com/tum-gis/sensordb), [Site](https://sensordb.org/) |

## Unsuitable or Rejected Datasets
- **Toronto-3D** ([GitHub](https://github.com/WeikaiTan/Toronto-3D)): 8 classes; merges poles, signs, and lamp posts into one utility class (no isolated sign class).
- **IDD-3D**: boxes for vehicles, pedestrians, riders, animals; no traffic-sign class seen.
- **DALES / UrbanBIS**: airborne/photogrammetric datasets, not ground-level mobile LiDAR.
- **Paris-Lille-3D unlabelled test clouds** (`dijon_9`, `ajaccio_2`, `ajaccio_57`): ~100 m each, no sign ground truth, evaluation server merges poles/signs/lights.
- **Calibrated retroreflectivity ground truth**: No public mobile LiDAR dataset with paired handheld retroreflectometer sign readings was found. Field validation on Indian highways remains future work.

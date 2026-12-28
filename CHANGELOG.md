# Changelog

All notable changes to RetroScan are documented in this file.
Format: Semantic Versioning, ISO date/time (IST), rationale, and rollback notes.

## [1.1.1-ci] - 2026-12-28 (branch `fix/ci-and-pages-deploy`)
### Summary
- Diagnosed GitHub Actions run `52261516432` failure on `main`: `npm ci`, `typecheck`, `vitest` (2/2 files, 5/5 tests), and `vite build` all passed; `actions/configure-pages@v5` failed with `HttpError: Not Found` because GitHub Pages had not been initialized in repository settings.
- Added `.github/workflows/ci.yml` running `web-ci`, `python-ci` (including `export_web_crops.py --selftest`, `build_web_data.py` drift check, and `run_all_test_scripts.sh --no-log --python-only`), and `repo-hygiene` (forbidden files, em/en dashes, wording check) on every `pull_request` and `push` to `main`.
- Upgraded `.github/workflows/deploy-pages.yml` to Node 24 native actions (`actions/checkout@v7`, `actions/setup-node@v7`, `actions/configure-pages@v6`, `actions/upload-pages-artifact@v5`, `actions/deploy-pages@v5`) and added a GitHub Pages API preflight check so `push` skips cleanly with a notice when Pages is unconfigured while `workflow_dispatch` fails fast with an actionable error.
- Added `pyproj>=3.7.0` to `requirements-laptop.txt` so fresh environments and CI can run `web/scripts/build_web_data.py`.
- Updated `testing/run_all_test_scripts.ps1` and `testing/run_all_test_scripts.sh` (with `--no-log` and `--python-only`) to include `export_web_crops.py --selftest` and `web/` typecheck, Vitest, and build checks.
- Updated `AGENTS.md` (fixed stale tag reference `v1.0.0-frozen`, added 3D/web skills, and codified public-only concise PR description and CI gate rules), `docs/ARCHITECTURE_DIAGRAM.mmd`, and `docs/ARCHITECTURE_DOCUMENTATION.md`.

### Architectural Decisions
- Kept PR checks (`ci.yml`) read-only and separate from deployment (`deploy-pages.yml`) so unmerged PRs never request `pages: write` or `id-token: write`.
- Used a preflight status check (`GET /repos/{owner}/{repo}/pages`) instead of `enablement: true` because `GITHUB_TOKEN` lacks repository-admin rights to initialize Pages.

### Rollback / Forward-Fix Path
- Rollback: revert this merge commit on `main` to return to `v1.1.0-web`.
- Forward-fix: patch under `.github/workflows/` or `testing/`, re-run `testing/run_all_test_scripts.ps1`, and open a `fix/` PR.
- No database migrations or frozen v1 pipeline changes exist.

## [1.1.0-web] - 2026-12-28 (branch `feat/web-showcase`)
### Summary
- Added the daylight-only static web showcase under `web/` (React 19, Vite 8, TypeScript, Tailwind CSS v4, Three.js 0.188, GSAP 3.15, MapLibre GL JS 6.23, Vitest 5).
- Built procedural stylized gouache 3D Indian expressway hero (`web/src/hero3d/`) featuring left-hand IDM car-following traffic with cubic overtaking, white Survey SUV with roof LiDAR pod pedestal and live rear telemetry screen, 3 NH-48 overhead gantries + 12 IRC:67 roadside signs with texture caching, GLSL scan rings, and 3-shot camera loop (Viaduct, 3/4 rear-left Gantry tracking, rear-hatch + roof crane LiDAR scan).
- Added interactive Zone3-1-3 LiDAR corridor viewer (`LidarCorridorViewer.tsx`) with Semantic RGB / Raw Intensity modes, aligned sign bounding boxes, and bottom-right legends synchronized with the 3D Edmonton MapLibre explorer (`EdmontonMapExplorer.tsx`) displaying all 900 CC BY 4.0 YEG3D sign summary coordinates (`pyproj 3.8` EPSG:32612 to EPSG:4326), operating-point opacity sync (`Best-F1 (742)` / `Recall (774)`), OpenFreeMap vector 3D buildings (reusing Liberty's existing `fill-extrusion` layer to avoid z-fighting), and Esri World Imagery satellite basemap.
- Added `web/scripts/build_web_data.py` and `experiments/export_web_crops.py` (with optional `--signs` geojson box projection and expanded self-test).
- Added `.github/workflows/deploy-pages.yml` for GitHub Pages deployment, GEO/SEO/AEO metadata (`robots.txt`, `sitemap.xml`, `llms.txt`, `FAQPage` JSON-LD parity), strict CSP allowing MapLibre blob workers and OpenFreeMap subdomains, anti-copy protections (`onContextMenu`, `onDragStart`, `user-select: none`), memory/`sessionStorage` caching, and exact footer copyright (`© 2027. All rights reserved.`).
- Fixed SVG `favicon.svg` scan swath direction, `vite.config.ts` chunk warning limit (`1050`), MapLibre listener deduplication and initial-mount `setStyle` race condition, and expanded `dataIntegrity.test.ts` gates.
- Updated `docs/ARCHITECTURE_DIAGRAM.mmd` (`E7` node) and `docs/ARCHITECTURE_DOCUMENTATION.md`.

### Architectural Decisions
- Kept `web/` decoupled from frozen `src/retroscan/` and ND-licensed datasets: only CC BY 4.0 YEG3D sign summaries and aggregate benchmark figures are bundled; raw point clouds and Paris-Lille-3D / Paris-CARLA-3D per-object coordinates remain excluded.
- Removed dark mode completely to preserve the daylight editorial gouache palette and reduce styling surface.
- Used `base: "./"` and lazy code-splitting (`LidarCorridorViewer`, `EdmontonMapExplorer`, `vendor-maplibre`) so initial landing JS stays under 30 kB gzipped on slow connections.

### Rollback / Forward-Fix Path
- Rollback: revert the `feat/web-showcase` PR or run `git checkout v1.0.0-frozen` to return to the frozen v1 baseline without `web/`.
- Forward-fix: patch under `web/`, re-run `npm run typecheck`, `npm test`, `npm run build`, and `testing/run_all_test_scripts.ps1`.
- No database migrations exist.

## [1.0.0] - 2026-12-28 (Frozen v1 Baseline, tag `v1.0.0-frozen`)
### Summary
- Frozen CPU-only Random Forest pipeline (`RetroScan: Road Sign Detection and Relative Brightness Reporting from Mobile LiDAR Point Clouds Using Random Forest`).
- Paris-Lille-3D (143,996,701 points within 20.0 m in target histogram, 138 signs, 3 sections, leave-one-section-out): best-F1 point found 90/138 signs (R 65.2%, P 78.3%, F1 71.1%, 25 FP); precision point found 76/138 (P 87.4%, R 55.1%, F1 67.6%). Reflectance fell with incidence angle; dividing by `cos(theta)^0.63` removed the trend while range showed no trend up to 14 m.
- YEG3D (672,265,626 header points, 900 sign objects within 20 m, 7 zones, leave-one-zone-out with 40 m outer leakage buffer): best-F1 point found 742/900 signs (R 82.4%, P 89.5%, F1 85.8%, 95% segment-bootstrap F1 83.6% to 88.0%, 87 FP, 835 accepted including 6 duplicate TP detections on large signs). Recall point found 774/900 (R 86.0%, P 82.8%, F1 84.4%).
- Rule baseline on YEG3D: 557/900 (P 75.6%, R 61.9%, F1 68.1%).
- Unchanged Paris-Lille-3D model on YEG3D (E2, matched intensity): cluster ROC AUC 0.959 to 0.990 across zones, but fixed threshold found 305/900 (33.9%).
- Five sensitivity runs (no intensity map F1 86.6%, Hc +/- 0.4 m F1 86.1% and 86.2%, fixed height per zone F1 85.5%, relaxed size gate F1 85.3% / recall point 89.0%, lower thresholds 40/50 F1 86.1%) each moved best-F1 by under 1 point.
- Removed 8 per-object derived CSVs from `results/v1_frozen/paris_lille/` (`audit_cases_OLD_step5_blank.csv`, `objects.csv`, `step3_accepted.csv`, `step5_accepted.csv`, `step5_missed.csv`, `step6_accepted.csv`, `step6_missed.csv`, `step7_detections.csv`) to keep the repository strictly compliant with Paris-Lille-3D's CC BY-NC-ND 3.0 license; retained all aggregate `.txt` reports, `step6_pr.csv`, and `median_reflectance_by_range.csv`.
- Upgraded `docs/ARCHITECTURE_DIAGRAM.mmd` (6-subgraph colorblind-safe flowchart) and synced `docs/ARCHITECTURE_DOCUMENTATION.md` and `README.md`.
- Added `docs/ZENODO_AND_CITATION_GUIDE.md` (existing DOI `10.5281/zenodo.20474887` New-version lineage guide) and `docs/RETROREFLECTOMETER_RESEARCH.md` (ODOT SPR-799, ZND, TUM 3DSensorDB/A2D2, and field-validation protocol).
- Cleaned `README.md`, `CITATION.cff`, and release tag (`v1.0.0-frozen`) to be fully independent of any specific submission venue.

### Architectural Decisions
- Kept original frozen scripts unmodified in `src/retroscan/` at tag `v1.0.0-frozen` and ND-clean aggregate summaries in `results/v1_frozen/`.
- Excluded all raw datasets, `.ply`/`.las`/`.dat`/`.npz` caches, `kaggle.json`, payment receipts, and email PDFs via `.gitignore`.
- Chose Apache-2.0 for code, CC BY 4.0 for docs/figures, and `CITATION.cff` for attribution.

### Rollback / Forward-Fix Path
- Rollback: `git checkout v1.0.0-frozen` restores the exact frozen baseline codebase and ND-clean result summaries.
- No database migrations exist.

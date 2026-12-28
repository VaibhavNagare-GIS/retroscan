# Zenodo Archiving and Citation Guide

Last updated: 2026-12-28.

## 1. GitHub vs Zenodo: Why Use Both
- **GitHub** is the active workspace for code, tests, branches, pull requests, issues, and the GitHub Pages showcase. It is mutable and does not mint a persistent DOI.
- **Zenodo** (CERN) mints a permanent DOI, keeps an immutable archive snapshot of each release, tracks version lineage through a concept DOI, and integrates cleanly with ORCID, Google Scholar, and academic bibliographies.
- **Recommended researcher setup**: develop on GitHub with pull requests and version tags, and archive major reproducible releases on Zenodo. Code stays Apache-2.0; documentation, tables, and figures stay CC BY 4.0.

## 2. Decision for Existing DOI `10.5281/zenodo.20474887`
Verified from `references.bib` in the earlier project archive:
- Existing Zenodo record: `https://zenodo.org/uploads/20474887`
- Published DOI: `10.5281/zenodo.20474887`
- Published date: `2026-05-31`
- Current archive file: `RetroScan-Results&Code.zip` (CC BY 4.0)
- Problem with current metadata: the title references "Indian National Highways", which does not match the current public-dataset scope (Paris-Lille-3D and YEG3D).

### Decision Tree
1. **Do NOT delete or abandon the old DOI.** Published Zenodo DOIs are permanent and must never be broken if cited anywhere.
2. **Do NOT create a brand-new unrelated deposit** for the same software project unless the scope becomes a completely separate tool. Fragmenting DOIs splits citation counts.
3. **Recommended path: publish a "New version" inside record `10.5281/zenodo.20474887`**, keeping the existing concept DOI family intact:
   - Use **New version** (creates a fresh version DOI while keeping the old record archived and linking both under the concept DOI).
   - Update the title to: `RetroScan: Road Sign Detection and Relative Brightness Reporting from Mobile LiDAR Point Clouds Using Random Forest`
   - Update authors in order: (1) Vaibhav S. Nagare, (2) Dr. Aravinth R., BVIEER, Bharati Vidyapeeth (Deemed to be) University, Pune, India.
   - Update the description to clarify that RetroScan outputs **relative brightness** (not calibrated retroreflectivity) and that Indian highway application is future work requiring paired handheld retroreflectometer readings.
   - Add a clear version note explaining that the earlier May 2026 upload has been superseded by `v1.0.0-frozen`.
   - Select **Software** as the upload type, set license to **Apache-2.0** (matching code) with documentation noted as CC BY 4.0, and upload a clean release tarball/zip containing ONLY the allowlisted files below.

### Wait: What About GitHub-Zenodo Auto-Sync?
- GitHub-Zenodo auto-archiving only triggers cleanly once the GitHub repository becomes **Public**.
- While `VaibhavNagare-GIS/retroscan` is **Private**, upload the release zip manually via **New version** on Zenodo (for `v1.0.0-frozen` or once you are ready to freeze a public snapshot).
- When you later switch the repository from Private to Public, enable the Zenodo GitHub integration (`zenodo.org -> Account -> GitHub -> flip retroscan ON`) for future tags such as `v2.0.0`. Note: enabling the integration later starts a new concept DOI unless you continue updating `10.5281/zenodo.20474887` manually via New version. Keeping one lineage via manual New version on `10.5281/zenodo.20474887` is preferred if you already cite that DOI.

## 3. Exact Include / Exclude Checklist for Zenodo Uploads

### Include
- `src/retroscan/` (Python scripts and `gt_signs_template.csv`)
- `experiments/` (reproducible benchmark scripts, once promoted to a tagged release)
- `results/v1_frozen/yeg3d/` (text reports, metadata JSONs, and YEG3D CC BY 4.0 CSV summaries)
- `results/v1_frozen/paris_lille/` (aggregate `.txt` reports, `step6_pr.csv`, `median_reflectance_by_range.csv` ONLY)
- `docs/`, `testing/`, `README.md`, `LICENSE`, `NOTICE`, `CITATION.cff`, `CHANGELOG.md`, `requirements-labpc.txt`, `requirements-laptop.txt`

### Never Include (Security, Size, and License Compliance)
- Any raw point cloud data (`.ply`, `.las`, `.laz`, `.bin`, `.dat`, `.npz`, `.npy`, feature `cache/`)
- Any per-object derived CSVs from **CC BY-NC-ND 3.0** datasets (`Paris-Lille-3D` and `Paris-CARLA-3D` object/centroid/detection tables: `objects.csv`, `step3_accepted.csv`, `step5_accepted.csv`, `step5_missed.csv`, `step6_accepted.csv`, `step6_missed.csv`, `step7_detections.csv`, `audit_cases_OLD_step5_blank.csv`)
- Credentials or personal files (`kaggle.json`, `.env`, SSH keys, payment receipts, email exports, draft PDFs)
- Virtual environments (`.venv/`, `rsenv/`) or `__pycache__/`

## 4. Citation Metadata
- Repository citation file: `CITATION.cff` (recognized automatically by GitHub's "Cite this repository" widget).
- Update `CITATION.cff` with a `doi:` field only after the new Zenodo version DOI is minted and verified.
- Keep `NOTICE` updated with full upstream citations for Paris-Lille-3D, YEG3D, and Paris-CARLA-3D.

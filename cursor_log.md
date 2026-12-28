
## Test Run 2026-12-28 05:37:58 (branch: uninitialized)
Passed: 15 | Failed: 0
- PASS: yeg3d_facts
- PASS: yeg3d_convert
- PASS: yeg3d_calibrate
- PASS: yeg3d_ground
- PASS: yeg3d_ceiling
- PASS: yeg3d_missed
- PASS: yeg3d_featurize
- PASS: yeg3d_model
- PASS: yeg3d_all
- PASS: yeg3d_e2
- PASS: yeg3d_rules
- PASS: yeg3d_origin_check
- PASS: yeg3d_next
- PASS: pll3d_reflectance_hist
- PASS: retroscan_apply


## Test Run 2026-12-28 06:02:22 (branch: feat/v2-pipeline)
Passed: 18 | Failed: 1
- PASS: yeg3d_facts
- PASS: yeg3d_convert
- PASS: yeg3d_calibrate
- PASS: yeg3d_ground
- PASS: yeg3d_ceiling
- PASS: yeg3d_missed
- PASS: yeg3d_featurize
- PASS: yeg3d_model
- PASS: yeg3d_all
- PASS: yeg3d_e2
- PASS: yeg3d_rules
- PASS: yeg3d_origin_check
- PASS: yeg3d_next
- PASS: pll3d_reflectance_hist
- PASS: retroscan_apply
- PASS: features_v2
- PASS: colab_yeg3d_v2_fast
- PASS: pc3d_eval
- FAIL: pytest test_regressions.py (exit 1)


## Test Run 2026-12-28 (branch: feat/v2-pipeline, pytest rerun after assertion fix)
Passed: 18/18 self-tests (prior run, unchanged scripts) + 12/12 pytest test_regressions.py (0 failed, 0 skipped)
- Fixed test_inner_oob_buffer assertion to check outer test zone 1 inner fits directly (calls_v1[:3] == [460, 460, 460], calls_v2[:3] == [460, 230, 230]).

## Test Run 2026-12-28 (branch: feat/v2-pipeline, post-rebase ND-clean + README hygiene check)
Passed: 12/12 pytest testing/test_regressions.py (0 failed, 202.80s)
- Added assertions in test_repo_security_hygiene for all 8 removed Paris-Lille-3D CC BY-NC-ND per-object CSVs and README.md independence from conference/abstract IDs.
- All 12 tests passed including test_no_em_or_en_dashes_in_docs.

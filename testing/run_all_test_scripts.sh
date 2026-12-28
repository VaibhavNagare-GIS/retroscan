#!/usr/bin/env bash
set -uo pipefail
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PY="${REPO}/.venv/bin/python"
if [ ! -x "$PY" ]; then PY="python3"; fi
SRC="${REPO}/src/retroscan"
EXP="${REPO}/experiments"
LOG="${REPO}/cursor_log.md"

PASSED=0
FAILED=0
ROWS=()

run_one() {
  local name="$1" path="$2" arg="$3"
  if (cd "$SRC" && "$PY" "$path" "$arg" >/tmp/rs_test.out 2>&1); then
    echo "[PASS] ${name}"
    ROWS+=("- PASS: ${name}")
    PASSED=$((PASSED + 1))
  else
    local rc=$?
    echo "[FAIL] ${name} (exit ${rc})"
    cat /tmp/rs_test.out
    ROWS+=("- FAIL: ${name} (exit ${rc})")
    FAILED=$((FAILED + 1))
  fi
}

for s in yeg3d_facts yeg3d_convert yeg3d_calibrate yeg3d_ground yeg3d_ceiling yeg3d_missed yeg3d_featurize yeg3d_model yeg3d_all yeg3d_e2 yeg3d_rules yeg3d_origin_check yeg3d_next pll3d_reflectance_hist; do
  run_one "$s" "${SRC}/${s}.py" "--selftest"
done
run_one "retroscan_apply" "${SRC}/retroscan_apply.py" "selftest"
[ -f "${SRC}/features_v2.py" ] && run_one "features_v2" "${SRC}/features_v2.py" "--selftest"
[ -f "${EXP}/colab_yeg3d_v2_fast.py" ] && run_one "colab_yeg3d_v2_fast" "${EXP}/colab_yeg3d_v2_fast.py" "--selftest"
[ -f "${EXP}/pc3d_eval.py" ] && run_one "pc3d_eval" "${EXP}/pc3d_eval.py" "--selftest"

if [ -f "${REPO}/testing/test_regressions.py" ]; then
  if "$PY" -m pytest "${REPO}/testing/test_regressions.py" -v; then
    ROWS+=("- PASS: pytest test_regressions.py")
    PASSED=$((PASSED + 1))
  else
    ROWS+=("- FAIL: pytest test_regressions.py")
    FAILED=$((FAILED + 1))
  fi
fi

TS="$(date '+%Y-%m-%d %H:%M:%S')"
BRANCH="$(git -C "$REPO" rev-parse --abbrev-ref HEAD 2>/dev/null || echo 'uninitialized')"
{
  echo ""
  echo "## Test Run ${TS} (branch: ${BRANCH})"
  echo "Passed: ${PASSED} | Failed: ${FAILED}"
  printf '%s\n' "${ROWS[@]}"
} >> "$LOG"

echo "TOTAL: Passed=${PASSED} Failed=${FAILED}"
[ "$FAILED" -eq 0 ]

$ErrorActionPreference = 'Continue'
$repo = Split-Path -Parent $PSScriptRoot
$py = Join-Path $repo '.venv\Scripts\python.exe'
if (-not (Test-Path $py)) { $py = 'python' }
$src = Join-Path $repo 'src\retroscan'
$exp = Join-Path $repo 'experiments'
$web = Join-Path $repo 'web'
$logFile = Join-Path $repo 'cursor_log.md'

$scripts = @(
  @{ Name = 'yeg3d_facts'; Path = "$src\yeg3d_facts.py"; Arg = '--selftest' },
  @{ Name = 'yeg3d_convert'; Path = "$src\yeg3d_convert.py"; Arg = '--selftest' },
  @{ Name = 'yeg3d_calibrate'; Path = "$src\yeg3d_calibrate.py"; Arg = '--selftest' },
  @{ Name = 'yeg3d_ground'; Path = "$src\yeg3d_ground.py"; Arg = '--selftest' },
  @{ Name = 'yeg3d_ceiling'; Path = "$src\yeg3d_ceiling.py"; Arg = '--selftest' },
  @{ Name = 'yeg3d_missed'; Path = "$src\yeg3d_missed.py"; Arg = '--selftest' },
  @{ Name = 'yeg3d_featurize'; Path = "$src\yeg3d_featurize.py"; Arg = '--selftest' },
  @{ Name = 'yeg3d_model'; Path = "$src\yeg3d_model.py"; Arg = '--selftest' },
  @{ Name = 'yeg3d_all'; Path = "$src\yeg3d_all.py"; Arg = '--selftest' },
  @{ Name = 'yeg3d_e2'; Path = "$src\yeg3d_e2.py"; Arg = '--selftest' },
  @{ Name = 'yeg3d_rules'; Path = "$src\yeg3d_rules.py"; Arg = '--selftest' },
  @{ Name = 'yeg3d_origin_check'; Path = "$src\yeg3d_origin_check.py"; Arg = '--selftest' },
  @{ Name = 'yeg3d_next'; Path = "$src\yeg3d_next.py"; Arg = '--selftest' },
  @{ Name = 'pll3d_reflectance_hist'; Path = "$src\pll3d_reflectance_hist.py"; Arg = '--selftest' },
  @{ Name = 'retroscan_apply'; Path = "$src\retroscan_apply.py"; Arg = 'selftest' }
)

if (Test-Path "$src\features_v2.py") { $scripts += @{ Name = 'features_v2'; Path = "$src\features_v2.py"; Arg = '--selftest' } }
if (Test-Path "$exp\colab_yeg3d_v2_fast.py") { $scripts += @{ Name = 'colab_yeg3d_v2_fast'; Path = "$exp\colab_yeg3d_v2_fast.py"; Arg = '--selftest' } }
if (Test-Path "$exp\pc3d_eval.py") { $scripts += @{ Name = 'pc3d_eval'; Path = "$exp\pc3d_eval.py"; Arg = '--selftest' } }
if (Test-Path "$exp\export_web_crops.py") { $scripts += @{ Name = 'export_web_crops'; Path = "$exp\export_web_crops.py"; Arg = '--selftest' } }

$passed = 0
$failed = 0
$rows = @()
Push-Location $src
try {
  foreach ($s in $scripts) {
    $out = & $py $s.Path $s.Arg 2>&1
    $rc = $LASTEXITCODE
    if ($rc -eq 0) {
      $passed++
      Write-Host "[PASS] $($s.Name)"
      $rows += "- PASS: $($s.Name)"
    } else {
      $failed++
      Write-Host "[FAIL] $($s.Name) (exit $rc)"
      Write-Host ($out | Out-String)
      $rows += "- FAIL: $($s.Name) (exit $rc)"
    }
  }
} finally {
  Pop-Location
}

$regPath = Join-Path $PSScriptRoot 'test_regressions.py'
if (Test-Path $regPath) {
  Write-Host '--- Running pytest regression suite ---'
  $pout = & $py -m pytest $regPath -v 2>&1
  $prc = $LASTEXITCODE
  Write-Host ($pout | Out-String)
  if ($prc -eq 0) {
    $passed++
    $rows += "- PASS: pytest test_regressions.py"
  } else {
    $failed++
    $rows += "- FAIL: pytest test_regressions.py (exit $prc)"
  }
}

$npmCmd = Get-Command npm -ErrorAction SilentlyContinue
if ((Test-Path "$web\package.json") -and (Test-Path "$web\node_modules") -and $npmCmd) {
  $webChecks = @(
    @{ Name = 'web typecheck'; Args = @('--prefix', $web, 'run', 'typecheck') },
    @{ Name = 'web vitest'; Args = @('--prefix', $web, 'test') },
    @{ Name = 'web build'; Args = @('--prefix', $web, 'run', 'build') }
  )
  foreach ($wc in $webChecks) {
    $wout = & npm @($wc.Args) 2>&1
    $wrc = $LASTEXITCODE
    if ($wrc -eq 0) {
      $passed++
      Write-Host "[PASS] $($wc.Name)"
      $rows += "- PASS: $($wc.Name)"
    } else {
      $failed++
      Write-Host "[FAIL] $($wc.Name) (exit $wrc)"
      Write-Host ($wout | Out-String)
      $rows += "- FAIL: $($wc.Name) (exit $wrc)"
    }
  }
}

$ts = Get-Date -Format 'yyyy-MM-dd HH:mm:ss'
$branch = (git -C $repo rev-parse --abbrev-ref HEAD 2>$null)
if (-not $branch) { $branch = 'uninitialized' }
$entry = "`n## Test Run $ts (branch: $branch)`nPassed: $passed | Failed: $failed`n" + ($rows -join "`n") + "`n"
Add-Content -Path $logFile -Value $entry -Encoding utf8

Write-Host "TOTAL: Passed=$passed Failed=$failed"
if ($failed -gt 0) { exit 1 }
exit 0

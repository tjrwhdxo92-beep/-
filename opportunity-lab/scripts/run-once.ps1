# 4단계 조사 1회 실행
# 사용: powershell -ExecutionPolicy Bypass -File scripts\run-once.ps1 [-DryRun]
# 결과: runs\<날짜_시각>\REPORT.md, CHATGPT_SUMMARY.md
param([switch]$DryRun)
$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$root = Split-Path -Parent $PSScriptRoot

$py = $null
foreach ($c in @("py", "python", "python3")) {
    if (Get-Command $c -ErrorAction SilentlyContinue) { $py = $c; break }
}
if (-not $py) {
    Write-Host "Python이 없습니다. 'winget install Python.Python.3.12' 로 설치한 뒤 다시 실행하세요." -ForegroundColor Red
    exit 1
}
$argsList = @("$root\scripts\lab.py", "run")
if ($DryRun) { $argsList += "--dry-run" }
if ($py -eq "py") { $argsList = @("-3") + $argsList }

Push-Location $root
try {
    & $py @argsList
    $code = $LASTEXITCODE
} finally {
    Pop-Location
}
$latest = Get-Content "$root\runs\LATEST.txt" -ErrorAction SilentlyContinue
if ($latest) { Write-Host "`n최신 보고서: $root\runs\$latest\REPORT.md" }
exit $code

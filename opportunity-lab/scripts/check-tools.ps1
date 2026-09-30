# 도구 설치·버전·로그인·비대화형 지원 확인 (비밀번호/토큰은 출력하지 않음)
# 사용: powershell -ExecutionPolicy Bypass -File scripts\check-tools.ps1 [-Probe]
param([switch]$Probe)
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
$argsList = @("$root\scripts\lab.py", "check")
if ($Probe) { $argsList += "--probe" }
if ($py -eq "py") { $argsList = @("-3") + $argsList }
& $py @argsList

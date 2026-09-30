# (아직 실행하지 않음) 매일 자동 실행을 Windows 작업 스케줄러에 등록하는 스크립트
# 먼저 run-once.ps1 수동 실행이 4단계 모두 success 인지 확인한 뒤에 사용하세요.
# 사용: powershell -ExecutionPolicy Bypass -File scripts\register-daily-task.ps1 -Time "07:30"
# 해제: Unregister-ScheduledTask -TaskName "OpportunityLabDaily" -Confirm:$false
param([string]$Time = "07:30")
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$action = New-ScheduledTaskAction -Execute "powershell.exe" `
    -Argument "-NoProfile -ExecutionPolicy Bypass -File `"$root\scripts\run-once.ps1`"" `
    -WorkingDirectory $root
$trigger = New-ScheduledTaskTrigger -Daily -At $Time
# 로그인한 사용자 권한으로 실행: CLI 로그인 정보(키링/사용자 폴더)를 그대로 쓰기 위함
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Hours 2)
Register-ScheduledTask -TaskName "OpportunityLabDaily" -Action $action -Trigger $trigger `
    -Settings $settings -Description "매일 수익 기회 조사 (Codex → Claude → Antigravity → Codex)" | Out-Null
Write-Host "등록 완료: 매일 $Time 실행. PC가 켜져 있고 사용자가 로그인해 있어야 합니다."

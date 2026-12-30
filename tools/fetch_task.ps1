# Lets Windows run fetch_vault.py once a day by itself, unseen: 45 seconds after you log in or unlock this PC, when there is internet.
#   powershell -ExecutionPolicy Bypass -File tools\fetch_task.ps1             add it (or renew it)
#   powershell -ExecutionPolicy Bypass -File tools\fetch_task.ps1 -Remove     take it away
param([switch]$Remove)
$ErrorActionPreference = "Stop"; $name = "ClipChannelDailyVaultFetch"
if ($Remove) { Unregister-ScheduledTask -TaskName $name -Confirm:$false; "Removed: $name"; exit 0 }
$root = Split-Path -Parent $PSScriptRoot; $python = Join-Path $root ".venv\Scripts\pythonw.exe"      # pythonw has no window
if (-not (Test-Path $python)) { throw "Not found: $python" }
$me = "$env:USERDOMAIN\$env:USERNAME"
$action = New-ScheduledTaskAction -Execute $python -Argument "-X utf8 fetch_vault.py --yes" -WorkingDirectory $root
$logon = New-ScheduledTaskTrigger -AtLogOn -User $me; $logon.Delay = "PT45S"
$class = Get-CimClass -Namespace Root/Microsoft/Windows/TaskScheduler -ClassName MSFT_TaskSessionStateChangeTrigger
$unlock = New-CimInstance -CimClass $class -ClientOnly -Property @{ StateChange = [uint32]8; UserId = $me; Delay = "PT45S"; Enabled = $true }      # 8 = unlocked
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -RunOnlyIfNetworkAvailable -Hidden -MultipleInstances IgnoreNew -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Hours 4) -Priority 7
$who = New-ScheduledTaskPrincipal -UserId $me -LogonType Interactive -RunLevel Limited
Register-ScheduledTask -TaskName $name -Action $action -Trigger $logon, $unlock -Settings $settings -Principal $who -Description "Fetches the day's footage for the clip channels into the private vault." -Force | Out-Null
"Added: $name"

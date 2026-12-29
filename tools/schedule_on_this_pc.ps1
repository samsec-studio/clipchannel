# Adds (or with -Remove takes away) three daily runs of auto_ranker.py on this PC.
param([switch]$Remove)
$root = Split-Path -Parent $PSScriptRoot
$python = Join-Path $root ".venv\Scripts\pythonw.exe"
foreach ($t in "09:00", "14:00", "18:00") {
    $name = "ClipChannel " + $t.Replace(":", "")
    if ($Remove) { Unregister-ScheduledTask -TaskName $name -Confirm:$false -ErrorAction SilentlyContinue; continue }
    $what = "auto_ranker.py --niche rotate"
    if (Test-Path (Join-Path $root "credentials\token.json")) { $what += " --auto-schedule" }
    $action = New-ScheduledTaskAction -Execute $python -Argument $what -WorkingDirectory $root
    $trigger = New-ScheduledTaskTrigger -Daily -At $t
    $settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours 2)
    Register-ScheduledTask -TaskName $name -Action $action -Trigger $trigger -Settings $settings -Force | Out-Null
}
if ($Remove) { "Removed." } else { "Done. Videos will appear in the output folder every day." }

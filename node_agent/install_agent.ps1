param(
    [string]$Controller = "http://127.0.0.1:8000",
    [string]$Token = "",
    [int]$Interval = 10
)

$ErrorActionPreference = "Stop"
$AgentDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Write-Host "Installing RIO Node Agent dependencies from $AgentDir..."
pip install -r (Join-Path $AgentDir "requirements.txt")

$ScriptPath = Join-Path $AgentDir "rio_agent.py"
if ($Token -ne "") {
    $CmdArgs = "`"$ScriptPath`" --controller `"$Controller`" --token `"$Token`" --interval $Interval"
} else {
    $CmdArgs = "`"$ScriptPath`" --controller `"$Controller`" --register --interval $Interval"
}

$PythonExe = (Get-Command python).Source
$Action = New-ScheduledTaskAction -Execute $PythonExe -Argument $CmdArgs -WorkingDirectory $AgentDir
$Trigger = New-ScheduledTaskTrigger -AtLogOn
$Settings = New-ScheduledTaskSettingsSet -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)

Register-ScheduledTask -TaskName "RIO-Node-Agent" -Action $Action -Trigger $Trigger -Settings $Settings -Description "RIO Distributed Infrastructure Telemetry Agent" -Force | Out-Null
Write-Host "Installed Scheduled Task 'RIO-Node-Agent'. Run: python `"$ScriptPath`" --diagnose"

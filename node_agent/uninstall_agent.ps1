$ErrorActionPreference = "SilentlyContinue"
Unregister-ScheduledTask -TaskName "RIO-Node-Agent" -Confirm:$false
$AgentDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Remove-Item (Join-Path $AgentDir ".rio_node.json") -Force
Remove-Item (Join-Path $AgentDir ".rio_offline_buffer.jsonl") -Force
Write-Host "Uninstalled RIO Node Agent scheduled task and local credentials/buffer."

$ErrorActionPreference = "SilentlyContinue"
Write-Host "Stopping RIO Backend (port 8888) and Frontend (port 3000) without affecting unrelated containers..."
Get-NetTCPConnection -LocalPort 8888,3000 -State Listen | ForEach-Object {
    $procId = $_.OwningProcess
    if ($procId -and $procId -gt 4) {
        $proc = Get-Process -Id $procId
        if ($proc.ProcessName -in @("python", "python3", "node")) {
            Write-Host "Stopping $($proc.ProcessName) (PID $procId)..."
            Stop-Process -Id $procId -Force
        }
    }
}
Write-Host "Done. Unrelated containers such as bulk_certificate_api on port 8000 were untouched."

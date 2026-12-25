$ErrorActionPreference = "Stop"
Write-Host "=== RIO Windows Environment Setup ==="
pip install -r requirements.txt
if (Test-Path "frontend\package.json") {
    Push-Location frontend
    npm install
    Pop-Location
}
if (-not (Test-Path ".env") -and (Test-Path ".env.example")) {
    Copy-Item ".env.example" ".env"
    Write-Host "Created .env from .env.example"
}
python scripts\validate_config.py
Write-Host "Setup complete. Launch backend: python -m uvicorn backend.main:app --host 0.0.0.0 --port 8888"
Write-Host "Launch frontend: npm --prefix frontend run dev"

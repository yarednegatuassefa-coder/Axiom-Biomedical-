$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

Write-Host ""
Write-Host "AXIOM BIOMEDICAL - LOCAL RESEARCH WORKBENCH" -ForegroundColor Cyan
Write-Host "Checking Python installation..." -ForegroundColor DarkCyan

python --version
if ($LASTEXITCODE -ne 0) {
    throw "Python 3.12 or newer is required. Install Python and enable the PATH option."
}

Write-Host "Installing Axiom in editable mode..." -ForegroundColor DarkCyan
python -m pip install -e .
if ($LASTEXITCODE -ne 0) {
    throw "Axiom installation failed. Review the pip output above."
}

Write-Host ""
Write-Host "Workbench URL: http://127.0.0.1:8765" -ForegroundColor Green
Write-Host "This service is local to this computer. Press Ctrl+C to stop it." -ForegroundColor Yellow
Write-Host ""

python -m axiom.webapp

# Starts the backend (http://localhost:8000) and frontend (http://localhost:3000)
# in two new PowerShell windows. Run from the project root:  .\dev.ps1
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$py = Join-Path $root "backend\.venv\Scripts\python.exe"
if (-not (Test-Path $py)) { Write-Error "Backend venv missing. See README 'Setup'."; exit 1 }
if (-not (Test-Path (Join-Path $root "frontend\node_modules"))) { Write-Error "Run 'npm install' in frontend first."; exit 1 }
Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$root\backend'; & '$py' -m uvicorn app.main:app --reload --port 8000"
Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$root\frontend'; npm run dev"
Write-Host "Backend:  http://localhost:8000/api/docs"
Write-Host "Frontend: http://localhost:3000"

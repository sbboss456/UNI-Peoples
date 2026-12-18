# Start Backend (FastAPI) and Frontend (Next.js) in parallel windows
$root = Split-Path -Parent $MyInvocation.MyCommand.Path

Write-Host "Starting Backend API on http://127.0.0.1:8000 ..." -ForegroundColor Cyan
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$root\backend'; .\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000 --reload"

Write-Host "Starting Frontend Dashboard on http://localhost:3000 ..." -ForegroundColor Green
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$root\frontend'; npm run dev"

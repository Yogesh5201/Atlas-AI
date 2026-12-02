@echo off
echo Starting Atlas AI locally...

echo Starting Backend...
start cmd /k "call backend\venv\Scripts\activate && uvicorn backend.main:app --host 0.0.0.0 --port 8000"

echo Starting Frontend...
start cmd /k "cd frontend && npm run dev"

echo Atlas AI is running! 
echo Backend API: http://localhost:8000
echo Frontend UI: http://localhost:5173
echo.
echo You can close these terminal windows to stop the servers.
pause

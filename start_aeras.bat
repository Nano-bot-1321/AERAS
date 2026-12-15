@echo off
title AERAS - Adaptive Emergency Resource Allocation System
cd /d "%~dp0"

echo ============================================================
echo    AERAS - Emergency Resource Allocation System Launcher
echo ============================================================
echo.
echo Launching Full Stack (FastAPI Backend + Streamlit Dashboard)...
echo.

if exist ".venv\Scripts\python.exe" (
    start "AERAS FastAPI Backend" cmd /k ".venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000"
    start "AERAS Streamlit Dashboard" cmd /k ".venv\Scripts\python.exe -m streamlit run frontend\dashboard.py --server.port 8501"
) else (
    start "AERAS FastAPI Backend" cmd /k "python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000"
    start "AERAS Streamlit Dashboard" cmd /k "python -m streamlit run frontend\dashboard.py --server.port 8501"
)

echo.
echo Services launched!
echo - Streamlit Dashboard: http://localhost:8501
echo - FastAPI Backend:     http://127.0.0.1:8000
echo - Swagger Docs:         http://127.0.0.1:8000/docs
echo.
pause

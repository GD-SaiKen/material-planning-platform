@echo off
chcp 65001 >nul 2>&1
cd /d "%~dp0"

echo ============================================
echo   Qian Zhi Cheng Prototype
echo   Starting on http://localhost:8000
echo ============================================

python -c "import webbrowser;webbrowser.open('http://localhost:8000')" 2>nul
python -m uvicorn src.qianzhicheng.web.app:app --host 127.0.0.1 --port 8000
pause

@echo off
chcp 65001 >nul 2>&1
cd /d "%~dp0"

if not exist "inbox" mkdir "inbox"
if not exist "output" mkdir "output"

echo ============================================
echo   日考核自动聚合工具
echo ============================================
echo   1. 把当天最新四份文件放进 inbox 文件夹（也可在网页「数据源」页上传）：
echo      - 中宇产能表*.xlsx
echo      - MES 改版（文件名随机，按内容自动识别，无需改名）
echo      - 齐套涂印V2*.xlsx
echo      - QLBG按人员RENA*.xlsx（可选，没有时齐料按订单明细原样）
echo   2. 浏览器里选数据日期 -> 聚合 -> 导出
echo   3. 生成的副本在 output 文件夹（中宇产能表+次日日期）
echo ============================================

python -c "import webbrowser;webbrowser.open('http://127.0.0.1:8760')" 2>nul
python -m uvicorn server.main:app --host 127.0.0.1 --port 8760
pause

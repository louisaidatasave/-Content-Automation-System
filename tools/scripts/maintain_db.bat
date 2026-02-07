@echo off
REM ========================================
REM YTAUTO V2 - 資料庫維護工具
REM ========================================
chcp 65001 >nul
setlocal enabledelayedexpansion

echo.
echo ========================================
echo   YTAUTO V2 資料庫維護工具
echo ========================================
echo.

set "PROJECT_ROOT=%~dp0..\.."
set "VENV_PYTHON=%PROJECT_ROOT%\.venv\Scripts\python.exe"
set "DB_FILE=%PROJECT_ROOT%\data\ytauto.db"

REM 檢查資料庫是否存在
if not exist "%DB_FILE%" (
    echo [✗] 資料庫檔案不存在: %DB_FILE%
    goto :end
)

REM 檢查 Python 虛擬環境
if not exist "%VENV_PYTHON%" (
    echo [✗] Python 虛擬環境不存在
    echo [i] 請先執行 setup_env.bat
    goto :end
)

echo [i] 資料庫路徑: %DB_FILE%
echo.

REM 顯示資料庫資訊
echo [1/4] 資料庫資訊
for %%A in ("%DB_FILE%") do (
    set "size=%%~zA"
    set /a "size_mb=!size! / 1048576"
    echo [i] 檔案大小: !size_mb! MB
    echo [i] 修改時間: %%~tA
)
echo.

REM 執行 VACUUM（壓縮資料庫）
echo [2/4] 執行 VACUUM（壓縮資料庫）...
"%VENV_PYTHON%" -c "import sqlite3; conn = sqlite3.connect(r'%DB_FILE%'); conn.execute('VACUUM'); conn.close(); print('[✓] VACUUM 完成')"
echo.

REM 執行 ANALYZE（更新統計資訊）
echo [3/4] 執行 ANALYZE（更新統計資訊）...
"%VENV_PYTHON%" -c "import sqlite3; conn = sqlite3.connect(r'%DB_FILE%'); conn.execute('ANALYZE'); conn.close(); print('[✓] ANALYZE 完成')"
echo.

REM 執行 REINDEX（重建索引）
echo [4/4] 執行 REINDEX（重建索引）...
"%VENV_PYTHON%" -c "import sqlite3; conn = sqlite3.connect(r'%DB_FILE%'); conn.execute('REINDEX'); conn.close(); print('[✓] REINDEX 完成')"
echo.

REM 顯示維護後的資訊
echo ========================================
echo   維護完成！
echo ========================================
for %%A in ("%DB_FILE%") do (
    set "size=%%~zA"
    set /a "size_mb=!size! / 1048576"
    echo [i] 維護後大小: !size_mb! MB
)

:end
echo.
pause

@echo off
REM ========================================
REM YTAUTO V2 - 初始化開發環境
REM ========================================
chcp 65001 >nul
setlocal enabledelayedexpansion

echo.
echo ========================================
echo   YTAUTO V2 環境初始化工具
echo ========================================
echo.

set "PROJECT_ROOT=%~dp0..\.."
cd /d "%PROJECT_ROOT%"

REM 檢查 Python
echo [1/7] 檢查 Python...
python --version >nul 2>&1
if errorlevel 1 (
    echo [✗] Python 未安裝或不在 PATH 中
    echo [i] 請安裝 Python 3.12+ 並加入 PATH
    goto :end
) else (
    python --version
    echo [✓] Python 已安裝
)
echo.

REM 建立虛擬環境
echo [2/7] 建立虛擬環境...
if exist ".venv" (
    echo [i] 虛擬環境已存在，跳過建立
) else (
    python -m venv .venv
    if exist ".venv" (
        echo [✓] 虛擬環境建立完成
    ) else (
        echo [✗] 虛擬環境建立失敗
        goto :end
    )
)
echo.

REM 升級 pip
echo [3/7] 升級 pip...
.venv\Scripts\python.exe -m pip install --upgrade pip
echo.

REM 安裝依賴
echo [4/7] 安裝 Python 依賴...
.venv\Scripts\python.exe -m pip install -r requirements.txt
echo.

REM 建立必要目錄
echo [5/7] 建立必要目錄...
if not exist "data" mkdir data
if not exist "data\backups" mkdir data\backups
if not exist "logs" mkdir logs
if not exist "logs\network" mkdir logs\network
if not exist "logs\error" mkdir logs\error
if not exist "downloads" mkdir downloads
if not exist "downloads\.temp" mkdir downloads\.temp
if not exist "reports" mkdir reports
if not exist "reports\execution" mkdir reports\execution
if not exist "reports\sync" mkdir reports\sync
if not exist ".watch" mkdir .watch
if not exist ".watch\processed" mkdir .watch\processed
if not exist ".watch\error" mkdir .watch\error
echo [✓] 目錄結構建立完成
echo.

REM 建立監控文件
echo [6/7] 建立監控文件...
if not exist ".watch\vip.txt" (
    echo # VIP 優先任務 > .watch\vip.txt
    echo # 每行一個 YouTube 連結 >> .watch\vip.txt
)
if not exist ".watch\normal.txt" (
    echo # 普通任務 > .watch\normal.txt
    echo # 每行一個 YouTube 連結 >> .watch\normal.txt
)
if not exist ".watch\playlist.txt" (
    echo # 播放清單任務 > .watch\playlist.txt
    echo # 每行一個播放清單連結 >> .watch\playlist.txt
)
echo [✓] 監控文件建立完成
echo.

REM 初始化資料庫
echo [7/7] 初始化資料庫...
if exist "data\ytauto.db" (
    echo [i] 資料庫已存在，跳過初始化
) else (
    .venv\Scripts\python.exe src\main.py --init-db
    if exist "data\ytauto.db" (
        echo [✓] 資料庫初始化完成
    ) else (
        echo [i] 資料庫將在首次運行時自動建立
    )
)
echo.

echo ========================================
echo   環境初始化完成！
echo ========================================
echo.
echo [i] 下一步：
echo     1. 編輯 config/ 目錄下的配置文件
echo     2. 執行 python src\main.py 啟動系統
echo.

:end
pause

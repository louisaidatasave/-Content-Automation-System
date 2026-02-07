@echo off
REM ========================================
REM YTAUTO V2 - 資料庫備份工具
REM ========================================
chcp 65001 >nul
setlocal enabledelayedexpansion

echo.
echo ========================================
echo   YTAUTO V2 資料庫備份工具
echo ========================================
echo.

set "PROJECT_ROOT=%~dp0..\.."
set "DATA_DIR=%PROJECT_ROOT%\data"
set "BACKUP_DIR=%PROJECT_ROOT%\data\backups"
set "DB_FILE=%DATA_DIR%\ytauto.db"

REM 建立備份目錄
if not exist "%BACKUP_DIR%" mkdir "%BACKUP_DIR%"

REM 檢查資料庫是否存在
if not exist "%DB_FILE%" (
    echo [✗] 資料庫檔案不存在: %DB_FILE%
    goto :end
)

REM 生成備份檔名（時間戳記）
for /f "tokens=2 delims==" %%I in ('wmic os get localdatetime /value') do set datetime=%%I
set "TIMESTAMP=%datetime:~0,8%_%datetime:~8,6%"
set "BACKUP_FILE=%BACKUP_DIR%\ytauto_backup_%TIMESTAMP%.db"

echo [i] 正在備份資料庫...
echo [i] 來源: %DB_FILE%
echo [i] 目標: %BACKUP_FILE%
echo.

REM 複製資料庫
copy "%DB_FILE%" "%BACKUP_FILE%" >nul

if exist "%BACKUP_FILE%" (
    echo [✓] 備份完成！
    echo.
    
    REM 顯示檔案大小
    for %%A in ("%BACKUP_FILE%") do (
        set "size=%%~zA"
        set /a "size_mb=!size! / 1048576"
        echo [i] 備份大小: !size_mb! MB
    )
    
    REM 清理舊備份（保留最近 10 個）
    echo.
    echo [i] 清理舊備份（保留最近 10 個）...
    
    set "count=0"
    for /f "skip=10 delims=" %%F in ('dir /b /o-d "%BACKUP_DIR%\ytauto_backup_*.db" 2^>nul') do (
        del "%BACKUP_DIR%\%%F" >nul 2>&1
        set /a count+=1
    )
    
    if !count! gtr 0 (
        echo [✓] 已刪除 !count! 個舊備份
    ) else (
        echo [i] 無需清理
    )
) else (
    echo [✗] 備份失敗！
)

:end
echo.
echo ========================================
pause

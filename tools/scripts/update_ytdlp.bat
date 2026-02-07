@echo off
REM ========================================
REM YTAUTO V2 - 更新 yt-dlp 到 nightly 版本
REM ========================================
chcp 65001 >nul
setlocal enabledelayedexpansion

echo.
echo ========================================
echo   更新 yt-dlp 到 Nightly 版本
echo ========================================
echo.

set "BIN_DIR=%~dp0..\bin"
cd /d "%BIN_DIR%"

echo [i] 當前版本：
if exist "yt-dlp.exe" (
    yt-dlp.exe --version
) else (
    echo [✗] yt-dlp 未安裝
    goto :end
)

echo.
echo [i] 正在下載 nightly 版本...
powershell -Command "Invoke-WebRequest -Uri 'https://github.com/yt-dlp/yt-dlp-nightly-builds/releases/latest/download/yt-dlp.exe' -OutFile 'yt-dlp.exe.new'"

if exist "yt-dlp.exe.new" (
    echo [✓] 下載完成，正在替換...
    move /y "yt-dlp.exe.new" "yt-dlp.exe" >nul
    echo.
    echo [i] 新版本：
    yt-dlp.exe --version
    echo.
    echo [✓] 更新完成！
) else (
    echo [✗] 下載失敗
)

:end
echo.
pause

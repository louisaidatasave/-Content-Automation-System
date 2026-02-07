@echo off
REM ========================================
REM YTAUTO V2 - 更新所有外部工具
REM ========================================
chcp 65001 >nul
setlocal enabledelayedexpansion

echo.
echo ========================================
echo   YTAUTO V2 工具更新程式
echo ========================================
echo.

set "BIN_DIR=%~dp0..\bin"
cd /d "%BIN_DIR%"

echo [1/4] 更新 yt-dlp...
powershell -Command "Invoke-WebRequest -Uri 'https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp.exe' -OutFile 'yt-dlp.exe.new'"
if exist "yt-dlp.exe.new" (
    move /y "yt-dlp.exe.new" "yt-dlp.exe" >nul
    echo [✓] yt-dlp 更新完成
) else (
    echo [✗] yt-dlp 更新失敗
)

echo.
echo [2/4] 更新 mihomo (Clash.Meta)...
powershell -Command "Invoke-WebRequest -Uri 'https://github.com/MetaCubeX/mihomo/releases/latest/download/mihomo-windows-amd64.exe' -OutFile 'mihomo.exe.new'"
if exist "mihomo.exe.new" (
    move /y "mihomo.exe.new" "mihomo.exe" >nul
    echo [✓] mihomo 更新完成
) else (
    echo [✗] mihomo 更新失敗
)

echo.
echo [3/4] 檢查 ffmpeg 版本...
if exist "ffmpeg.exe" (
    ffmpeg.exe -version | findstr "ffmpeg version"
    echo [i] ffmpeg 需手動更新，請至 https://github.com/BtbN/FFmpeg-Builds/releases
) else (
    echo [✗] ffmpeg 未安裝
)

echo.
echo [4/4] 檢查 atomicparsley 版本...
if exist "atomicparsley.exe" (
    atomicparsley.exe --version
    echo [✓] atomicparsley 已安裝
) else (
    echo [i] atomicparsley 未安裝（可選工具）
)

echo.
echo ========================================
echo   更新完成！
echo ========================================
echo.
pause

# -*- coding: utf-8 -*-
"""
快速診斷：確認是否被限流
"""

import sys
import os
from pathlib import Path

project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

import subprocess
import json
import requests


print("=" * 80)
print(" 快速限流診斷")
print("=" * 80)

# TEST 1: 實際下載測試
print("\n[TEST 1] 實際下載一個短視頻...")
print("視頻: jNQXAC9IVRw (Me at the zoo, 19秒)\n")

ytdlp_path = "tools/bin/yt-dlp.exe"
proxy_url = "http://127.0.0.1:7890"
url = "https://www.youtube.com/watch?v=jNQXAC9IVRw"

output_dir = Path("debug/test_downloads")
output_dir.mkdir(exist_ok=True, parents=True)

cmd = [
    ytdlp_path,
    "--proxy",
    proxy_url,
    "--format",
    "worst",
    "--output",
    str(output_dir / "test.%(ext)s"),
    "--no-playlist",
    url,
]

print("執行命令...")
print(f"代理: {proxy_url}\n")

result = subprocess.run(
    cmd, capture_output=True, text=True, timeout=60, encoding="utf-8", errors="replace"
)

# 分析結果
stdout = result.stdout
stderr = result.stderr
combined = stdout + "\n" + stderr

print("=" * 80)
print(" 結果分析")
print("=" * 80)

# 檢查是否成功
if result.returncode == 0:
    downloaded_files = list(output_dir.glob("test.*"))
    if downloaded_files:
        file_size = downloaded_files[0].stat().st_size
        print(f"\n[OK] 下載成功！")
        print(f"文件: {downloaded_files[0].name}")
        print(f"大小: {file_size / 1024:.1f} KB")
        print(f"\n結論: 當前沒有被限流，下載功能正常")

        # 清理
        downloaded_files[0].unlink()
    else:
        print(f"\n[WARNING] 返回成功但找不到文件")
        print(f"可能的問題: 文件路徑或命名問題")
else:
    print(f"\n[FAIL] 下載失敗 (exit code: {result.returncode})")

    # 詳細分析錯誤
    print(f"\n錯誤輸出:")
    print("-" * 80)
    print(stderr[:1500])
    print("-" * 80)

    # 檢查特定錯誤
    if "429" in combined or "Too Many Requests" in combined:
        print(f"\n[!!!] 100% 確定: 被 YouTube 限流 (HTTP 429)")
        print(f"原因: YouTube 檢測到請求頻率過高")
        print(f"證據: 'HTTP Error 429: Too Many Requests'")

    elif "403" in combined and "Forbidden" in combined:
        if "fragment" in combined.lower():
            print(f"\n[!!!] 99% 確定: 被 YouTube 限流 (Fragment 403)")
            print(f"原因: 下載 video fragment 時被拒絕")
            print(f"證據: 'HTTP Error 403: Forbidden' (fragment level)")
        else:
            print(f"\n[!!!] 95% 確定: 訪問被 YouTube 拒絕 (HTTP 403)")
            print(f"原因: IP 或節點被識別/封鎖")
            print(f"證據: 'HTTP Error 403: Forbidden'")

    elif "Sign in to confirm" in combined or "bot" in combined.lower():
        print(f"\n[!!] 90% 確定: 被 YouTube 識別為機器人")
        print(f"原因: 需要登入驗證")
        print(f"建議: 需要有效的 cookies")

    else:
        print(f"\n[?] 其他錯誤")
        print(f"需要人工分析錯誤訊息")

# TEST 2: 檢查當前節點
print(f"\n\n=" * 40)
print(" 當前代理節點信息")
print("=" * 80)

try:
    resp = requests.get("http://127.0.0.1:9090/proxies/PROXY", timeout=5)
    if resp.status_code == 200:
        data = resp.json()
        current = data.get("now", "Unknown")
        print(f"\n當前節點: {current}")

        # 獲取節點類型信息
        if "JP" in current:
            print(f"地區: 日本")
        elif "US" in current:
            print(f"地區: 美國")
        elif "HK" in current:
            print(f"地區: 香港")
        elif "CA" in current:
            print(f"地區: 加拿大")

        if "家宽" in current or "家寬" in current:
            print(f"類型: 住宅 IP (較安全)")
        elif "机房" in current or "機房" in current:
            print(f"類型: 數據中心 IP (容易被識別)")
except:
    print(f"\n無法獲取節點信息")

# 總結
print(f"\n\n=" * 40)
print(" 診斷總結")
print("=" * 80)
print(f"\n如果看到 HTTP 429 或 HTTP 403 (fragment):")
print(f"  → 100% 確定被限流")
print(f"  → 需要切換節點並修復錯誤處理邏輯")
print(f"\n如果下載成功:")
print(f"  → 當前節點正常")
print(f"  → 之前的問題可能已通過切換節點解決")
print(f"\n=" * 80)

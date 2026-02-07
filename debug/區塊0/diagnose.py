# -*- coding: utf-8 -*-
"""
診斷工具：分析為何即使有 VPN 仍然下載失敗
"""

import sys
import os
from pathlib import Path

# 添加項目根目錄到 sys.path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))
sys.path.insert(0, str(project_root / "src"))

import sqlite3
import subprocess
import json
import re
import requests


def print_header(title):
    print(f"\n{'=' * 80}")
    print(f" {title}")
    print(f"{'=' * 80}\n")


def test_1_proxy():
    """測試 1: 代理連接"""
    print_header("TEST 1: 代理連接測試")

    proxy_url = "http://127.0.0.1:7890"
    results = {}

    try:
        # 測試代理響應
        print(f"[1.1] 測試代理響應: {proxy_url}")
        resp = requests.get(proxy_url, timeout=5)
        print(f"      結果: OK (HTTP {resp.status_code})")
        results["proxy_response"] = True
    except Exception as e:
        print(f"      結果: FAIL - {e}")
        results["proxy_response"] = False

    try:
        # 測試通過代理訪問 YouTube
        print(f"\n[1.2] 測試通過代理訪問 YouTube")
        proxies = {"http": proxy_url, "https": proxy_url}
        resp = requests.get("https://www.youtube.com", proxies=proxies, timeout=10)
        print(f"      結果: OK (HTTP {resp.status_code})")
        results["youtube_access"] = True
    except Exception as e:
        print(f"      結果: FAIL - {e}")
        results["youtube_access"] = False

    return results


def test_2_clash():
    """測試 2: Clash 狀態"""
    print_header("TEST 2: Clash 狀態檢查")

    results = {}

    try:
        print("[2.1] 連接 Clash API")
        resp = requests.get("http://127.0.0.1:9090/proxies", timeout=5)

        if resp.status_code == 200:
            data = resp.json()
            proxy_group = data.get("proxies", {}).get("PROXY", {})
            current_node = proxy_group.get("now", "Unknown")
            all_nodes = proxy_group.get("all", [])

            print(f"      結果: OK")
            print(f"      當前節點: {current_node}")
            print(f"      可用節點: {len(all_nodes)} 個")

            results["clash_running"] = True
            results["current_node"] = current_node
            results["node_count"] = len(all_nodes)
        else:
            print(f"      結果: FAIL (HTTP {resp.status_code})")
            results["clash_running"] = False

    except Exception as e:
        print(f"      結果: FAIL - {e}")
        results["clash_running"] = False

    return results


def test_3_ytdlp():
    """測試 3: yt-dlp 功能"""
    print_header("TEST 3: yt-dlp 功能測試")

    test_video = "jNQXAC9IVRw"  # YouTube "Me at the zoo"
    test_url = f"https://www.youtube.com/watch?v={test_video}"

    print(f"[3.1] 測試 yt-dlp 獲取視頻信息")
    print(f"      視頻: {test_url}")

    ytdlp_path = "tools/bin/yt-dlp.exe"
    proxy_url = "http://127.0.0.1:7890"

    cmd = [ytdlp_path, "--proxy", proxy_url, "--dump-json", "--no-warnings", test_url]

    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=30,
            encoding="utf-8",
            errors="replace",
        )

        if result.returncode == 0:
            try:
                video_info = json.loads(result.stdout)
                print(f"      結果: OK")
                print(f"      標題: {video_info.get('title', 'N/A')}")
                print(f"      時長: {video_info.get('duration', 'N/A')} 秒")
                return {"ytdlp_works": True}
            except:
                print(f"      結果: OK (但輸出格式異常)")
                return {"ytdlp_works": True}
        else:
            print(f"      結果: FAIL (exit code {result.returncode})")
            stderr = result.stderr

            # 檢查錯誤類型
            if "429" in stderr or "Too Many Requests" in stderr:
                print(f"      錯誤類型: HTTP 429 (Too Many Requests)")
                return {"ytdlp_works": False, "error_type": "429"}
            elif "403" in stderr or "Forbidden" in stderr:
                print(f"      錯誤類型: HTTP 403 (Forbidden)")
                return {"ytdlp_works": False, "error_type": "403"}
            else:
                print(f"      錯誤: {stderr[:200]}")
                return {"ytdlp_works": False, "error_type": "unknown"}

    except subprocess.TimeoutExpired:
        print(f"      結果: FAIL (timeout)")
        return {"ytdlp_works": False, "error_type": "timeout"}
    except Exception as e:
        print(f"      結果: FAIL - {e}")
        return {"ytdlp_works": False, "error_type": str(e)}


def test_4_logs():
    """測試 4: 日誌分析"""
    print_header("TEST 4: 日誌分析")

    log_dir = Path("logs/system")
    log_files = sorted(
        log_dir.glob("system_*.log"), key=lambda x: x.stat().st_mtime, reverse=True
    )

    if not log_files:
        print("FAIL: 找不到日誌文件")
        return {}

    latest_log = log_files[0]
    print(f"[4.1] 分析日誌: {latest_log.name}")

    try:
        with open(latest_log, "r", encoding="utf-8", errors="replace") as f:
            log_content = f.read()
    except Exception as e:
        print(f"      FAIL: 無法讀取日誌 - {e}")
        return {}

    # 統計錯誤
    errors_429 = len(re.findall(r"HTTP Error 429", log_content, re.IGNORECASE))
    errors_403 = len(re.findall(r"HTTP Error 403", log_content, re.IGNORECASE))
    node_switches = len(
        re.findall(r"Triggering node switch|Proxy switched", log_content, re.IGNORECASE)
    )
    downloads_completed = len(
        re.findall(r"Download completed", log_content, re.IGNORECASE)
    )

    print(f"\n      統計結果:")
    print(f"      - HTTP 429 錯誤: {errors_429}")
    print(f"      - HTTP 403 錯誤: {errors_403}")
    print(f"      - 節點切換次數: {node_switches}")
    print(f"      - 下載完成數: {downloads_completed}")

    # 關鍵發現
    if (errors_429 > 0 or errors_403 > 0) and node_switches == 0:
        print(
            f"\n      [!!!] 關鍵問題: 發現 {errors_429 + errors_403} 個限流錯誤，但沒有觸發節點切換！"
        )
        return {"has_errors": True, "has_switches": False, "problem_found": True}
    else:
        return {
            "has_errors": errors_429 + errors_403 > 0,
            "has_switches": node_switches > 0,
        }


def test_5_error_handler():
    """測試 5: 錯誤處理邏輯"""
    print_header("TEST 5: 錯誤處理邏輯檢查")

    try:
        from modules.downloader.error_handler import ErrorHandler, ErrorType

        config = {"download": {"retries": 5, "rate_control": {}}}

        handler = ErrorHandler(config, None, on_network_error=None)

        print("[5.1] 測試錯誤分類邏輯\n")

        test_cases = [
            ("HTTP 429", "HTTP Error 429: Too Many Requests"),
            ("HTTP 403 (fragment)", "[download] Got error: HTTP Error 403: Forbidden"),
            ("HTTP 403 (webpage)", "Unable to download webpage: HTTP Error 403"),
            ("Network", "unable to connect"),
            ("Timeout", "timed out"),
        ]

        problems = []

        for name, error_msg in test_cases:
            error_type = handler.classify_error(error_msg)
            triggers_switch = error_type in [ErrorType.NETWORK, ErrorType.TIMEOUT]

            print(
                f"      {name:25} => {error_type.value:20} | 觸發切換: {'YES' if triggers_switch else 'NO'}"
            )

            # 檢測問題
            if name == "HTTP 429" and not triggers_switch:
                problems.append("HTTP 429 不觸發節點切換")
            if "403" in name and not triggers_switch:
                problems.append(f"{name} 不觸發節點切換")

        if problems:
            print(f"\n      [!!!] 發現問題:")
            for p in problems:
                print(f"            - {p}")
            return {"has_problem": True, "problems": problems}
        else:
            print(f"\n      OK: 錯誤處理邏輯正常")
            return {"has_problem": False}

    except Exception as e:
        print(f"      FAIL: {e}")
        import traceback

        print(traceback.format_exc())
        return {"has_problem": True, "error": str(e)}


def test_6_database():
    """測試 6: 資料庫狀態"""
    print_header("TEST 6: 資料庫狀態檢查")

    try:
        conn = sqlite3.connect("data/ytauto.db")
        cur = conn.cursor()

        # 檢查隊列狀態
        print("[6.1] 下載隊列狀態")
        cur.execute("SELECT status, COUNT(*) FROM download_queue GROUP BY status")
        rows = cur.fetchall()

        for status, count in rows:
            print(f"      {status:15} {count:>6}")

        # 檢查 processing 任務
        print("\n[6.2] 檢查 processing 任務")
        cur.execute("SELECT COUNT(*) FROM download_queue WHERE status='processing'")
        processing_count = cur.fetchone()[0]

        if processing_count > 0:
            print(f"      發現 {processing_count} 個 processing 任務")
            cur.execute("""
                SELECT video_id, started_at, ROUND((julianday('now') - julianday(started_at)) * 24, 1) as hours
                FROM download_queue 
                WHERE status='processing'
                ORDER BY started_at
            """)
            for video_id, started_at, hours in cur.fetchall():
                print(f"        {video_id}: 已運行 {hours} 小時")
                if hours and hours > 1:
                    print(f"          [!!!] 可能卡住了！")
        else:
            print(f"      OK: 沒有 processing 任務")

        conn.close()
        return {"processing_count": processing_count}

    except Exception as e:
        print(f"      FAIL: {e}")
        return {}


def main():
    print("\n" + "=" * 80)
    print(" YTAUTO V2 - 下載失敗診斷工具")
    print(" 分析為何即使有 VPN 仍然下載失敗")
    print("=" * 80)

    # 運行所有測試
    results = {}
    results["proxy"] = test_1_proxy()
    results["clash"] = test_2_clash()
    results["ytdlp"] = test_3_ytdlp()
    results["logs"] = test_4_logs()
    results["error_handler"] = test_5_error_handler()
    results["database"] = test_6_database()

    # 總結
    print_header("診斷總結")

    print("測試結果:")
    print(
        f"  [1] 代理連接:     {'OK' if results['proxy'].get('youtube_access') else 'FAIL'}"
    )
    print(
        f"  [2] Clash 狀態:   {'OK' if results['clash'].get('clash_running') else 'FAIL'}"
    )
    print(
        f"  [3] yt-dlp 功能:  {'OK' if results['ytdlp'].get('ytdlp_works') else 'FAIL'}"
    )
    print(
        f"  [4] 日誌分析:     {'OK' if not results['logs'].get('problem_found') else 'PROBLEM FOUND'}"
    )
    print(
        f"  [5] 錯誤處理:     {'OK' if not results['error_handler'].get('has_problem') else 'PROBLEM FOUND'}"
    )
    print(
        f"  [6] 資料庫狀態:   {'OK' if results['database'].get('processing_count', 0) == 0 else 'HAS STUCK TASKS'}"
    )

    # 根本原因分析
    print("\n" + "=" * 80)
    print(" 根本原因分析")
    print("=" * 80 + "\n")

    if results["logs"].get("problem_found") or results["error_handler"].get(
        "has_problem"
    ):
        print("[!!!] 發現核心問題:")
        print()
        print("1. HTTP 429/403 錯誤處理機制有缺陷:")
        print("   - HTTP 429 被分類為 RATE_LIMITED")
        print("   - HTTP 403 被分類為 AGE_RESTRICTED")
        print("   - 但這兩種錯誤都不會觸發節點切換！")
        print("   - 只有 NETWORK 和 TIMEOUT 錯誤才會觸發節點切換")
        print()
        print("2. 當 YouTube 限流時:")
        print("   - yt-dlp 遇到 429/403 錯誤")
        print("   - 系統只會等待或重試，不會切換節點")
        print("   - 導致一直使用同一個被限流的節點")
        print("   - 任務卡住無法完成")
        print()
        print("3. Fragment 級別錯誤:")
        print("   - yt-dlp 在下載 fragment 時遇到 403")
        print("   - yt-dlp 自己重試 50 次（--fragment-retries 50）")
        print("   - Python 代碼無法捕獲這些錯誤")
        print()

    # 修復建議
    print("=" * 80)
    print(" 修復建議")
    print("=" * 80 + "\n")

    print("建議修改以下文件:\n")

    print("1. src/modules/downloader/error_handler.py (第 296-330 行)")
    print("   在 RATE_LIMITED 分支中添加節點切換:")
    print("   ```")
    print("   if error_type == ErrorType.RATE_LIMITED:")
    print("       # 觸發節點切換")
    print("       if self.on_network_error:")
    print("           self.on_network_error(error_type.value)")
    print("   ```")
    print()

    print("2. src/modules/downloader/error_handler.py (第 124 行)")
    print("   修復 HTTP 403 分類:")
    print("   ```")
    print('   if "http error 403" in error_lower:')
    print('       if "fragment" in error_lower:')
    print("           return ErrorType.NETWORK  # 觸發節點切換")
    print("       else:")
    print("           return ErrorType.AGE_RESTRICTED")
    print("   ```")
    print()

    print("3. src/network/service.py (第 725 行)")
    print("   在 switch_on_failure 中支持 rate_limited:")
    print("   ```")
    print('   if error_type_lower in ["network", "ssl", "timeout", "rate_limited"]:')
    print("   ```")
    print()

    print("4. (可選) src/modules/downloader/ytdlp_wrapper.py (第 383 行)")
    print("   降低 fragment-retries:")
    print("   ```")
    print('   cmd.extend(["--fragment-retries", "10"])  # 從 50 改為 10')
    print("   ```")
    print()

    print("=" * 80)
    print(" 診斷完成")
    print("=" * 80)


if __name__ == "__main__":
    main()

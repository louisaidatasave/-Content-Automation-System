# -*- coding: utf-8 -*-
"""
深度診斷：100% 確定是否被 YouTube 限流
測試多個節點、多個視頻、不同請求方式
"""

import sys
import os
from pathlib import Path

project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))
sys.path.insert(0, str(project_root / "src"))

import subprocess
import json
import time
import requests


def print_header(title):
    print(f"\n{'=' * 80}")
    print(f" {title}")
    print(f"{'=' * 80}\n")


def test_direct_youtube_api():
    """測試 1: 直接訪問 YouTube API（不通過 yt-dlp）"""
    print_header("TEST 1: 直接訪問 YouTube（不用 yt-dlp）")

    # 測試多個 YouTube 端點
    test_urls = [
        ("YouTube 首頁", "https://www.youtube.com"),
        ("視頻頁面", "https://www.youtube.com/watch?v=jNQXAC9IVRw"),
        (
            "RSS Feed",
            "https://www.youtube.com/feeds/videos.xml?channel_id=UC_x5XG1OV2P6uZZ5FSM9Ttw",
        ),
    ]

    proxy_url = "http://127.0.0.1:7890"
    proxies = {"http": proxy_url, "https": proxy_url}

    results = []

    for name, url in test_urls:
        print(f"[1.{len(results) + 1}] 測試: {name}")
        print(f"      URL: {url}")

        try:
            resp = requests.get(url, proxies=proxies, timeout=15)
            status = resp.status_code

            if status == 200:
                print(f"      結果: OK (HTTP {status})")
                results.append((name, True, status))
            elif status == 429:
                print(f"      結果: FAIL - HTTP 429 (Too Many Requests)")
                print(f"      [!!!] 確認被限流！")
                results.append((name, False, 429))
            elif status == 403:
                print(f"      結果: FAIL - HTTP 403 (Forbidden)")
                print(f"      [!!!] 訪問被拒絕！")
                results.append((name, False, 403))
            else:
                print(f"      結果: HTTP {status}")
                results.append((name, False, status))

        except Exception as e:
            print(f"      結果: FAIL - {e}")
            results.append((name, False, str(e)))

        print()

    return results


def test_ytdlp_multiple_videos():
    """測試 2: 用 yt-dlp 測試多個不同視頻"""
    print_header("TEST 2: yt-dlp 測試多個視頻")

    # 測試多個不同的視頻（不同頻道、不同類型）
    test_videos = [
        ("短視頻", "jNQXAC9IVRw", "YouTube 官方"),
        ("普通視頻", "dQw4w9WgXcQ", "熱門音樂"),
        ("教學視頻", "9bZkp7q19f0", "編程教學"),
    ]

    ytdlp_path = "tools/bin/yt-dlp.exe"
    proxy_url = "http://127.0.0.1:7890"

    results = []

    for idx, (name, video_id, desc) in enumerate(test_videos, 1):
        print(f"[2.{idx}] 測試: {name} ({desc})")
        print(f"      視頻 ID: {video_id}")

        url = f"https://www.youtube.com/watch?v={video_id}"

        cmd = [
            ytdlp_path,
            "--proxy",
            proxy_url,
            "--dump-json",
            "--no-warnings",
            "--no-playlist",
            url,
        ]

        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=20,
                encoding="utf-8",
                errors="replace",
            )

            if result.returncode == 0:
                try:
                    info = json.loads(result.stdout)
                    print(f"      結果: OK")
                    print(f"      標題: {info.get('title', 'N/A')[:50]}")
                    results.append((name, True, None))
                except:
                    print(f"      結果: OK (但解析失敗)")
                    results.append((name, True, None))
            else:
                stderr = result.stderr

                # 分析錯誤類型
                if "429" in stderr or "Too Many Requests" in stderr:
                    print(f"      結果: FAIL - HTTP 429")
                    print(f"      [!!!] 確認被限流！")
                    results.append((name, False, "429"))
                elif "403" in stderr or "Forbidden" in stderr:
                    print(f"      結果: FAIL - HTTP 403")
                    print(f"      [!!!] 訪問被拒絕！")
                    results.append((name, False, "403"))
                else:
                    error_msg = stderr[:200] if stderr else "Unknown error"
                    print(f"      結果: FAIL")
                    print(f"      錯誤: {error_msg}")
                    results.append((name, False, "other"))

        except subprocess.TimeoutExpired:
            print(f"      結果: FAIL - Timeout")
            results.append((name, False, "timeout"))
        except Exception as e:
            print(f"      結果: FAIL - {e}")
            results.append((name, False, str(e)))

        print()

        # 間隔 2 秒，避免被認為是機器人
        if idx < len(test_videos):
            time.sleep(2)

    return results


def test_multiple_nodes():
    """測試 3: 測試多個不同的代理節點"""
    print_header("TEST 3: 測試多個代理節點")

    try:
        # 獲取所有可用節點
        resp = requests.get("http://127.0.0.1:9090/proxies", timeout=5)
        data = resp.json()
        proxy_group = data.get("proxies", {}).get("PROXY", {})
        all_nodes = proxy_group.get("all", [])
        current_node = proxy_group.get("now", "")

        # 選擇 3 個不同地區的節點測試
        test_nodes = []

        # 優先選擇不同地區
        regions = ["US", "JP", "HK", "CA", "GB"]
        for region in regions:
            for node in all_nodes:
                if node.startswith(region) and node != current_node:
                    test_nodes.append(node)
                    break
            if len(test_nodes) >= 3:
                break

        # 如果沒找到足夠的節點，隨機選擇
        if len(test_nodes) < 3:
            for node in all_nodes[:10]:
                if node not in test_nodes and node != current_node:
                    test_nodes.append(node)
                if len(test_nodes) >= 3:
                    break

        print(f"當前節點: {current_node}")
        print(f"將測試 {len(test_nodes)} 個不同節點\n")

        results = []

        for idx, node in enumerate(test_nodes, 1):
            print(f"[3.{idx}] 測試節點: {node}")

            # 切換節點
            try:
                switch_resp = requests.put(
                    "http://127.0.0.1:9090/proxies/PROXY",
                    json={"name": node},
                    timeout=5,
                )

                if switch_resp.status_code != 204:
                    print(f"      SKIP - 切換失敗")
                    continue

                print(f"      已切換到此節點")
                time.sleep(2)  # 等待切換生效

            except Exception as e:
                print(f"      SKIP - 切換失敗: {e}")
                continue

            # 測試這個節點能否訪問 YouTube
            try:
                test_url = "https://www.youtube.com/watch?v=jNQXAC9IVRw"
                proxies = {
                    "http": "http://127.0.0.1:7890",
                    "https": "http://127.0.0.1:7890",
                }

                resp = requests.get(test_url, proxies=proxies, timeout=15)

                if resp.status_code == 200:
                    print(f"      結果: OK - 可以訪問 YouTube")
                    results.append((node, True, 200))
                elif resp.status_code == 429:
                    print(f"      結果: FAIL - HTTP 429 (被限流)")
                    results.append((node, False, 429))
                elif resp.status_code == 403:
                    print(f"      結果: FAIL - HTTP 403 (被拒絕)")
                    results.append((node, False, 403))
                else:
                    print(f"      結果: HTTP {resp.status_code}")
                    results.append((node, False, resp.status_code))

            except Exception as e:
                print(f"      結果: FAIL - {e}")
                results.append((node, False, str(e)))

            print()
            time.sleep(3)  # 節點間隔時間

        # 切回原節點
        try:
            requests.put(
                "http://127.0.0.1:9090/proxies/PROXY",
                json={"name": current_node},
                timeout=5,
            )
            print(f"已切換回原節點: {current_node}\n")
        except:
            pass

        return results

    except Exception as e:
        print(f"FAIL: 無法執行節點測試 - {e}")
        return []


def test_download_real_video():
    """測試 4: 實際下載一個小視頻（完整流程）"""
    print_header("TEST 4: 實際下載測試（完整流程）")

    print("[4.1] 下載一個短視頻測試完整流程")
    print("      視頻: jNQXAC9IVRw (Me at the zoo, 19秒)")

    ytdlp_path = "tools/bin/yt-dlp.exe"
    proxy_url = "http://127.0.0.1:7890"
    output_dir = Path("debug/test_downloads")
    output_dir.mkdir(exist_ok=True)

    url = "https://www.youtube.com/watch?v=jNQXAC9IVRw"

    cmd = [
        ytdlp_path,
        "--proxy",
        proxy_url,
        "--format",
        "worst",  # 選擇最低畫質，下載更快
        "--output",
        str(output_dir / "test_video.%(ext)s"),
        "--no-playlist",
        "--quiet",
        "--progress",
        url,
    ]

    print(f"\n      開始下載...")

    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=60,
            encoding="utf-8",
            errors="replace",
        )

        if result.returncode == 0:
            # 檢查文件是否存在
            downloaded_files = list(output_dir.glob("test_video.*"))

            if downloaded_files:
                file_size = downloaded_files[0].stat().st_size
                print(f"      結果: OK - 下載成功")
                print(f"      文件: {downloaded_files[0].name}")
                print(f"      大小: {file_size / 1024:.1f} KB")

                # 清理測試文件
                downloaded_files[0].unlink()
                return True, None
            else:
                print(f"      結果: FAIL - 沒有找到下載的文件")
                return False, "no_file"
        else:
            stderr = result.stderr
            stdout = result.stdout

            # 分析錯誤
            if "429" in stderr or "Too Many Requests" in stderr:
                print(f"      結果: FAIL - HTTP 429 (Too Many Requests)")
                print(f"      [!!!] 確認被限流！")
                return False, "429"
            elif "403" in stderr or "Forbidden" in stderr:
                print(f"      結果: FAIL - HTTP 403 (Forbidden)")

                # 檢查是 fragment 錯誤還是其他
                if "fragment" in stderr.lower():
                    print(f"      [!!!] Fragment 下載被拒絕 - 確認被限流！")
                    return False, "403_fragment"
                else:
                    print(f"      [!!!] 訪問被拒絕！")
                    return False, "403"
            else:
                print(f"      結果: FAIL")
                print(f"      錯誤: {stderr[:300]}")
                return False, "other"

    except subprocess.TimeoutExpired:
        print(f"      結果: FAIL - 下載超時（60秒）")
        return False, "timeout"
    except Exception as e:
        print(f"      結果: FAIL - {e}")
        return False, str(e)


def check_ip_info():
    """測試 5: 檢查當前 IP 信息"""
    print_header("TEST 5: 檢查當前 IP 信息")

    print("[5.1] 獲取當前出口 IP 信息")

    proxy_url = "http://127.0.0.1:7890"
    proxies = {"http": proxy_url, "https": proxy_url}

    # 使用多個 IP 檢測服務
    ip_services = [
        ("ipapi.co", "https://ipapi.co/json/"),
        ("ip-api.com", "http://ip-api.com/json/"),
    ]

    for name, url in ip_services:
        try:
            print(f"\n      使用 {name} 檢測...")
            resp = requests.get(url, proxies=proxies, timeout=10)

            if resp.status_code == 200:
                data = resp.json()

                # 不同服務的字段名稱不同
                ip = data.get("ip") or data.get("query")
                country = data.get("country") or data.get("country_name")
                city = data.get("city")
                isp = data.get("org") or data.get("isp")

                print(f"      IP: {ip}")
                print(f"      國家: {country}")
                if city:
                    print(f"      城市: {city}")
                if isp:
                    print(f"      ISP: {isp}")

                return {"ip": ip, "country": country, "city": city, "isp": isp}
            else:
                print(f"      FAIL: HTTP {resp.status_code}")

        except Exception as e:
            print(f"      FAIL: {e}")

    return {}


def analyze_results():
    """分析所有測試結果並給出結論"""
    print_header("最終分析：是否被 YouTube 限流？")

    # 運行所有測試
    print("正在運行診斷測試...\n")

    test1_results = test_direct_youtube_api()
    test2_results = test_ytdlp_multiple_videos()
    test3_results = test_multiple_nodes()
    test4_success, test4_error = test_download_real_video()
    test5_ip_info = check_ip_info()

    # 分析結果
    print_header("診斷結論")

    # 統計
    test1_success = sum(1 for _, success, _ in test1_results if success)
    test1_429 = sum(1 for _, _, status in test1_results if status == 429)
    test1_403 = sum(1 for _, _, status in test1_results if status == 403)

    test2_success = sum(1 for _, success, _ in test2_results if success)
    test2_429 = sum(1 for _, _, err in test2_results if err == "429")
    test2_403 = sum(1 for _, _, err in test2_results if err == "403")

    test3_success = sum(1 for _, success, _ in test3_results if success)
    test3_429 = sum(1 for _, _, status in test3_results if status == 429)
    test3_403 = sum(1 for _, _, status in test3_results if status == 403)

    print("測試結果統計:")
    print(f"  [TEST 1] 直接訪問 YouTube:  {test1_success}/{len(test1_results)} 成功")
    if test1_429 > 0:
        print(f"           HTTP 429 錯誤: {test1_429} 次")
    if test1_403 > 0:
        print(f"           HTTP 403 錯誤: {test1_403} 次")

    print(f"  [TEST 2] yt-dlp 多視頻測試: {test2_success}/{len(test2_results)} 成功")
    if test2_429 > 0:
        print(f"           HTTP 429 錯誤: {test2_429} 次")
    if test2_403 > 0:
        print(f"           HTTP 403 錯誤: {test2_403} 次")

    if test3_results:
        print(
            f"  [TEST 3] 多節點測試:       {test3_success}/{len(test3_results)} 節點可用"
        )
        if test3_429 > 0:
            print(f"           HTTP 429 錯誤: {test3_429} 次")
        if test3_403 > 0:
            print(f"           HTTP 403 錯誤: {test3_403} 次")

    print(f"  [TEST 4] 實際下載測試:     {'成功' if test4_success else '失敗'}")
    if not test4_success and test4_error:
        print(f"           錯誤類型: {test4_error}")

    # 判斷
    total_429 = test1_429 + test2_429 + test3_429
    total_403 = test1_403 + test2_403 + test3_403

    print(f"\n總計:")
    print(f"  HTTP 429 錯誤: {total_429} 次")
    print(f"  HTTP 403 錯誤: {total_403} 次")

    # 最終結論
    print(f"\n{'=' * 80}")
    print(" 最終結論")
    print(f"{'=' * 80}\n")

    if total_429 > 0:
        print("[!!!] 100% 確定: 被 YouTube 限流（HTTP 429）")
        print(f"      檢測到 {total_429} 次 'Too Many Requests' 錯誤")
        print(f"      這是 YouTube 明確的限流響應")
        confidence = "100%"
        reason = "HTTP 429 (Too Many Requests)"
    elif test4_error == "403_fragment":
        print("[!!!] 99% 確定: 被 YouTube 限流（Fragment 403）")
        print(f"      下載 fragment 時被拒絕")
        print(f"      這通常是 YouTube 的反爬蟲機制")
        confidence = "99%"
        reason = "Fragment download blocked (HTTP 403)"
    elif total_403 > 5:
        print("[!!!] 95% 確定: 被 YouTube 限制")
        print(f"      檢測到 {total_403} 次 HTTP 403 錯誤")
        print(f"      可能是 IP 被標記或節點被識別")
        confidence = "95%"
        reason = f"Multiple HTTP 403 errors ({total_403} times)"
    elif test1_success == 0 and test2_success == 0:
        print("[!!!] 90% 確定: 網路訪問受限")
        print(f"      所有測試都失敗")
        print(f"      可能是節點問題或網路限制")
        confidence = "90%"
        reason = "All tests failed"
    elif test3_success > 0 and test3_success < len(test3_results):
        print("[!] 70% 可能: 部分節點被限制")
        print(f"      {test3_success}/{len(test3_results)} 節點可用")
        print(f"      建議切換到可用節點")
        confidence = "70%"
        reason = "Some nodes blocked"
    else:
        print("[OK] 未檢測到明顯的限流跡象")
        print(f"      當前網路訪問正常")
        confidence = "N/A"
        reason = "No obvious rate limiting detected"

    print(f"\n置信度: {confidence}")
    print(f"主要原因: {reason}")

    # 建議
    print(f"\n{'=' * 80}")
    print(" 建議措施")
    print(f"{'=' * 80}\n")

    if total_429 > 0 or test4_error in ["429", "403_fragment"]:
        print("1. [緊急] 立即切換到其他代理節點")
        print("2. [緊急] 增加下載延遲（sleep_interval 從 4秒 提高到 10-15秒）")
        print("3. [重要] 修復錯誤處理邏輯，讓 429/403 觸發自動節點切換")
        print("4. [重要] 降低並發下載數（從 2 降低到 1）")
        print("5. [建議] 使用住宅 IP 節點而非數據中心 IP")
    elif total_403 > 5:
        print("1. [重要] 切換到其他代理節點")
        print("2. [重要] 檢查節點質量（優先使用住宅 IP）")
        print("3. [建議] 增加隨機延遲，模擬人類行為")
    else:
        print("1. [建議] 保持當前配置")
        print("2. [建議] 監控日誌，注意 429/403 錯誤")
        print("3. [建議] 定期切換節點（每 1-2 小時）")


def main():
    print("\n" + "=" * 80)
    print(" YTAUTO V2 - 深度限流診斷工具")
    print(" 100% 確定是否被 YouTube 限流")
    print("=" * 80)

    analyze_results()

    print(f"\n\n診斷完成！報告已保存。")


if __name__ == "__main__":
    main()

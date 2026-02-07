"""
診斷工具：分析為何即使有 VPN 仍然下載失敗
運行此腳本來檢測：
1. 代理連接狀態
2. YouTube 訪問測試
3. yt-dlp 實際行為
4. 錯誤處理流程
5. 節點切換機制
"""

import sys
import os
import subprocess
import json
import time
import re
from pathlib import Path

# 設置環境變數避免編碼問題
os.environ["PYTHONIOENCODING"] = "utf-8"

# 添加項目根目錄到 sys.path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

import requests


# 簡化輸出，不使用 Rich（避免 Windows 編碼問題）
class SimpleConsole:
    def print(self, text):
        # 移除 Rich 標記
        clean_text = re.sub(r"\[.*?\]", "", str(text))
        print(clean_text)


console = SimpleConsole()


def print_section(title: str):
    """打印章節標題"""
    console.print(f"\n{'=' * 80}")
    console.print(f"{title}")
    console.print(f"{'=' * 80}\n")


def test_proxy_connection():
    """測試代理連接"""
    print_section("1. 代理連接測試")

    proxy_url = "http://127.0.0.1:7890"

    try:
        # 測試代理是否響應
        console.print(f"測試代理: {proxy_url}")
        resp = requests.get(proxy_url, timeout=5)
        console.print(f"OK - 代理服務響應: HTTP {resp.status_code}")

        # 測試通過代理訪問 Google
        console.print(f"\n測試通過代理訪問 Google...")
        proxies = {"http": proxy_url, "https": proxy_url}
        resp = requests.get("https://www.google.com", proxies=proxies, timeout=10)
        console.print(f"OK - 可以通過代理訪問 Google: HTTP {resp.status_code}")

        # 測試通過代理訪問 YouTube
        console.print(f"\n測試通過代理訪問 YouTube...")
        resp = requests.get("https://www.youtube.com", proxies=proxies, timeout=10)
        console.print(f"OK - 可以通過代理訪問 YouTube: HTTP {resp.status_code}")

        return True

    except requests.exceptions.ConnectionError as e:
        console.print(f"FAIL - 代理連接失敗: {e}")
        return False
    except requests.exceptions.Timeout as e:
        console.print(f"FAIL - 代理連接超時: {e}")
        return False
    except Exception as e:
        console.print(f"FAIL - 未知錯誤: {e}")
        return False
    except requests.exceptions.Timeout as e:
        console.print(f"[red]✗ 代理連接超時: {e}[/red]")
        return False
    except Exception as e:
        console.print(f"[red]✗ 未知錯誤: {e}[/red]")
        return False


def check_clash_status():
    """檢查 Clash 狀態"""
    print_section("2. Clash 狀態檢查")

    try:
        # 檢查 Clash API
        console.print("[cyan]連接到 Clash API...[/cyan]")
        resp = requests.get("http://127.0.0.1:9090/proxies", timeout=5)

        if resp.status_code == 200:
            data = resp.json()
            proxies = data.get("proxies", {})

            # 獲取當前節點
            proxy_group = proxies.get("PROXY", {})
            current_node = proxy_group.get("now", "Unknown")

            console.print(f"[green]✓ Clash 運行中[/green]")
            console.print(f"[yellow]當前節點: {current_node}[/yellow]")

            # 列出所有可用節點
            all_nodes = proxy_group.get("all", [])
            console.print(f"\n[cyan]可用節點數量: {len(all_nodes)}[/cyan]")

            # 顯示前 10 個節點
            if all_nodes:
                console.print("\n[cyan]前 10 個可用節點:[/cyan]")
                for i, node in enumerate(all_nodes[:10], 1):
                    marker = "→" if node == current_node else " "
                    console.print(f"  {marker} {i}. {node}")

            return True, current_node
        else:
            console.print(f"[red]✗ Clash API 返回錯誤: HTTP {resp.status_code}[/red]")
            return False, None

    except Exception as e:
        console.print(f"[red]✗ 無法連接到 Clash API: {e}[/red]")
        return False, None


def test_ytdlp_direct():
    """直接測試 yt-dlp 下載一個小視頻"""
    print_section("3. yt-dlp 直接測試")

    # 使用一個短視頻測試
    test_video_id = "jNQXAC9IVRw"  # YouTube 官方 "Me at the zoo" 視頻
    test_url = f"https://www.youtube.com/watch?v={test_video_id}"

    console.print(f"[cyan]測試視頻: {test_url}[/cyan]")
    console.print("[cyan]正在測試 yt-dlp（僅獲取信息，不下載）...[/cyan]\n")

    ytdlp_path = "tools/bin/yt-dlp.exe"
    proxy_url = os.environ.get("HTTP_PROXY", "http://127.0.0.1:7890")

    # 構建命令 - 只獲取信息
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
                console.print(f"[green]✓ yt-dlp 可以正常訪問 YouTube[/green]")
                console.print(f"  標題: {video_info.get('title', 'N/A')}")
                console.print(f"  上傳者: {video_info.get('uploader', 'N/A')}")
                console.print(f"  時長: {video_info.get('duration', 'N/A')} 秒")
                return True
            except json.JSONDecodeError:
                console.print(f"[yellow]⚠ yt-dlp 返回成功但輸出格式異常[/yellow]")
                console.print(f"輸出: {result.stdout[:200]}")
                return True
        else:
            console.print(
                f"[red]✗ yt-dlp 執行失敗 (exit code: {result.returncode})[/red]"
            )
            console.print(f"\n[yellow]錯誤輸出:[/yellow]")
            console.print(result.stderr[:1000])

            # 分析錯誤
            stderr_lower = result.stderr.lower()
            if "429" in stderr_lower or "too many requests" in stderr_lower:
                console.print(f"\n[red]⚠️ 檢測到 HTTP 429 錯誤 - YouTube 限流[/red]")
            if "403" in stderr_lower or "forbidden" in stderr_lower:
                console.print(f"\n[red]⚠️ 檢測到 HTTP 403 錯誤 - 訪問被拒絕[/red]")

            return False

    except subprocess.TimeoutExpired:
        console.print(f"[red]✗ yt-dlp 執行超時（30秒）[/red]")
        return False
    except Exception as e:
        console.print(f"[red]✗ yt-dlp 執行異常: {e}[/red]")
        return False


def analyze_recent_logs():
    """分析最近的日誌"""
    print_section("4. 日誌分析")

    log_dir = Path("logs/system")

    # 找到最新的日誌文件
    log_files = sorted(
        log_dir.glob("system_*.log"), key=lambda x: x.stat().st_mtime, reverse=True
    )

    if not log_files:
        console.print("[red]✗ 找不到日誌文件[/red]")
        return

    latest_log = log_files[0]
    console.print(f"[cyan]分析日誌: {latest_log.name}[/cyan]\n")

    # 讀取日誌
    try:
        with open(latest_log, "r", encoding="utf-8", errors="replace") as f:
            log_content = f.read()
    except Exception as e:
        console.print(f"[red]✗ 讀取日誌失敗: {e}[/red]")
        return

    # 統計錯誤
    errors_429 = len(re.findall(r"HTTP Error 429", log_content, re.IGNORECASE))
    errors_403 = len(re.findall(r"HTTP Error 403", log_content, re.IGNORECASE))
    errors_network = len(
        re.findall(r"Network error|connection error", log_content, re.IGNORECASE)
    )
    node_switches = len(
        re.findall(r"Triggering node switch|Proxy switched", log_content, re.IGNORECASE)
    )
    download_completed = len(
        re.findall(r"Download completed", log_content, re.IGNORECASE)
    )
    download_failed = len(re.findall(r"Download failed", log_content, re.IGNORECASE))

    # 顯示統計
    table = Table(title="日誌統計", show_header=True, header_style="bold magenta")
    table.add_column("項目", style="cyan")
    table.add_column("數量", justify="right", style="yellow")

    table.add_row("HTTP 429 錯誤", str(errors_429))
    table.add_row("HTTP 403 錯誤", str(errors_403))
    table.add_row("網路錯誤", str(errors_network))
    table.add_row("節點切換", str(node_switches))
    table.add_row("下載完成", str(download_completed))
    table.add_row("下載失敗", str(download_failed))

    console.print(table)

    # 提取最近的錯誤訊息
    console.print("\n[cyan]最近 5 條錯誤訊息:[/cyan]")
    error_lines = re.findall(r".*(?:ERROR|429|403).*", log_content)[-5:]
    for line in error_lines:
        console.print(f"  [red]{line.strip()}[/red]")

    # 檢查節點切換
    if errors_429 > 0 or errors_403 > 0:
        console.print(
            f"\n[yellow]⚠️ 發現 {errors_429 + errors_403} 個 HTTP 限流/禁止錯誤[/yellow]"
        )
        if node_switches == 0:
            console.print(f"[red]✗ 但沒有觸發任何節點切換！這是問題所在！[/red]")
        else:
            console.print(f"[green]✓ 觸發了 {node_switches} 次節點切換[/green]")


def check_error_handler_logic():
    """檢查錯誤處理邏輯"""
    print_section("5. 錯誤處理邏輯檢查")

    try:
        # 導入錯誤處理器
        from modules.downloader.error_handler import ErrorHandler, ErrorType

        # 創建一個虛擬配置
        config = {
            "download": {
                "retries": 5,
                "rate_control": {
                    "rate_limit_base_delay": 60,
                    "rate_limit_max_delay": 600,
                    "rate_limit_max_retries": 5,
                },
            }
        }

        # 創建錯誤處理器實例（不需要資料庫）
        handler = ErrorHandler(config, None, on_network_error=None)

        # 測試各種錯誤分類
        test_errors = {
            "HTTP 429": "ERROR: Unable to download webpage: HTTP Error 429: Too Many Requests",
            "HTTP 403 (fragment)": "[download] Got error: HTTP Error 403: Forbidden. Retrying fragment 1",
            "HTTP 403 (webpage)": "ERROR: Unable to download webpage: HTTP Error 403: Forbidden",
            "Network error": "ERROR: unable to connect to server",
            "Timeout": "ERROR: Read timed out",
        }

        console.print("[cyan]測試錯誤分類:[/cyan]\n")

        table = Table(show_header=True, header_style="bold magenta")
        table.add_column("錯誤類型", style="cyan", width=20)
        table.add_column("分類結果", style="yellow", width=20)
        table.add_column("是否觸發節點切換", style="green", width=15)

        for name, error_msg in test_errors.items():
            error_type = handler.classify_error(error_msg)

            # 檢查是否會觸發節點切換
            triggers_switch = error_type in [ErrorType.NETWORK, ErrorType.TIMEOUT]

            table.add_row(name, error_type.value, "✓" if triggers_switch else "✗")

        console.print(table)

        # 分析問題
        console.print("\n[yellow]⚠️ 問題分析:[/yellow]")

        # 測試 429
        error_429 = handler.classify_error("HTTP Error 429: Too Many Requests")
        if error_429 != ErrorType.RATE_LIMITED:
            console.print(f"[red]✗ HTTP 429 分類錯誤: {error_429.value}[/red]")
        else:
            console.print(
                f"[yellow]  HTTP 429 被分類為 RATE_LIMITED，但 RATE_LIMITED 不觸發節點切換！[/yellow]"
            )

        # 測試 403
        error_403_fragment = handler.classify_error(
            "[download] Got error: HTTP Error 403: Forbidden"
        )
        if error_403_fragment != ErrorType.NETWORK:
            console.print(
                f"[red]✗ HTTP 403 (fragment) 被分類為: {error_403_fragment.value}[/red]"
            )
            console.print(f"[red]  應該被分類為 NETWORK 才能觸發節點切換！[/red]")

        return True

    except Exception as e:
        console.print(f"[red]✗ 檢查錯誤處理邏輯失敗: {e}[/red]")
        import traceback

        console.print(traceback.format_exc())
        return False


def check_database_status():
    """檢查資料庫狀態"""
    print_section("6. 資料庫狀態檢查")

    try:
        import sqlite3

        conn = sqlite3.connect("data/ytauto.db")
        cur = conn.cursor()

        # 檢查下載隊列狀態
        cur.execute(
            "SELECT status, COUNT(*) FROM download_queue GROUP BY status ORDER BY status"
        )
        rows = cur.fetchall()

        table = Table(
            title="下載隊列狀態", show_header=True, header_style="bold magenta"
        )
        table.add_column("狀態", style="cyan")
        table.add_column("數量", justify="right", style="yellow")

        for status, count in rows:
            table.add_row(status, str(count))

        console.print(table)

        # 檢查 processing 任務
        cur.execute("""
            SELECT video_id, started_at, error_message, retry_count 
            FROM download_queue 
            WHERE status = 'processing'
            ORDER BY started_at
        """)
        processing = cur.fetchall()

        if processing:
            console.print(
                f"\n[yellow]⚠️ 發現 {len(processing)} 個 processing 任務:[/yellow]"
            )
            for video_id, started_at, error_msg, retry_count in processing:
                console.print(
                    f"  {video_id}: started={started_at}, retry={retry_count}"
                )
                if error_msg:
                    console.print(f"    錯誤: {error_msg[:100]}")
        else:
            console.print(f"\n[green]✓ 沒有卡住的 processing 任務[/green]")

        # 檢查最近失敗的任務
        cur.execute("""
            SELECT video_id, error_message 
            FROM download_queue 
            WHERE error_message IS NOT NULL 
            AND error_message != ''
            LIMIT 10
        """)
        errors = cur.fetchall()

        if errors:
            console.print(f"\n[cyan]最近 10 個錯誤任務:[/cyan]")
            for video_id, error_msg in errors:
                console.print(f"  {video_id}: {error_msg[:80]}")

        conn.close()
        return True

    except Exception as e:
        console.print(f"[red]✗ 檢查資料庫失敗: {e}[/red]")
        return False


def generate_diagnosis_report():
    """生成診斷報告"""
    print_section("診斷報告")

    report = []

    # 測試 1: 代理連接
    proxy_ok = test_proxy_connection()
    report.append(("代理連接", proxy_ok))

    # 測試 2: Clash 狀態
    clash_ok, current_node = check_clash_status()
    report.append(("Clash 狀態", clash_ok))

    # 測試 3: yt-dlp 測試
    ytdlp_ok = test_ytdlp_direct()
    report.append(("yt-dlp 測試", ytdlp_ok))

    # 測試 4: 日誌分析
    analyze_recent_logs()

    # 測試 5: 錯誤處理邏輯
    error_handler_ok = check_error_handler_logic()
    report.append(("錯誤處理邏輯", error_handler_ok))

    # 測試 6: 資料庫狀態
    db_ok = check_database_status()
    report.append(("資料庫狀態", db_ok))

    # 總結
    print_section("總結")

    table = Table(title="診斷結果", show_header=True, header_style="bold magenta")
    table.add_column("測試項目", style="cyan", width=30)
    table.add_column("結果", style="yellow", width=10)

    for test_name, result in report:
        status = "[green]✓ 通過[/green]" if result else "[red]✗ 失敗[/red]"
        table.add_row(test_name, status)

    console.print(table)

    # 問題總結
    console.print("\n[bold yellow]根本原因分析:[/bold yellow]")
    console.print("""
[yellow]1. HTTP 429 錯誤分類問題:[/yellow]
   - HTTP 429 被正確分類為 RATE_LIMITED
   - 但 RATE_LIMITED 只會等待，不會觸發節點切換
   - 應該修改為：RATE_LIMITED 也觸發節點切換

[yellow]2. HTTP 403 錯誤分類問題:[/yellow]
   - HTTP 403 (fragment) 被分類為 AGE_RESTRICTED
   - 應該被分類為 NETWORK 才能觸發節點切換

[yellow]3. yt-dlp fragment 重試機制:[/yellow]
   - yt-dlp 內部重試 50 次，不會立即返回錯誤
   - 導致 Python 代碼無法及時處理錯誤
   - 建議降低 --fragment-retries 參數

[yellow]4. 節點切換頻率:[/yellow]
   - 當前每 3 小時切換一次
   - 如果節點被限流，需要等待太久
   - 建議縮短切換間隔或在錯誤時立即切換
    """)

    console.print("\n[bold green]建議修復方案:[/bold green]")
    console.print("""
[green]1. 修改 error_handler.py - 讓 RATE_LIMITED 觸發節點切換[/green]
   在 handle_error() 的 RATE_LIMITED 分支中添加：
   if self.on_network_error:
       self.on_network_error(error_type.value)

[green]2. 修改 error_handler.py - 修復 HTTP 403 分類[/green]
   在 classify_error() 中：
   if "http error 403" in error_lower:
       if "fragment" in error_lower:
           return ErrorType.NETWORK
       else:
           return ErrorType.AGE_RESTRICTED

[green]3. 修改 network/service.py - 讓 switch_on_failure 支持 rate_limited[/green]
   在 error_type_lower 判斷中添加 "rate_limited"

[green]4. 降低 fragment-retries（可選）[/green]
   在 ytdlp_wrapper.py 中將 50 改為 10-20
    """)


def main():
    """主函數"""
    console.print(
        Panel.fit(
            "[bold cyan]YTAUTO V2 下載失敗診斷工具[/bold cyan]\n"
            "[yellow]分析為何即使有 VPN 仍然下載失敗[/yellow]",
            border_style="cyan",
        )
    )

    generate_diagnosis_report()

    # 保存報告
    console.print(f"\n[cyan]診斷完成！[/cyan]")


if __name__ == "__main__":
    main()

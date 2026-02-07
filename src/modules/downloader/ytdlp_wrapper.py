"""
Ytdlp Wrapper - yt-dlp 命令封裝與執行
封裝 yt-dlp 的執行和輸出解析

優化：
- 可配置的速率控制參數
- 隨機抖動（jitter）模擬人類行為
- 字幕下載延遲保護
"""

import logging
import subprocess
import os
import re
import random
from typing import Dict, Any, Callable, Optional
from pathlib import Path

logger = logging.getLogger(__name__)


def add_jitter(value: float, factor: float = 0.3) -> float:
    """
    為數值添加隨機抖動，模擬人類行為

    Args:
        value: 原始值
        factor: 抖動係數（0.3 = ±30%）

    Returns:
        添加抖動後的值
    """
    if value <= 0:
        return value
    jitter = value * factor * (2 * random.random() - 1)
    return max(1, value + jitter)


class YtdlpWrapper:
    """yt-dlp 封裝器"""

    def __init__(self, config: Dict[str, Any]):
        """
        初始化 yt-dlp 封裝器

        Args:
            config: 配置字典
        """
        self.config = config
        self.download_config = config.get("download", {})

        # 速率控制配置
        self.rate_control = self.download_config.get("rate_control", {})

        # D1: 進程引用（用於清理）
        self._current_process = None

        # D2: AuthManager 單例化（避免每次下載都創建新實例）
        self._auth_manager = None  # 延遲初始化

        # 進度正則表達式
        self.progress_regex = re.compile(
            r"\[download\]\s+(?P<percent>[\d.]+)%\s+of\s+~?(?P<total>[\d.]+\w+)\s+at\s+(?P<speed>[\d.]+\w+/s)"
        )

    def download(
        self,
        task: Dict[str, Any],
        progress_callback: Optional[Callable] = None,
        message_callback: Optional[Callable] = None,
    ) -> Dict[str, Any]:
        """
        執行下載

        Args:
            task: 任務配置
            progress_callback: 進度回調函數
            message_callback: 訊息回調函數（用於顯示 ERROR/警告）

        Returns:
            下載結果
        """
        video_id = task["video_id"]
        url = task["url"]

        # 取得 downloads 根目錄
        downloads_root = Path(
            self.config.get("download", {}).get("output_path", "./downloads")
        )

        # 向後相容：支援 category 或 output_path
        # 新版：task['category'] = "健康醫療"（只有分類名稱）
        # 舊版：task['output_path'] = "downloads/健康醫療"（完整路徑）
        if "category" in task:
            category = task["category"]
            output_path = downloads_root / category
            logger.debug(f"[yt-dlp] Using category: {category} -> {output_path}")
        else:
            # 向後相容：舊版 task 格式
            output_path = Path(task["output_path"])
            logger.debug(f"[yt-dlp] Using legacy output_path: {output_path}")

        # 確保輸出目錄存在
        output_path.mkdir(parents=True, exist_ok=True)

        # 構建命令
        cmd = self._build_command(task)

        logger.info(f"[yt-dlp] Starting download: {video_id}")
        logger.debug(f"[yt-dlp] Command: {' '.join(cmd)}")

        try:
            # 執行 yt-dlp
            # D1 修復：使用進程組防止僵尸進程
            # Windows: CREATE_NEW_PROCESS_GROUP | CREATE_NO_WINDOW
            # Unix: start_new_session=True
            if os.name == "nt":
                creationflags = (
                    subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW
                )
                process = subprocess.Popen(
                    cmd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    bufsize=1,
                    universal_newlines=True,
                    encoding="utf-8",
                    errors="replace",
                    creationflags=creationflags,
                )
            else:
                process = subprocess.Popen(
                    cmd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    bufsize=1,
                    universal_newlines=True,
                    encoding="utf-8",
                    errors="replace",
                    start_new_session=True,
                )

            # 儲存進程引用以便後續清理
            self._current_process = process

            # 收集錯誤訊息（用於傳遞給 ErrorHandler 觸發節點切換）
            collected_errors = []

            # 錯誤緩衝區（用於捕獲多行錯誤）
            error_buffer = []
            MAX_ERROR_LINES = 10  # 防止無限緩衝

            # 讀取輸出並解析進度
            for line in process.stdout:
                line = line.strip()

                if not line:
                    continue

                # 解析進度
                progress = self._parse_progress(line, video_id)
                if progress and progress_callback:
                    progress_callback(progress)

                # ========== 改進的錯誤處理邏輯 ==========

                # 檢測錯誤開始
                if "ERROR" in line:
                    # 如果有緩衝的錯誤，先保存
                    if error_buffer:
                        full_error = " ".join(error_buffer)
                        logger.error(f"[yt-dlp] {full_error}")
                        collected_errors.append(full_error)
                        if message_callback:
                            message_callback(full_error, "error")

                    # 開始新錯誤緩衝
                    error_buffer = [line]
                    continue

                # 如果在錯誤緩衝中，繼續收集
                if error_buffer:
                    # 檢查是否達到緩衝區限制
                    if len(error_buffer) >= MAX_ERROR_LINES:
                        # 強制保存，防止無限緩衝
                        full_error = " ".join(error_buffer)
                        logger.error(
                            f"[yt-dlp] {full_error} [truncated: max lines reached]"
                        )
                        collected_errors.append(full_error)
                        if message_callback:
                            message_callback(full_error, "error")
                        error_buffer = []

                    # 檢查是否遇到錯誤結束標記
                    elif "[download]" in line or "WARNING" in line:
                        # 保存完整錯誤
                        full_error = " ".join(error_buffer)
                        logger.error(f"[yt-dlp] {full_error}")
                        collected_errors.append(full_error)
                        if message_callback:
                            message_callback(full_error, "error")
                        error_buffer = []

                        # 處理當前行（WARNING 或 download）
                        if "WARNING" in line:
                            logger.warning(f"[yt-dlp] {line}")
                            if message_callback:
                                message_callback(line, "warning")
                        elif "[download]" in line:
                            logger.debug(f"[yt-dlp] {line}")
                    else:
                        # 繼續收集錯誤行
                        error_buffer.append(line)

                    continue

                # 正常處理 WARNING 和 download
                if "WARNING" in line:
                    logger.warning(f"[yt-dlp] {line}")
                    if message_callback:
                        message_callback(line, "warning")
                elif "[download]" in line:
                    logger.debug(f"[yt-dlp] {line}")

            # 處理最後的錯誤緩衝（如果循環結束時還有未保存的錯誤）
            if error_buffer:
                full_error = " ".join(error_buffer)
                logger.error(f"[yt-dlp] {full_error}")
                collected_errors.append(full_error)
                if message_callback:
                    message_callback(full_error, "error")

            # 等待完成
            return_code = process.wait()

            # 等待檔案系統完成寫入（Windows 可能需要額外時間）
            import time

            logger.debug(f"[yt-dlp] Waiting for filesystem to sync...")
            time.sleep(0.5)  # 500ms

            # 無論 return_code，都嘗試查找輸出文件（帶重試機制）
            # 原因：yt-dlp 可能因為警告（如 n challenge）返回非零退出碼，但檔案已成功下載
            # 優先在指定的 output_path 搜尋，找不到再搜尋整個 downloads_root
            max_retries = 5
            file_path = None

            for attempt in range(max_retries):
                file_path = self._find_output_file(output_path, video_id)
                if not file_path:
                    file_path = self._find_output_file(downloads_root, video_id)

                if file_path:
                    if attempt > 0:
                        logger.debug(f"[yt-dlp] File found on attempt {attempt + 1}")
                    break

                if attempt < max_retries - 1:
                    logger.debug(
                        f"[yt-dlp] File not found, retry {attempt + 1}/{max_retries}"
                    )
                    time.sleep(0.2)  # 每次等待 200ms

            if file_path:
                file_size = file_path.stat().st_size

                # [2026-02-07] 檔案必須 > 0 bytes 才算成功
                if file_size == 0:
                    logger.warning(f"[yt-dlp] File found but 0 bytes: {video_id}")
                    error_msg = (
                        collected_errors[-1]
                        if collected_errors
                        else "Downloaded file is 0 bytes"
                    )
                    return {
                        "success": False,
                        "video_id": video_id,
                        "error": error_msg,
                        "yt_error": error_msg,
                    }

                if return_code != 0:
                    logger.warning(
                        f"[yt-dlp] Non-zero exit ({return_code}) but file found: {video_id}"
                    )

                # 檔案存在且 > 0 bytes，傳遞錯誤訊息給 ErrorHandler 判斷
                return {
                    "success": True,
                    "video_id": video_id,
                    "file_path": str(file_path),
                    "file_size": file_size,
                    "yt_error": collected_errors[-1] if collected_errors else None,
                }
            else:
                # 檔案不存在才是真正的失敗
                if return_code == 0:
                    logger.warning(
                        f"[yt-dlp] Exit 0 but output file not found: {video_id}"
                    )
                else:
                    logger.error(
                        f"[yt-dlp] Download failed: {video_id} (return code: {return_code})"
                    )

                # 使用收集的錯誤訊息（讓 ErrorHandler 能正確分類並觸發節點切換）
                error_msg = (
                    collected_errors[-1]
                    if collected_errors
                    else f"Output file not found (exit code: {return_code})"
                )

                return {"success": False, "video_id": video_id, "error": error_msg}

        except subprocess.TimeoutExpired:
            logger.error(f"[yt-dlp] Download timeout: {video_id}")
            return {"success": False, "video_id": video_id, "error": "Download timeout"}
        except Exception as e:
            logger.error(f"[yt-dlp] Download exception {video_id}: {e}", exc_info=True)
            return {"success": False, "video_id": video_id, "error": str(e)}

    def _build_command(self, task: Dict[str, Any]) -> list:
        """
        構建 yt-dlp 命令（支援影片/音訊模式）

        Args:
            task: 任務配置

        Returns:
            命令列表
        """
        options = task.get("ytdlp_options", {})
        download_type = task.get("download_type", "video")

        # 取得 downloads 根目錄
        downloads_root = Path(
            self.config.get("download", {}).get("output_path", "./downloads")
        )

        # 向後相容：支援 category 或 output_path
        # 新版：task['category'] = "健康醫療"（只有分類名稱）
        # 舊版：task['output_path'] = "downloads/健康醫療"（完整路徑）
        if "category" in task:
            category = task["category"]
            output_path = downloads_root / category
        else:
            # 向後相容：舊版 task 格式
            output_path = Path(task["output_path"])

        ytdlp_path = self.config.get("paths", {}).get("ytdlp", "yt-dlp")
        cmd = [ytdlp_path, "--newline"]

        # 啟用遠端 EJS 組件（解決 YouTube n challenge 問題）
        cmd.extend(["--remote-components", "ejs:github"])

        # 指定 Node.js runtime 路徑（用於 JS challenge solving）
        node_path = self.config.get("cookies", {}).get(
            "node_path", "./tools/bin/node.exe"
        )
        if node_path:
            cmd.extend(["--js-runtimes", f"node:{node_path}"])
            logger.debug(f"[yt-dlp] Using Node.js runtime: {node_path}")

        # 添加代理設定（只從環境變數讀取，由 NetworkService 注入）
        # 設計：VPN 沒準備好時用本地網路，準備好後自動切換
        import os

        proxy_url = os.environ.get("HTTP_PROXY") or os.environ.get("http_proxy")
        if proxy_url:
            cmd.extend(["--proxy", proxy_url])
            logger.debug(f"[yt-dlp] Using proxy: {proxy_url}")
        else:
            logger.debug("[yt-dlp] No proxy, using direct connection")

        # 根據下載類型決定格式選項
        if download_type == "audio" or options.get("extract_audio"):
            # 音訊模式
            cmd.extend(["-x"])  # 提取音訊
            cmd.extend(["--audio-format", options.get("audio_format", "mp3")])
            cmd.extend(["--audio-quality", str(options.get("audio_quality", "192"))])
            logger.debug(f"[yt-dlp] Audio mode: {options.get('audio_format', 'mp3')}")
        else:
            # 影片模式 - 使用官方推薦的寬鬆格式選擇（避免 "format not available" 錯誤）
            # bv* = 最佳影片（包含已合併的格式）
            # ba = 最佳音訊
            # /b = 回退到最佳合併格式
            default_format = "bv*[ext=mp4]+ba[ext=m4a]/bv*+ba/b[ext=mp4]/b"
            cmd.extend(["--format", options.get("format", default_format)])
            cmd.extend(
                ["--merge-output-format", options.get("merge_output_format", "mp4")]
            )

            # 添加格式排序（優先選擇穩定的格式，限制最高解析度避免問題）
            cmd.extend(["--format-sort", "res:1080,ext:mp4:m4a,codec:h264"])

        # ========== YouTube Client 選擇（避免 SABR 403 錯誤）==========
        # [2026-02-07] 預設使用 Android client 避免 SABR streaming 問題
        # 如果遇到兒童影片或其他錯誤，會降級到 web client 重試
        use_web_client = options.get("use_web_client", False)
        if not use_web_client:
            cmd.extend(["--extractor-args", "youtube:player_client=android"])
            logger.debug("[yt-dlp] Using Android client to avoid SABR issues")
        else:
            logger.debug("[yt-dlp] Using Web client (fallback mode)")

        # SponsorBlock 選項（移除贊助片段）
        if options.get("sponsorblock_remove"):
            cmd.extend(["--sponsorblock-remove", options["sponsorblock_remove"]])

        # 限速選項（防止被 YouTube 限流）
        if options.get("throttled_rate"):
            cmd.extend(["--throttled-rate", options["throttled_rate"]])

        # ========== 路徑設定（修復臨時檔案嵌套問題）==========
        # 設計：TaskBuilder 只返回分類名稱（如 "健康醫療"）
        # YtdlpWrapper 在方法開頭重新組裝完整路徑（downloads_root / category）
        # 這樣確保路徑計算一致，避免嵌套問題
        temp_dir = downloads_root / ".temp"
        temp_dir.mkdir(parents=True, exist_ok=True)

        # 設定 home 和 temp 路徑
        cmd.extend(["--paths", f"home:{downloads_root}"])
        cmd.extend(["--paths", "temp:.temp"])

        # 計算相對於 downloads_root 的輸出路徑
        # 因為 output_path 已經在方法開頭重新組裝為 downloads_root / category
        # 所以 relative_to() 一定會成功，不需要 try-except fallback
        relative_output = output_path.relative_to(downloads_root)

        # 輸出模板（相對於 home 路徑）
        outtmpl = options.get("outtmpl", "%(title).100B [%(id)s].%(ext)s")
        cmd.extend(["--output", str(relative_output / outtmpl)])

        # 重試設置（網路不穩時不輕易放棄）
        cmd.extend(["--retries", str(options.get("retries", 10))])
        cmd.extend(["--fragment-retries", str(options.get("fragment_retries", 50))])
        cmd.extend(["--socket-timeout", str(options.get("socket_timeout", 60))])
        cmd.append("--no-abort-on-error")  # 不因單一錯誤中止

        # Windows 相容性選項（防止 WinError 5/32 檔案鎖定問題）
        cmd.append("--no-part")  # 不使用 .part 暫存檔，直接寫入最終檔案
        cmd.append("--windows-filenames")  # 自動處理 Windows 不支援的字元（: ? * 等）
        cmd.extend(
            ["--file-access-retries", "10"]
        )  # 檔案存取失敗時重試 10 次（解決 WinError 5）

        # 元數據（嵌入到 MP4/MP3，不產生額外檔案）
        cmd.append("--embed-thumbnail")
        cmd.append("--embed-metadata")

        # 字幕（僅影片模式）- 下載並嵌入到 MP4
        if download_type != "audio":
            cmd.append("--embed-subs")  # 嵌入字幕到 MP4（自動下載、嵌入、刪除）
            cmd.append("--embed-chapters")  # 嵌入章節
            if options.get("subtitleslangs"):
                cmd.extend(["--sub-langs", ",".join(options["subtitleslangs"])])

        # 下載歸檔
        if options.get("download_archive"):
            cmd.extend(["--download-archive", options["download_archive"]])

        # 速度限制
        if options.get("ratelimit"):
            cmd.extend(["--limit-rate", str(options["ratelimit"])])

        # ========== 速率控制（防止被封鎖）==========
        # 從配置讀取參數，使用安全的預設值
        sleep_interval = self.rate_control.get("sleep_interval", 5)
        max_sleep_interval = self.rate_control.get("max_sleep_interval", 30)
        sleep_requests = self.rate_control.get("sleep_requests", 3)
        sleep_subtitles = self.rate_control.get("sleep_subtitles", 5)
        enable_jitter = self.rate_control.get("enable_jitter", True)
        jitter_factor = self.rate_control.get("jitter_factor", 0.3)

        # 應用隨機抖動（模擬人類行為）
        if enable_jitter:
            sleep_interval = int(add_jitter(sleep_interval, jitter_factor))
            max_sleep_interval = int(add_jitter(max_sleep_interval, jitter_factor))
            sleep_requests = int(add_jitter(sleep_requests, jitter_factor))
            sleep_subtitles = int(add_jitter(sleep_subtitles, jitter_factor))

        # 確保最小值
        sleep_interval = max(1, sleep_interval)
        max_sleep_interval = max(sleep_interval + 1, max_sleep_interval)
        sleep_requests = max(1, sleep_requests)
        sleep_subtitles = max(1, sleep_subtitles)

        cmd.extend(["--sleep-interval", str(sleep_interval)])
        cmd.extend(["--max-sleep-interval", str(max_sleep_interval)])
        cmd.extend(["--sleep-requests", str(sleep_requests)])
        cmd.extend(["--sleep-subtitles", str(sleep_subtitles)])  # 重要！字幕下載延遲

        logger.debug(
            f"[yt-dlp] Rate control: sleep={sleep_interval}-{max_sleep_interval}s, "
            f"requests={sleep_requests}s, subtitles={sleep_subtitles}s"
        )

        # ========== Auth 參數（Cookies + PO Token）==========
        # D2 修復：使用單例化的 AuthManager
        if self._auth_manager is None:
            from .auth.manager import AuthManager

            self._auth_manager = AuthManager(self.config)

        auth_params = self._auth_manager.get_auth_params()
        if auth_params:
            cmd.extend(auth_params)
            logger.debug(f"[yt-dlp] Auth params: {auth_params}")

        # URL
        cmd.append(task["url"])

        return cmd

    def _parse_progress(self, line: str, video_id: str) -> Optional[Dict[str, Any]]:
        """
        解析進度輸出

        Args:
            line: 輸出行
            video_id: 影片 ID

        Returns:
            進度字典
        """
        match = self.progress_regex.search(line)

        if match:
            return {
                "video_id": video_id,
                "percent": float(match.group("percent")),
                "total": match.group("total"),
                "speed": match.group("speed"),
            }

        return None

    def _find_output_file(self, output_dir: Path, video_id: str) -> Optional[Path]:
        """
        查找輸出文件（必須精確匹配 video_id）

        修復：移除備用搜尋邏輯，避免找到錯誤的檔案

        Args:
            output_dir: 輸出目錄
            video_id: 影片 ID

        Returns:
            文件路徑（精確匹配）或 None
        """
        # 支援的副檔名（影片 + 音訊）
        supported_extensions = [
            ".mp4",
            ".mkv",
            ".webm",
            ".avi",
            ".mov",  # 影片
            ".mp3",
            ".m4a",
            ".flac",
            ".wav",
            ".opus",
            ".aac",  # 音訊
        ]

        # 添加搜尋開始日誌
        logger.debug(f"[yt-dlp] Searching: {output_dir} for video_id=[{video_id}]")
        logger.debug(f"[yt-dlp] Pattern: **/*{video_id}*")

        # 精確查找包含 [video_id] 的文件（遞迴搜尋子目錄）
        # 格式必須是 "標題 [video_id].ext"
        # 修復：不使用 [] 在 glob pattern 中（會被當作字符集合）
        for file in output_dir.glob(f"**/*{video_id}*"):
            logger.debug(f"[yt-dlp] Checking candidate: {file.name}")
            if file.suffix.lower() in supported_extensions:
                # 雙重驗證：確保檔名確實包含 [video_id]
                if f"[{video_id}]" in file.name:
                    logger.debug(f"[yt-dlp] ✓ Found output file: {file}")
                    return file

        # 不使用備用搜尋！避免找到錯誤的檔案
        logger.warning(f"[yt-dlp] Output file not found for {video_id} in {output_dir}")
        return None

"""
Download Executor - 下載執行器
管理下載工作池和任務執行

優化整合：
- ErrorHandler: 錯誤分類與重試邏輯
- ProgressTracker: 進度追蹤與資料庫更新
- UI: VIP 面板與摘要顯示
"""

import logging
import threading
import time
from typing import Dict, Any, Optional
from concurrent.futures import ThreadPoolExecutor, Future
from pathlib import Path

from .ytdlp_wrapper import YtdlpWrapper
from .ui import DownloadUI
from .completion import CompletionHandler
from .error_handler import ErrorHandler
from .progress_tracker import ProgressTracker
from core.event_bus import event_bus, EventType
from core.repositories import QueueRepository

logger = logging.getLogger(__name__)


class DownloadExecutor:
    """下載執行器"""

    def __init__(self, config: Dict[str, Any], database, network_service=None):
        """
        初始化下載執行器

        Args:
            config: 配置字典
            database: 資料庫實例
            network_service: 網路服務實例（V2 優化：用於節點切換回調）
        """
        self.config = config
        self.db = database
        self.network_service = network_service  # V2: 網路服務引用

        self.max_workers = config.get("download", {}).get("max_concurrent", 3)
        self.executor = ThreadPoolExecutor(
            max_workers=self.max_workers, thread_name_prefix="Downloader"
        )

        # 核心元件
        self.ytdlp = YtdlpWrapper(config)
        self.ui = DownloadUI(config)
        self.completion_handler = CompletionHandler(config, database)

        # 初始化 Repository（DAO 層）
        self._queue_repo = QueueRepository(database)

        # V2: 整合 ErrorHandler 和 ProgressTracker，設置網路錯誤回調
        self.error_handler = ErrorHandler(
            config, database, on_network_error=self._handle_network_error
        )
        self.progress_tracker = ProgressTracker(database)

        self.active_downloads: Dict[str, Future] = {}
        self._downloads_lock = threading.Lock()  # 線程安全：保護 active_downloads

        # 進度節流：記錄每個任務的上次更新百分比
        self._last_progress: Dict[str, float] = {}
        self._progress_lock = threading.Lock()  # 線程安全：保護 _last_progress

        # 下載統計
        self._stats_lock = threading.Lock()  # 線程安全：保護 _stats
        self._stats = {
            "total": 0,
            "completed": 0,
            "failed": 0,
            "retried": 0,
            "rate_limited": 0,  # 追蹤被限流次數
        }

        # 關閉標誌（Fix Bug #6, #7）
        self._shutdown_flag = False
        self._shutdown_lock = threading.Lock()

    def submit_download(self, task: Dict[str, Any]) -> Optional[Future]:
        """
        提交下載任務

        Args:
            task: 任務配置

        Returns:
            Future 對象
        """
        video_id = task["video_id"]

        with self._downloads_lock:
            if video_id in self.active_downloads:
                logger.warning(f"[Executor] Task already running: {video_id}")
                return None

            logger.info(f"[Executor] Submitting download task: {video_id}")

            # 更新資料庫狀態
            self._update_task_status(video_id, "processing")

            # 提交到執行器
            future = self.executor.submit(self.download_worker, task)
            self.active_downloads[video_id] = future

        # 添加完成回調
        future.add_done_callback(lambda f: self._on_download_complete(video_id, f))

        # 添加到 UI
        self.ui.add_download(video_id, task.get("title", video_id))

        # 發送事件
        event_bus.publish(
            EventType.DOWNLOAD_STARTED,
            {"video_id": video_id, "title": task.get("title", "")},
        )

        return future

    def download_worker(self, task: Dict[str, Any]) -> Dict[str, Any]:
        """
        下載工作單元（含錯誤處理與重試邏輯）

        Args:
            task: 任務配置

        Returns:
            下載結果
        """
        video_id = task["video_id"]
        retry_count = 0
        current_task = task.copy()

        # 顯示 VIP 面板（如果是 VIP 任務）
        if task.get("source") == "vip" or task.get("priority", 0) >= 90:
            self.ui.display_vip_panel(task)

        while True:
            try:
                logger.info(
                    f"[Executor] Starting download: {video_id} (attempt {retry_count + 1})"
                )

                # 執行下載
                result = self.ytdlp.download(
                    current_task, self._progress_callback, self._message_callback
                )

                if result["success"]:
                    logger.info(f"[Executor] Download completed, verifying: {video_id}")

                    # 處理完成（包含檔案驗證）
                    completion_result = self.completion_handler.handle_completion(
                        video_id, result, task
                    )

                    # 檢查驗證結果 - 如果驗證失敗，觸發重試
                    if not completion_result.get("success"):
                        logger.warning(
                            f"[Executor] File verification failed: {video_id}"
                        )

                        # [2026-02-07] 優先使用 yt-dlp 原始錯誤，讓 ErrorHandler 正確分類
                        # 例如 FORMAT 錯誤可觸發 client fallback
                        error_for_handler = (
                            result.get("yt_error")
                            or completion_result.get("error")
                            or "File verification failed"
                        )

                        # 使用 ErrorHandler 處理驗證失敗
                        error_result = self.error_handler.handle_error(
                            video_id=video_id,
                            error=error_for_handler,
                            retry_count=retry_count,
                            task=current_task,
                        )

                        if error_result.get("should_retry"):
                            retry_count = error_result.get(
                                "retry_count", retry_count + 1
                            )
                            with self._stats_lock:
                                self._stats["retried"] += 1

                            # [2026-02-07] Client 降級（Android -> Web）
                            if error_result.get("client_fallback"):
                                if "ytdlp_options" not in current_task:
                                    current_task["ytdlp_options"] = {}
                                current_task["ytdlp_options"]["use_web_client"] = True
                                logger.info(
                                    f"[Executor] Client fallback to web for: {video_id}"
                                )

                            logger.info(
                                f"[Executor] Retrying after verification failure: {video_id}"
                            )
                            continue  # 重試下載
                        else:
                            # 不可重試，返回失敗
                            logger.error(
                                f"[Executor] Verification failed, no retry: {video_id}"
                            )
                            with self._stats_lock:
                                self._stats["failed"] += 1
                            return {
                                "success": False,
                                "video_id": video_id,
                                "error": completion_result.get(
                                    "error", "File verification failed"
                                ),
                                "error_type": "verification_failed",
                            }

                    # 驗證成功
                    logger.info(f"[Executor] Verified successfully: {video_id}")
                    with self._stats_lock:
                        self._stats["completed"] += 1

                    # V2: 記錄下載成功到節點統計
                    if self.network_service:
                        self.network_service.record_download_success()

                    # 清除進度追蹤
                    self.progress_tracker.clear_progress(video_id)

                    return result
                else:
                    # 使用 ErrorHandler 處理錯誤
                    error_msg = result.get("error", "Unknown error")
                    error_result = self.error_handler.handle_error(
                        video_id=video_id,
                        error=error_msg,
                        retry_count=retry_count,
                        task=current_task,
                    )

                    if error_result.get("should_retry"):
                        retry_count = error_result.get("retry_count", retry_count + 1)
                        with self._stats_lock:
                            self._stats["retried"] += 1

                        # 追蹤限流次數
                        if error_result.get("rate_limited"):
                            with self._stats_lock:
                                self._stats["rate_limited"] += 1
                                logger.warning(
                                    f"[Executor] ⚠️ Rate limited count: {self._stats['rate_limited']}"
                                )

                        # 格式降級
                        if error_result.get("downgrade_format"):
                            current_task = self.error_handler.downgrade_format(
                                current_task
                            )
                            logger.info(f"[Executor] Format downgraded for: {video_id}")

                        # [2026-02-07] Client 降級（Android -> Web）
                        if error_result.get("client_fallback"):
                            if "ytdlp_options" not in current_task:
                                current_task["ytdlp_options"] = {}
                            current_task["ytdlp_options"]["use_web_client"] = True
                            logger.info(
                                f"[Executor] Client fallback to web for: {video_id}"
                            )

                        continue  # 重試
                    else:
                        # 不可重試，返回失敗
                        logger.error(
                            f"[Executor] Download failed (no retry): {video_id}"
                        )
                        with self._stats_lock:
                            self._stats["failed"] += 1
                        # 確保 error_type 被傳遞到 _on_download_complete
                        if "error_type" not in result:
                            result["error_type"] = error_result.get(
                                "error_type", "unknown"
                            )
                        return result

            except Exception as e:
                logger.error(
                    f"[Executor] Download exception {video_id}: {e}", exc_info=True
                )

                # 使用 ErrorHandler 處理異常
                error_result = self.error_handler.handle_error(
                    video_id=video_id, error=str(e), retry_count=retry_count
                )

                if error_result.get("should_retry"):
                    retry_count = error_result.get("retry_count", retry_count + 1)
                    with self._stats_lock:
                        self._stats["retried"] += 1
                    continue
                else:
                    with self._stats_lock:
                        self._stats["failed"] += 1
                    return {
                        "success": False,
                        "error": str(e),
                        "video_id": video_id,
                        "error_type": error_result.get("error_type", "unknown"),
                    }

    def _progress_callback(self, progress: Dict[str, Any]) -> None:
        """
        進度回調（整合 ProgressTracker，含節流機制）

        Args:
            progress: 進度信息
        """
        video_id = progress.get("video_id")
        percent = progress.get("percent", 0)

        # 使用 ProgressTracker 追蹤進度（內部有 10% 節流）
        self.progress_tracker.track_download(video_id, progress)

        # UI 節流：只在百分比整數部分變化時更新
        with self._progress_lock:
            last_percent = self._last_progress.get(video_id)

            # 首次更新或整數部分變化才更新
            should_update = last_percent is None or int(percent) > int(last_percent)

            if should_update:
                self._last_progress[video_id] = percent

        if should_update:
            self.ui.update_progress(video_id, progress)

            # 發送進度事件（也節流）
            event_bus.publish(EventType.DOWNLOAD_PROGRESS, progress)

    def _message_callback(self, message: str, msg_type: str) -> None:
        """
        訊息回調（顯示 ERROR/警告在進度條上方）

        Args:
            message: 訊息內容
            msg_type: 訊息類型 ('error' 或 'warning')
        """
        if msg_type == "error":
            self.ui.print_message(f"[red]✗ {message}[/red]")
        elif msg_type == "warning":
            self.ui.print_message(f"[yellow]⚠ {message}[/yellow]")

    def _handle_network_error(self, error_type: str) -> None:
        """
        V2 優化：網路錯誤回調，觸發節點切換

        Args:
            error_type: 錯誤類型（network, timeout 等）
        """
        if self.network_service:
            logger.info(
                f"[Executor] Network error callback: {error_type}, triggering node switch"
            )
            self.network_service.switch_on_failure(error_type)

    def _on_download_complete(self, video_id: str, future: Future) -> None:
        """
        下載完成回調

        Args:
            video_id: 影片 ID
            future: Future 對象
        """
        # 檢查是否正在關閉（Fix Bug #6, #7）
        with self._shutdown_lock:
            if self._shutdown_flag:
                logger.debug(
                    f"[Executor] Ignoring callback during shutdown: {video_id}"
                )
                return  # 忽略回調，避免：
                # 1. 資料庫事務競爭（Bug #6）
                # 2. 訪問已關閉資源（Bug #7）

        # 從活躍列表移除（線程安全）
        with self._downloads_lock:
            if video_id in self.active_downloads:
                del self.active_downloads[video_id]

        # 從 UI 移除
        self.ui.remove_download(video_id)

        # 清除進度追蹤和節流記錄（線程安全）
        self.progress_tracker.clear_progress(video_id)
        with self._progress_lock:
            if video_id in self._last_progress:
                del self._last_progress[video_id]

        try:
            result = future.result()

            if result["success"]:
                self._update_task_status(video_id, "completed")

                event_bus.publish(
                    EventType.DOWNLOAD_COMPLETED,
                    {
                        "video_id": video_id,
                        "file_path": result.get("file_path"),
                        "file_size": result.get("file_size"),
                    },
                )
            else:
                # 根據 error_type 決定 status（永久失敗 vs 可重試失敗）
                error_type = result.get("error_type", "")
                permanent_types = ["unavailable", "private", "membership", "copyright"]

                if error_type in permanent_types:
                    self._update_task_status(video_id, "unavailable")
                    logger.info(
                        f"[Executor] Marked as unavailable: {video_id} ({error_type})"
                    )
                elif error_type == "premieres":
                    # Premieres 預告片：標記狀態並記錄時間戳（只記錄第一次）
                    self._update_task_status(video_id, "premieres")

                    # D3 修復：使用 DAO 層
                    is_first_time = self._queue_repo.mark_as_premieres(
                        video_id, int(time.time())
                    )
                    if is_first_time:
                        logger.info(
                            f"[Executor] Marked as premieres (first time, will retry after 24h): {video_id}"
                        )
                    else:
                        logger.info(
                            f"[Executor] Premieres retry failed, keeping original timestamp: {video_id}"
                        )
                else:
                    self._update_task_status(video_id, "failed")

                event_bus.publish(
                    EventType.DOWNLOAD_FAILED,
                    {
                        "video_id": video_id,
                        "error": result.get("error"),
                        "error_type": error_type,
                    },
                )

        except Exception as e:
            logger.error(f"[Executor] Failed to process completion callback: {e}")
            self._update_task_status(video_id, "failed")

    def get_stats(self) -> Dict[str, Any]:
        """
        獲取下載統計（線程安全）

        Returns:
            統計資訊
        """
        with self._stats_lock:
            stats_copy = self._stats.copy()
        with self._downloads_lock:
            active_count = len(self.active_downloads)
        return {**stats_copy, "active": active_count}

    def display_summary(self) -> None:
        """顯示下載摘要"""
        with self._stats_lock:
            stats_copy = self._stats.copy()
        self.ui.display_summary(stats_copy)

    def get_active_count(self) -> int:
        """
        獲取活躍下載數量（線程安全）

        Returns:
            活躍下載數量
        """
        with self._downloads_lock:
            return len(self.active_downloads)

    def _update_task_status(self, video_id: str, status: str) -> None:
        """
        更新任務狀態

        Args:
            video_id: 影片 ID
            status: 狀態
        """
        try:
            self._queue_repo.update_status(video_id, status)
        except Exception as e:
            logger.error(f"[Executor] Failed to update status: {e}")

    def shutdown(self, wait: bool = False) -> None:
        """
        關閉執行器（Fix Bug #3, #6, #7）

        Args:
            wait: 是否等待任務完成（預設 False，直接關閉）
        """
        logger.info("[Executor] Shutting down download executor...")

        # 1. 設置關閉標誌（Fix Bug #6, #7：防止回調執行）
        with self._shutdown_lock:
            self._shutdown_flag = True

        # 2. 強制關閉，不等待任務完成，避免掛起（Fix Bug #3）
        self.executor.shutdown(wait=False, cancel_futures=True)

        logger.info("[Executor] Download executor stopped")

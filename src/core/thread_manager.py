"""
[SPEC 03] Thread Manager - 執行緒管理器
管理系統所有後台執行緒
"""

import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from typing import Dict, Any

logger = logging.getLogger(__name__)


class SystemThreads:
    """系統執行緒管理器"""

    def __init__(self, config: Dict[str, Any]):
        """
        初始化執行緒管理器

        Args:
            config: 系統配置
        """
        self.config = config
        self.shutdown_event = threading.Event()

        # 執行緒池
        self.download_executor = None
        self._executor_count = 0  # 追蹤已啟動的執行緒池數量

    def start_all(self) -> bool:
        """
        啟動所有執行緒

        Returns:
            是否成功啟動
        """
        logger.info("[ThreadManager] Starting all threads...")

        try:
            # 啟動下載執行緒池
            self._start_download_executor()

            logger.info(
                f"[ThreadManager] ✓ Started {self._executor_count} thread pools"
            )
            return True

        except Exception as e:
            logger.error(f"[ThreadManager] ✗ Start failed | error={e}", exc_info=True)
            return False

    def _start_download_executor(self):
        """啟動下載執行執行緒池"""
        max_workers = self.config.get("download", {}).get("max_concurrent", 3)

        self.download_executor = ThreadPoolExecutor(
            max_workers=max_workers, thread_name_prefix="Downloader"
        )

        self._executor_count += 1
        logger.info(
            f"[ThreadManager] ✓ Download thread pool started | workers={max_workers}"
        )

    def shutdown_all(self):
        """關閉所有執行緒"""
        logger.info("[ThreadManager] Shutting down all threads...")

        self.shutdown_event.set()

        # 關閉下載執行緒池
        if self.download_executor:
            logger.info("[ThreadManager] Shutting down download thread pool...")
            self.download_executor.shutdown(wait=True, cancel_futures=False)
            logger.info("[ThreadManager] ✓ Download thread pool closed")

        logger.info("[ThreadManager] ✓ All threads closed")

    def is_running(self) -> bool:
        """
        檢查執行緒是否正在運行

        Returns:
            是否運行中
        """
        return not self.shutdown_event.is_set()

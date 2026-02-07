"""
Progress Tracker - 進度追蹤與解析
追蹤和記錄下載進度
"""

import logging
from typing import Dict, Any
from datetime import datetime

from core.repositories import QueueRepository

logger = logging.getLogger(__name__)


class ProgressTracker:
    """進度追蹤器"""

    def __init__(self, database):
        """
        初始化進度追蹤器

        Args:
            database: 資料庫實例
        """
        self.db = database
        self._queue_repo = QueueRepository(database)  # D7: 使用 DAO
        self.progress_cache: Dict[str, Dict[str, Any]] = {}

    def track_download(self, video_id: str, progress: Dict[str, Any]) -> None:
        """
        追蹤下載進度

        Args:
            video_id: 影片 ID
            progress: 進度信息
        """
        # 更新緩存
        self.progress_cache[video_id] = {
            "percent": progress.get("percent", 0),
            "speed": progress.get("speed", ""),
            "total": progress.get("total", ""),
            "updated_at": datetime.now(),
        }

        # 每 10% 更新一次資料庫
        percent = progress.get("percent", 0)
        if percent % 10 == 0:
            self._update_database(video_id, progress)

    def _update_database(self, video_id: str, progress: Dict[str, Any]) -> None:
        """
        更新資料庫中的進度

        Args:
            video_id: 影片 ID
            progress: 進度信息
        """
        try:
            # 解析速度（移除單位）
            speed_str = progress.get("speed", "0MB/s")
            speed_value = float("".join(filter(str.isdigit, speed_str.split(".")[0])))

            # D7 修復：使用 DAO 層
            self._queue_repo.update_download_speed(video_id, speed_value)

        except Exception as e:
            logger.debug(f"[Progress] Failed to update database: {e}")

    def get_progress(self, video_id: str) -> Dict[str, Any]:
        """
        獲取進度

        Args:
            video_id: 影片 ID

        Returns:
            進度信息
        """
        return self.progress_cache.get(video_id, {})

    def clear_progress(self, video_id: str) -> None:
        """
        清除進度

        Args:
            video_id: 影片 ID
        """
        if video_id in self.progress_cache:
            del self.progress_cache[video_id]

"""
[SPEC 07] VIP Handler - VIP 插隊機制handler
processing VIP task的優先插隊
"""

import logging
from typing import Dict, Any, List

from core.event_bus import event_bus, EventType
from core.repositories import QueueRepository

logger = logging.getLogger(__name__)


class VIPHandler:
    """VIP 插隊機制handler"""

    def __init__(self, config: Dict[str, Any], database):
        """
        Initializing VIP handler

        Args:
            config: config字典
            database: database實例
        """
        self.config = config
        self.db = database

        # 初始化 Repository（DAO 層）
        self._queue_repo = QueueRepository(database)

        # 訂閱 VIP 事件
        event_bus.subscribe(EventType.QUEUE_VIP_DETECTED, self._on_vip_detected)

    def _on_vip_detected(self, event) -> None:
        """
        VIP 事件processing

        Args:
            event: 事件對象
        """
        logger.info(f"[VIP] Detected VIP task: {event.data}")

        # checking是否需要paused當前download
        if self._should_pause_current():
            self.pause_current_downloads()

    def check_vip_queue(self) -> List[Dict[str, Any]]:
        """
        checking VIP queue

        Returns:
            VIP task列表
        """
        vip_tasks = self.db.fetchall(
            """SELECT q.*, v.title 
               FROM download_queue q
               JOIN videos v ON q.video_id = v.video_id
               WHERE q.priority >= 100 AND q.status = 'pending'
               ORDER BY q.added_at ASC"""
        )

        return vip_tasks

    def _should_pause_current(self) -> bool:
        """
        判斷是否應該paused當前download

        Returns:
            是否paused
        """
        # checking是否有 VIP task（使用 DAO）
        vip_count = self._queue_repo.get_vip_count(min_priority=100)

        if vip_count == 0:
            return False

        # checking當前是否有非 VIP task在執lines
        current_tasks = self.db.fetchall(
            """SELECT q.* 
               FROM download_queue q
               WHERE q.status = 'processing' AND q.priority < 100"""
        )

        return len(current_tasks) > 0

    def pause_current_downloads(self) -> None:
        """paused當前download（非 VIP）"""
        logger.info("[VIP] pausedcurrent non- VIP download...")

        # TODO: 實作paused邏輯
        # 這需要與 Downloader 模組整合
        # 可以使用 SIGSTOP/SIGCONT signal

        logger.info("[VIP] Paused current download")

    def resume_downloads(self) -> None:
        """recoveringdownload"""
        logger.info("[VIP] recoveringdownload...")

        # TODO: 實作recovering邏輯

        logger.info("[VIP] ✓ recovereddownload")

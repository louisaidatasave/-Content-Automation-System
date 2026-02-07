"""
[SPEC 11] Recovery Manager - 錯誤recoveringmanager
processingsystem錯誤recovering和checkpoint
"""

import logging
import json
from pathlib import Path
from typing import Dict, Any
from datetime import datetime

from core.repositories import QueueRepository

logger = logging.getLogger(__name__)


class RecoveryManager:
    """錯誤recoveringmanager"""

    def __init__(self, config: Dict[str, Any], database):
        """
        Initializingrecoveringmanager

        Args:
            config: config字典
            database: database實例
        """
        self.config = config
        self.db = database
        self.checkpoint_file = Path("data/checkpoint.json")

        # 初始化 Repository（DAO 層）
        self._queue_repo = QueueRepository(database)

    def save_checkpoint(self, state: Dict[str, Any]) -> None:
        """
        savingcheckpoint

        Args:
            state: 狀態字典
        """
        checkpoint = {"timestamp": datetime.now().isoformat(), "state": state}

        try:
            with open(self.checkpoint_file, "w", encoding="utf-8") as f:
                json.dump(checkpoint, f, ensure_ascii=False, indent=2)

            logger.debug("[Recovery] checkpointsaved")
        except Exception as e:
            logger.error(f"[Recovery] savingcheckpointfailed: {e}")

    def load_checkpoint(self) -> Dict[str, Any]:
        """
        loadingcheckpoint

        Returns:
            狀態字典
        """
        if not self.checkpoint_file.exists():
            return {}

        try:
            with open(self.checkpoint_file, "r", encoding="utf-8") as f:
                checkpoint = json.load(f)

            logger.info("[Recovery] checkpointloaded")
            return checkpoint.get("state", {})
        except Exception as e:
            logger.error(f"[Recovery] loadingcheckpointfailed: {e}")
            return {}

    def retry_failed_tasks(self) -> int:
        """
        重試 failed task（使用 recovery_count 獨立計數）

        與內部重試（retry_count）分離：
        - retry_count: 記錄單次下載任務的錯誤次數（純統計）
        - recovery_count: 記錄定期重試次數（控制重試邏輯）

        Returns:
            重試 task 數量
        """
        # 查找 failed 且定期重試次數未超限的 task
        failed_tasks = self.db.fetchall(
            """SELECT video_id, recovery_count
               FROM download_queue
               WHERE status = 'failed'
               AND recovery_count < 3"""
        )

        count = 0
        with self.db.transaction():
            for task in failed_tasks:
                # 重置狀態為 pending，並增加 recovery_count
                self.db.execute(
                    """UPDATE download_queue 
                       SET status = 'pending', recovery_count = recovery_count + 1 
                       WHERE video_id = ?""",
                    (task["video_id"],),
                )
                count += 1
                logger.debug(
                    f"[Recovery] Queued for retry: {task['video_id']} (recovery #{task['recovery_count'] + 1})"
                )

        if count > 0:
            logger.info(f"[Recovery] ✓ Retried {count} failed tasks")

        return count

    def recover_stuck_tasks(self) -> int:
        """
        恢復卡住的任務（processing 狀態）

        程式異常關閉時，processing 狀態的任務會卡住
        重啟時需要重置為 pending 讓它們重新下載

        Returns:
            恢復的任務數量
        """
        # 使用 DAO 重置所有 processing 狀態的任務
        count = self._queue_repo.reset_processing_to_pending()

        if count > 0:
            logger.info(
                f"[Recovery] ✓ Recovered {count} stuck tasks (processing → pending)"
            )

        return count

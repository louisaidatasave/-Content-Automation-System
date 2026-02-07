"""
[SPEC 10] Cleaner - cleanupjob
cleanuptemporary文件、oldrecords和maintenancedatabase
"""

import logging
from pathlib import Path
from typing import Dict, Any
from datetime import datetime, timedelta
import shutil

from core.repositories import QueueRepository, WatchHistoryRepository

logger = logging.getLogger(__name__)


class Cleaner:
    """cleanup器"""

    def __init__(self, config: Dict[str, Any], database):
        """
        Initializingcleanup器

        Args:
            config: config字典
            database: database實例
        """
        self.config = config
        self.db = database
        self.cleanup_config = config.get("cleanup", {})

        # 初始化 Repository（DAO 層）
        self._queue_repo = QueueRepository(database)
        self._watch_repo = WatchHistoryRepository(database)

    def run_cleanup(self) -> None:
        """執lines完整cleanup"""
        logger.info("[Cleaner] startingcleanupjob...")

        # 1. cleanuptemporary文件
        self.cleanup_temp_files()

        # 2. cleanupdownloadqueue
        self.cleanup_download_queue()

        # 3. cleanup Watch Folder
        self.cleanup_watch_folder()

        # 4. databasemaintenance
        self.maintain_database()

        logger.info("[Cleaner] ✓ cleanupjobcompleted")

    def cleanup_temp_files(self) -> None:
        """
        清理臨時檔案（智能清理：只清理超過指定時間的檔案）

        設計理念：
        - yt-dlp 成功時會自動清理臨時檔案
        - 此方法只清理殘留的舊檔案（下載失敗或異常中斷）
        - 使用時間判斷避免誤刪正在下載的檔案
        """
        import time

        logger.info("[Cleaner] Cleaning up temporary files...")

        temp_dir = Path(
            self.config.get("download", {}).get("temp_path", "./downloads/.temp")
        )

        if not temp_dir.exists():
            return

        current_time = time.time()
        max_age_hours = self.cleanup_config.get("temp_file_max_age_hours", 24)
        max_age_seconds = max_age_hours * 3600

        file_count = 0
        dir_count = 0

        # 1. 遞迴刪除舊檔案
        for temp_file in temp_dir.glob("**/*"):
            if not temp_file.is_file():
                continue

            try:
                # 檢查檔案年齡
                file_age = current_time - temp_file.stat().st_mtime
                if file_age < max_age_seconds:
                    continue  # 跳過新檔案（可能正在下載）

                temp_file.unlink()
                file_count += 1
                logger.debug(f"[Cleaner] Deleted: {temp_file.name}")
            except PermissionError:
                pass  # 檔案被鎖定，跳過
            except Exception as e:
                logger.debug(f"[Cleaner] Delete failed: {e}")

        # 2. 清理空目錄（從深到淺）
        for subdir in sorted(
            temp_dir.glob("**"), key=lambda p: len(p.parts), reverse=True
        ):
            if subdir.is_dir() and subdir != temp_dir:
                try:
                    subdir.rmdir()  # 只能刪除空目錄
                    dir_count += 1
                except OSError:
                    pass  # 目錄不為空，跳過

        logger.info(
            f"[Cleaner] Cleaned {file_count} files, {dir_count} empty directories"
        )

    def cleanup_download_queue(self) -> None:
        """cleanupdownloadqueue"""
        logger.info("[Cleaner] cleanupdownloadqueue...")

        days = self.cleanup_config.get("completed_tasks_days", 30)

        # 使用 DAO 刪除已完成的舊任務
        deleted = self._queue_repo.delete_completed(days=days)

        logger.info(f"[Cleaner] ✓ cleaned {deleted} oldtask")

    def cleanup_watch_folder(self) -> None:
        """cleanup Watch Folder"""
        logger.info("[Cleaner] cleanup Watch Folder...")

        days = self.cleanup_config.get("processed_files_days", 30)

        # 使用 DAO 刪除舊的監控記錄
        deleted = self._watch_repo.delete_old_records(days=days)

        logger.info(f"[Cleaner] ✓ cleaned {deleted} processingrecords")

    def maintain_database(self) -> None:
        """databasemaintenance"""
        logger.info("[Cleaner] databasemaintenance...")

        try:
            # VACUUM
            self.db.vacuum()

            # ANALYZE
            self.db.analyze()

            logger.info("[Cleaner] ✓ databasemaintenancecompleted")

        except Exception as e:
            logger.error(f"[Cleaner] databasemaintenancefailed: {e}")

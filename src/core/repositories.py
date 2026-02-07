"""
[Q6] Data Access Objects (DAO) - 資料存取層
集中管理所有資料庫操作，避免 SQL 散落各處

Tables:
- videos: 影片元數據
- download_queue: 下載佇列
- channels: 頻道配置
- watch_history: 監控記錄
"""

import logging
from typing import Dict, Any, List, Optional, Tuple
from datetime import datetime

logger = logging.getLogger(__name__)


class BaseRepository:
    """Repository 基類"""

    def __init__(self, database):
        """
        初始化 Repository

        Args:
            database: Database 實例
        """
        self.db = database


class VideoRepository(BaseRepository):
    """
    影片資料存取層（videos 表）

    負責：
    - 影片元數據查詢與存儲
    - 批量操作優化
    - 狀態管理
    """

    TABLE_NAME = "videos"

    def get_by_id(self, video_id: str) -> Optional[Dict[str, Any]]:
        """
        根據 video_id 獲取影片

        Args:
            video_id: 影片 ID

        Returns:
            影片資料字典或 None
        """
        return self.db.fetchone(
            f"SELECT * FROM {self.TABLE_NAME} WHERE video_id = ?", (video_id,)
        )

    def get_by_ids(self, video_ids: List[str]) -> List[Dict[str, Any]]:
        """
        批量獲取影片（高效能批量查詢）

        Args:
            video_ids: 影片 ID 列表

        Returns:
            影片資料列表
        """
        if not video_ids:
            return []

        placeholders = ",".join(["?"] * len(video_ids))
        return self.db.fetchall(
            f"SELECT video_id FROM {self.TABLE_NAME} WHERE video_id IN ({placeholders})",
            tuple(video_ids),
        )

    def exists(self, video_id: str) -> bool:
        """
        檢查影片是否存在

        Args:
            video_id: 影片 ID

        Returns:
            是否存在
        """
        result = self.db.fetchone(
            f"SELECT 1 FROM {self.TABLE_NAME} WHERE video_id = ?", (video_id,)
        )
        return result is not None

    def batch_exists(self, video_ids: List[str]) -> set:
        """
        批量檢查影片是否存在

        Args:
            video_ids: 影片 ID 列表

        Returns:
            已存在的 video_id 集合
        """
        if not video_ids:
            return set()

        placeholders = ",".join(["?"] * len(video_ids))
        rows = self.db.fetchall(
            f"SELECT video_id FROM {self.TABLE_NAME} WHERE video_id IN ({placeholders})",
            tuple(video_ids),
        )
        return {row["video_id"] for row in rows}

    def insert(self, video: Dict[str, Any]) -> bool:
        """
        插入單個影片

        Args:
            video: 影片資料

        Returns:
            是否成功
        """
        try:
            self.db.execute(
                f"""INSERT INTO {self.TABLE_NAME}
                (video_id, channel_id, title, description, duration,
                 upload_date, view_count, source, priority, status)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    video.get("video_id"),
                    video.get("channel_id"),
                    video.get("title", ""),
                    video.get("description", ""),
                    video.get("duration"),
                    video.get("upload_date"),
                    video.get("view_count"),
                    video.get("source", "auto"),
                    video.get("priority", 50),
                    video.get("status", "pending"),
                ),
            )
            self.db.commit()
            return True
        except Exception as e:
            logger.error(f"[VideoRepository] Insert failed: {e}")
            return False

    def batch_insert(self, videos: List[Dict[str, Any]]) -> int:
        """
        批量插入影片（使用事務）

        Args:
            videos: 影片資料列表

        Returns:
            成功插入的數量
        """
        if not videos:
            return 0

        inserted = 0
        try:
            with self.db.transaction():
                for video in videos:
                    self.db.execute(
                        f"""INSERT OR IGNORE INTO {self.TABLE_NAME}
                        (video_id, channel_id, title, description, duration,
                         upload_date, view_count, source, priority, status)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                        (
                            video.get("video_id"),
                            video.get("channel_id"),
                            video.get("title", ""),
                            video.get("description", ""),
                            video.get("duration"),
                            video.get("upload_date"),
                            video.get("view_count"),
                            video.get("source", "auto"),
                            video.get("priority", 50),
                            video.get("status", "pending"),
                        ),
                    )
                    inserted += 1
            logger.debug(f"[VideoRepository] Batch inserted {inserted} videos")
            return inserted
        except Exception as e:
            logger.error(f"[VideoRepository] Batch insert failed: {e}")
            return 0

    def update_status(
        self, video_id: str, status: str, error_message: Optional[str] = None
    ) -> bool:
        """
        更新影片狀態

        Args:
            video_id: 影片 ID
            status: 新狀態
            error_message: 錯誤訊息（可選）

        Returns:
            是否成功
        """
        try:
            if error_message:
                self.db.execute(
                    f"UPDATE {self.TABLE_NAME} SET status = ?, error_message = ?, updated_at = CURRENT_TIMESTAMP WHERE video_id = ?",
                    (status, error_message, video_id),
                )
            else:
                self.db.execute(
                    f"UPDATE {self.TABLE_NAME} SET status = ?, updated_at = CURRENT_TIMESTAMP WHERE video_id = ?",
                    (status, video_id),
                )
            self.db.commit()
            return True
        except Exception as e:
            logger.error(f"[VideoRepository] Update status failed: {e}")
            return False

    def get_by_channel(self, channel_id: str, limit: int = 50) -> List[Dict[str, Any]]:
        """
        獲取頻道的影片列表

        Args:
            channel_id: 頻道 ID
            limit: 返回數量限制

        Returns:
            影片列表
        """
        return self.db.fetchall(
            f"""SELECT * FROM {self.TABLE_NAME}
            WHERE channel_id = ?
            ORDER BY upload_date DESC
            LIMIT ?""",
            (channel_id, limit),
        )


class QueueRepository(BaseRepository):
    """
    下載佇列資料存取層（download_queue 表）

    負責：
    - 佇列任務管理
    - 優先級排序
    - 狀態轉換
    """

    TABLE_NAME = "download_queue"

    def get_pending_tasks(
        self, limit: int = 10, with_video_info: bool = True
    ) -> List[Dict[str, Any]]:
        """
        獲取待處理任務（帶影片資訊）

        Args:
            limit: 返回數量限制
            with_video_info: 是否聯合查詢影片資訊

        Returns:
            任務列表
        """
        if with_video_info:
            return self.db.fetchall(
                f"""SELECT q.*, v.title, v.channel_id, v.duration, v.upload_date,
                       q.priority as db_priority
                FROM {self.TABLE_NAME} q
                JOIN videos v ON q.video_id = v.video_id
                WHERE q.status = 'pending'
                ORDER BY q.priority DESC, q.added_at ASC
                LIMIT ?""",
                (limit,),
            )
        else:
            return self.db.fetchall(
                f"""SELECT * FROM {self.TABLE_NAME}
                WHERE status = 'pending'
                ORDER BY priority DESC, added_at ASC
                LIMIT ?""",
                (limit,),
            )

    def add_task(
        self,
        video_id: str,
        priority: int = 50,
        source: str = "auto",
    ) -> bool:
        """
        添加下載任務

        Args:
            video_id: 影片 ID
            priority: 優先級
            source: 來源

        Returns:
            是否成功
        """
        try:
            self.db.execute(
                f"""INSERT INTO {self.TABLE_NAME}
                (video_id, priority, status, source)
                VALUES (?, ?, 'pending', ?)""",
                (video_id, priority, source),
            )
            self.db.commit()
            return True
        except Exception as e:
            logger.error(f"[QueueRepository] Add task failed: {e}")
            return False

    def batch_add_tasks(self, tasks: List[Dict[str, Any]]) -> int:
        """
        批量添加下載任務（使用事務）

        Args:
            tasks: 任務列表 [{video_id, priority, source}, ...]

        Returns:
            成功添加的數量
        """
        if not tasks:
            return 0

        added = 0
        try:
            with self.db.transaction():
                for task in tasks:
                    self.db.execute(
                        f"""INSERT OR IGNORE INTO {self.TABLE_NAME}
                        (video_id, priority, status, source)
                        VALUES (?, ?, 'pending', ?)""",
                        (
                            task.get("video_id"),
                            task.get("priority", 50),
                            task.get("source", "auto"),
                        ),
                    )
                    added += 1
            logger.debug(f"[QueueRepository] Batch added {added} tasks")
            return added
        except Exception as e:
            logger.error(f"[QueueRepository] Batch add failed: {e}")
            return 0

    def update_status(
        self,
        video_id: str,
        status: str,
        error_message: Optional[str] = None,
    ) -> bool:
        """
        更新任務狀態

        Args:
            video_id: 影片 ID
            status: 新狀態 ('pending', 'processing', 'completed', 'failed')
            error_message: 錯誤訊息

        Returns:
            是否成功
        """
        try:
            timestamp_field = None
            if status == "processing":
                timestamp_field = "started_at"
            elif status in ("completed", "failed"):
                timestamp_field = "completed_at"

            if timestamp_field:
                self.db.execute(
                    f"UPDATE {self.TABLE_NAME} SET status = ?, {timestamp_field} = CURRENT_TIMESTAMP WHERE video_id = ?",
                    (status, video_id),
                )
            else:
                self.db.execute(
                    f"UPDATE {self.TABLE_NAME} SET status = ? WHERE video_id = ?",
                    (status, video_id),
                )

            # 如果有錯誤訊息，一併更新到 videos 表
            if error_message:
                self.db.execute(
                    "UPDATE videos SET error_message = ? WHERE video_id = ?",
                    (error_message, video_id),
                )

            self.db.commit()
            return True
        except Exception as e:
            logger.error(f"[QueueRepository] Update status failed: {e}")
            return False

    def reset_to_pending(self, video_id: str) -> bool:
        """
        重置任務為 pending 狀態

        Args:
            video_id: 影片 ID

        Returns:
            是否成功
        """
        try:
            self.db.execute(
                f"UPDATE {self.TABLE_NAME} SET status = 'pending', error_message = NULL WHERE video_id = ?",
                (video_id,),
            )
            self.db.commit()
            return True
        except Exception as e:
            logger.error(f"[QueueRepository] Reset failed: {e}")
            return False

    def get_processing_tasks(self) -> List[Dict[str, Any]]:
        """
        獲取處理中的任務（用於恢復）

        Returns:
            處理中任務列表
        """
        return self.db.fetchall(
            f"SELECT video_id FROM {self.TABLE_NAME} WHERE status = 'processing'"
        )

    def reset_processing_to_pending(self) -> int:
        """
        將所有 processing 狀態重置為 pending（系統恢復用）

        Returns:
            重置的數量
        """
        try:
            tasks = self.get_processing_tasks()
            count = len(tasks)
            if count > 0:
                self.db.execute(
                    f"UPDATE {self.TABLE_NAME} SET status = 'pending' WHERE status = 'processing'"
                )
                self.db.commit()
                logger.info(
                    f"[QueueRepository] Reset {count} processing tasks to pending"
                )
            return count
        except Exception as e:
            logger.error(f"[QueueRepository] Reset processing failed: {e}")
            return 0

    def get_stats(self) -> Dict[str, int]:
        """
        獲取佇列統計

        Returns:
            {pending: n, processing: n, completed: n, failed: n}
        """
        stats = {}
        for status in ["pending", "processing", "completed", "failed"]:
            result = self.db.fetchone(
                f"SELECT COUNT(*) as count FROM {self.TABLE_NAME} WHERE status = ?",
                (status,),
            )
            stats[status] = result["count"] if result else 0
        return stats

    def get_vip_count(self, min_priority: int = 100) -> int:
        """
        獲取 VIP 任務數量（高優先級）

        Args:
            min_priority: 最小優先級閾值

        Returns:
            VIP 任務數量
        """
        result = self.db.fetchone(
            f"SELECT COUNT(*) as count FROM {self.TABLE_NAME} WHERE priority >= ? AND status = 'pending'",
            (min_priority,),
        )
        return result["count"] if result else 0

    def delete_completed(self, days: int = 30) -> int:
        """
        刪除已完成的舊任務

        Args:
            days: 保留天數

        Returns:
            刪除的數量
        """
        try:
            cursor = self.db.execute(
                f"""DELETE FROM {self.TABLE_NAME}
                WHERE status = 'completed'
                AND completed_at < datetime('now', '-' || ? || ' days')""",
                (days,),
            )
            self.db.commit()
            deleted = cursor.rowcount
            if deleted > 0:
                logger.info(f"[QueueRepository] Deleted {deleted} old completed tasks")
            return deleted
        except Exception as e:
            logger.error(f"[QueueRepository] Delete completed failed: {e}")
            return 0

    # ========================================================================
    # D3 修復：Premieres 處理方法
    # ========================================================================

    def get_error_message(self, video_id: str) -> Optional[str]:
        """
        獲取任務的錯誤訊息

        Args:
            video_id: 影片 ID

        Returns:
            錯誤訊息或 None
        """
        result = self.db.fetchone(
            f"SELECT error_message FROM {self.TABLE_NAME} WHERE video_id = ?",
            (video_id,),
        )
        return result.get("error_message") if result else None

    def mark_as_premieres(self, video_id: str, timestamp: int) -> bool:
        """
        標記任務為 premieres 狀態（只在第一次時記錄時間戳）

        Args:
            video_id: 影片 ID
            timestamp: Unix 時間戳

        Returns:
            是否成功
        """
        try:
            # 先檢查是否已有時間戳
            existing_msg = self.get_error_message(video_id) or ""

            if "premieres_at:" not in existing_msg:
                self.db.execute(
                    f"UPDATE {self.TABLE_NAME} SET error_message = ? WHERE video_id = ?",
                    (f"premieres_at:{timestamp}", video_id),
                )
                self.db.commit()
                logger.debug(f"[QueueRepository] Marked as premieres: {video_id}")
                return True
            return False
        except Exception as e:
            logger.error(f"[QueueRepository] Mark premieres failed: {e}")
            return False

    def update_download_speed(self, video_id: str, speed: float) -> bool:
        """
        更新下載速度（D7 修復）

        Args:
            video_id: 影片 ID
            speed: 下載速度值

        Returns:
            是否成功
        """
        try:
            self.db.execute(
                f"UPDATE {self.TABLE_NAME} SET download_speed = ? WHERE video_id = ?",
                (speed, video_id),
            )
            self.db.commit()
            return True
        except Exception as e:
            logger.debug(f"[QueueRepository] Update speed failed: {e}")
            return False

    def update_post_process(
        self, video_id: str, final_path: str, warnings: Optional[str] = None
    ) -> bool:
        """
        更新後處理狀態（D10 修復）

        Args:
            video_id: 影片 ID
            final_path: 最終檔案路徑
            warnings: 警告訊息

        Returns:
            是否成功
        """
        try:
            self.db.execute(
                f"""UPDATE {self.TABLE_NAME} 
                   SET final_path = ?, post_processed = 1, post_process_warnings = ?
                   WHERE video_id = ?""",
                (final_path, warnings, video_id),
            )
            self.db.commit()
            return True
        except Exception as e:
            logger.error(f"[QueueRepository] Update post process failed: {e}")
            return False

    def log_error(self, video_id: str, error_type: str, error_message: str) -> bool:
        """
        記錄錯誤並增加重試次數（D11 修復）

        Args:
            video_id: 影片 ID
            error_type: 錯誤類型
            error_message: 錯誤訊息

        Returns:
            是否成功
        """
        try:
            self.db.execute(
                f"""UPDATE {self.TABLE_NAME} 
                   SET error_message = ?, retry_count = retry_count + 1
                   WHERE video_id = ?""",
                (f"[{error_type}] {error_message}", video_id),
            )
            self.db.commit()
            return True
        except Exception as e:
            logger.error(f"[QueueRepository] Log error failed: {e}")
            return False


class ChannelRepository(BaseRepository):
    """
    頻道資料存取層（channels 表）

    負責：
    - 頻道配置管理
    - 優先級查詢
    - 同步更新
    """

    TABLE_NAME = "channels"

    def get_by_id(self, channel_id: str) -> Optional[Dict[str, Any]]:
        """
        根據 channel_id 獲取頻道

        Args:
            channel_id: 頻道 ID

        Returns:
            頻道資料或 None
        """
        return self.db.fetchone(
            f"SELECT * FROM {self.TABLE_NAME} WHERE channel_id = ?", (channel_id,)
        )

    def get_name(self, channel_id: str) -> Optional[str]:
        """
        獲取頻道名稱

        Args:
            channel_id: 頻道 ID

        Returns:
            頻道名稱或 None
        """
        result = self.db.fetchone(
            f"SELECT name FROM {self.TABLE_NAME} WHERE channel_id = ?", (channel_id,)
        )
        return result["name"] if result else None

    def get_enabled_channels(self) -> List[Dict[str, Any]]:
        """
        獲取所有啟用的頻道

        Returns:
            頻道列表
        """
        return self.db.fetchall(
            f"""SELECT channel_id, name, category, priority, max_videos
            FROM {self.TABLE_NAME}
            WHERE enabled = 1
            ORDER BY priority DESC"""
        )

    def get_all_ids(self) -> List[str]:
        """
        獲取所有頻道 ID

        Returns:
            頻道 ID 列表
        """
        rows = self.db.fetchall(f"SELECT channel_id FROM {self.TABLE_NAME}")
        return [row["channel_id"] for row in rows]

    def get_priority(self, channel_id: str) -> Optional[int]:
        """
        獲取頻道優先級

        Args:
            channel_id: 頻道 ID

        Returns:
            優先級或 None
        """
        result = self.db.fetchone(
            f"SELECT priority FROM {self.TABLE_NAME} WHERE channel_id = ?",
            (channel_id,),
        )
        return result["priority"] if result else None

    def get_all_priorities(self) -> Dict[str, int]:
        """
        獲取所有頻道的優先級

        Returns:
            {channel_id: priority} 字典
        """
        rows = self.db.fetchall(f"SELECT channel_id, priority FROM {self.TABLE_NAME}")
        return {row["channel_id"]: row["priority"] for row in rows}

    def exists(self, channel_id: str) -> bool:
        """
        檢查頻道是否存在

        Args:
            channel_id: 頻道 ID

        Returns:
            是否存在
        """
        result = self.db.fetchone(
            f"SELECT 1 FROM {self.TABLE_NAME} WHERE channel_id = ?", (channel_id,)
        )
        return result is not None

    def insert(self, channel: Dict[str, Any]) -> bool:
        """
        插入頻道

        Args:
            channel: 頻道資料

        Returns:
            是否成功
        """
        try:
            self.db.execute(
                f"""INSERT INTO {self.TABLE_NAME}
                (channel_id, name, category, priority, enabled, max_videos, preset)
                VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (
                    channel.get("channel_id"),
                    channel.get("name", "Unknown"),
                    channel.get("category"),
                    channel.get("priority", 50),
                    channel.get("enabled", 1),
                    channel.get("max_videos", 50),
                    channel.get("preset"),
                ),
            )
            self.db.commit()
            return True
        except Exception as e:
            logger.error(f"[ChannelRepository] Insert failed: {e}")
            return False

    def update(self, channel_id: str, data: Dict[str, Any]) -> bool:
        """
        更新頻道資料

        Args:
            channel_id: 頻道 ID
            data: 要更新的欄位

        Returns:
            是否成功
        """
        if not data:
            return False

        try:
            set_clauses = ", ".join([f"{k} = ?" for k in data.keys()])
            values = list(data.values()) + [channel_id]
            self.db.execute(
                f"UPDATE {self.TABLE_NAME} SET {set_clauses}, updated_at = CURRENT_TIMESTAMP WHERE channel_id = ?",
                tuple(values),
            )
            self.db.commit()
            return True
        except Exception as e:
            logger.error(f"[ChannelRepository] Update failed: {e}")
            return False

    def delete_by_ids(self, channel_ids: List[str]) -> int:
        """
        批量刪除頻道

        Args:
            channel_ids: 頻道 ID 列表

        Returns:
            刪除的數量
        """
        if not channel_ids:
            return 0

        try:
            placeholders = ",".join(["?"] * len(channel_ids))
            cursor = self.db.execute(
                f"DELETE FROM {self.TABLE_NAME} WHERE channel_id IN ({placeholders})",
                tuple(channel_ids),
            )
            self.db.commit()
            return cursor.rowcount
        except Exception as e:
            logger.error(f"[ChannelRepository] Delete failed: {e}")
            return 0

    def upsert(self, channel: Dict[str, Any]) -> bool:
        """
        插入或更新頻道（存在則更新，不存在則插入）

        Args:
            channel: 頻道資料

        Returns:
            是否成功
        """
        channel_id = channel.get("channel_id")
        if not channel_id:
            return False

        if self.exists(channel_id):
            # 更新（保留 priority 和 enabled）
            return self.update(
                channel_id,
                {
                    "name": channel.get("name"),
                    "category": channel.get("category"),
                    "max_videos": channel.get("max_videos", 50),
                    "preset": channel.get("preset"),
                },
            )
        else:
            return self.insert(channel)


class WatchHistoryRepository(BaseRepository):
    """
    監控記錄資料存取層（watch_history 表）
    """

    TABLE_NAME = "watch_history"

    def add_record(
        self,
        file_name: str,
        video_count: int = 0,
        priority: Optional[int] = None,
        status: str = "processed",
        error_msg: Optional[str] = None,
    ) -> bool:
        """
        添加監控記錄

        Args:
            file_name: 文件名
            video_count: 影片數量
            priority: 優先級
            status: 狀態
            error_msg: 錯誤訊息

        Returns:
            是否成功
        """
        try:
            self.db.execute(
                f"""INSERT INTO {self.TABLE_NAME}
                (file_name, video_count, priority, status, error_msg)
                VALUES (?, ?, ?, ?, ?)""",
                (file_name, video_count, priority, status, error_msg),
            )
            self.db.commit()
            return True
        except Exception as e:
            logger.error(f"[WatchHistoryRepository] Add record failed: {e}")
            return False

    def delete_old_records(self, days: int = 30) -> int:
        """
        刪除舊記錄

        Args:
            days: 保留天數

        Returns:
            刪除的數量
        """
        try:
            cursor = self.db.execute(
                f"""DELETE FROM {self.TABLE_NAME}
                WHERE processed_at < datetime('now', '-' || ? || ' days')""",
                (days,),
            )
            self.db.commit()
            return cursor.rowcount
        except Exception as e:
            logger.error(f"[WatchHistoryRepository] Delete old records failed: {e}")
            return 0


# ============ Repository Factory ============
class RepositoryFactory:
    """
    Repository 工廠（統一管理所有 Repository 實例）

    Usage:
        repos = RepositoryFactory(database)
        repos.video.get_by_id("xxx")
        repos.queue.get_pending_tasks()
        repos.channel.get_enabled_channels()
    """

    def __init__(self, database):
        """
        初始化工廠

        Args:
            database: Database 實例
        """
        self._db = database
        self._video: Optional[VideoRepository] = None
        self._queue: Optional[QueueRepository] = None
        self._channel: Optional[ChannelRepository] = None
        self._watch_history: Optional[WatchHistoryRepository] = None

    @property
    def video(self) -> VideoRepository:
        """獲取 VideoRepository 實例（懶加載）"""
        if self._video is None:
            self._video = VideoRepository(self._db)
        return self._video

    @property
    def queue(self) -> QueueRepository:
        """獲取 QueueRepository 實例（懶加載）"""
        if self._queue is None:
            self._queue = QueueRepository(self._db)
        return self._queue

    @property
    def channel(self) -> ChannelRepository:
        """獲取 ChannelRepository 實例（懶加載）"""
        if self._channel is None:
            self._channel = ChannelRepository(self._db)
        return self._channel

    @property
    def watch_history(self) -> WatchHistoryRepository:
        """獲取 WatchHistoryRepository 實例（懶加載）"""
        if self._watch_history is None:
            self._watch_history = WatchHistoryRepository(self._db)
        return self._watch_history

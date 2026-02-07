"""
DAO 層單元測試 - repositories.py

測試範圍：
- VideoRepository: 影片 CRUD 操作
- QueueRepository: 佇列任務管理
- ChannelRepository: 頻道配置管理
- WatchHistoryRepository: 監控記錄
- RepositoryFactory: 工廠模式
"""

import pytest
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "..", "src"))

from core.repositories import (
    VideoRepository,
    QueueRepository,
    ChannelRepository,
    WatchHistoryRepository,
    RepositoryFactory,
)


class TestVideoRepository:
    """VideoRepository 測試"""

    def test_insert_and_get_by_id(self, mock_db, test_factory):
        """測試插入和查詢單個影片"""
        repo = VideoRepository(mock_db)
        video = test_factory.create_video("VID001", "UC001", "Test Video")

        # 插入
        assert repo.insert(video) is True

        # 查詢
        result = repo.get_by_id("VID001")
        assert result is not None
        assert result["video_id"] == "VID001"
        assert result["title"] == "Test Video"

    def test_get_by_id_not_found(self, mock_db):
        """測試查詢不存在的影片"""
        repo = VideoRepository(mock_db)
        result = repo.get_by_id("NONEXISTENT")
        assert result is None

    def test_exists(self, mock_db, test_factory):
        """測試影片存在性檢查"""
        repo = VideoRepository(mock_db)
        video = test_factory.create_video("VID001")
        repo.insert(video)

        assert repo.exists("VID001") is True
        assert repo.exists("VID999") is False

    def test_batch_exists(self, mock_db, test_factory):
        """測試批量存在性檢查"""
        repo = VideoRepository(mock_db)

        # 插入 3 個影片
        for i in range(3):
            video = test_factory.create_video(f"VID00{i}")
            repo.insert(video)

        # 批量檢查
        check_ids = ["VID000", "VID001", "VID002", "VID999", "VID888"]
        existing = repo.batch_exists(check_ids)

        assert len(existing) == 3
        assert "VID000" in existing
        assert "VID001" in existing
        assert "VID002" in existing
        assert "VID999" not in existing

    def test_batch_exists_empty_list(self, mock_db):
        """測試空列表的批量檢查"""
        repo = VideoRepository(mock_db)
        result = repo.batch_exists([])
        assert result == set()

    def test_batch_insert(self, mock_db, test_factory):
        """測試批量插入"""
        repo = VideoRepository(mock_db)
        videos = test_factory.create_videos_batch(5, "batch")

        count = repo.batch_insert(videos)

        assert count == 5
        assert repo.exists("batch_000") is True
        assert repo.exists("batch_004") is True

    def test_batch_insert_empty_list(self, mock_db):
        """測試空列表的批量插入"""
        repo = VideoRepository(mock_db)
        count = repo.batch_insert([])
        assert count == 0

    def test_update_status(self, mock_db, test_factory):
        """測試更新影片狀態"""
        repo = VideoRepository(mock_db)
        video = test_factory.create_video("VID001", status="pending")
        repo.insert(video)

        # 更新狀態
        result = repo.update_status("VID001", "completed")
        assert result is True

        # 驗證
        updated = repo.get_by_id("VID001")
        assert updated["status"] == "completed"

    def test_update_status_with_error(self, mock_db, test_factory):
        """測試更新狀態並附帶錯誤訊息"""
        repo = VideoRepository(mock_db)
        video = test_factory.create_video("VID001")
        repo.insert(video)

        result = repo.update_status("VID001", "failed", "Download timeout")
        assert result is True

        updated = repo.get_by_id("VID001")
        assert updated["status"] == "failed"
        assert updated["error_message"] == "Download timeout"

    def test_get_by_channel(self, mock_db, test_factory):
        """測試按頻道獲取影片"""
        repo = VideoRepository(mock_db)

        # 插入多個頻道的影片
        for i in range(3):
            repo.insert(test_factory.create_video(f"VID_A{i}", "UC_A"))
        for i in range(2):
            repo.insert(test_factory.create_video(f"VID_B{i}", "UC_B"))

        # 查詢
        videos_a = repo.get_by_channel("UC_A")
        videos_b = repo.get_by_channel("UC_B")

        assert len(videos_a) == 3
        assert len(videos_b) == 2

    def test_get_by_channel_with_limit(self, mock_db, test_factory):
        """測試按頻道獲取影片（帶限制）"""
        repo = VideoRepository(mock_db)

        for i in range(10):
            repo.insert(test_factory.create_video(f"VID_{i}", "UC_A"))

        videos = repo.get_by_channel("UC_A", limit=5)
        assert len(videos) == 5


class TestQueueRepository:
    """QueueRepository 測試"""

    def test_add_task(self, mock_db, test_factory):
        """測試添加任務"""
        # 先插入影片（外鍵約束）
        video_repo = VideoRepository(mock_db)
        video_repo.insert(test_factory.create_video("VID001"))

        repo = QueueRepository(mock_db)
        result = repo.add_task("VID001", priority=80, source="manual")

        assert result is True

        # 驗證
        task = mock_db.fetchone(
            "SELECT * FROM download_queue WHERE video_id = ?", ("VID001",)
        )
        assert task is not None
        assert task["priority"] == 80
        assert task["source"] == "manual"
        assert task["status"] == "pending"

    def test_get_pending_tasks(self, populated_db):
        """測試獲取待處理任務"""
        repo = QueueRepository(populated_db)

        tasks = repo.get_pending_tasks(limit=10)

        # VID001 是 pending，VID002 是 processing，VID003 是 completed
        assert len(tasks) == 1
        assert tasks[0]["video_id"] == "VID001"

    def test_get_pending_tasks_with_video_info(self, populated_db):
        """測試獲取待處理任務（含影片資訊）"""
        repo = QueueRepository(populated_db)

        tasks = repo.get_pending_tasks(limit=10, with_video_info=True)

        assert len(tasks) == 1
        assert "title" in tasks[0]  # 來自 videos 表的 JOIN
        assert tasks[0]["title"] == "Video A1"

    def test_update_status_to_processing(self, populated_db):
        """測試更新狀態為 processing"""
        repo = QueueRepository(populated_db)

        result = repo.update_status("VID001", "processing")
        assert result is True

        task = populated_db.fetchone(
            "SELECT * FROM download_queue WHERE video_id = ?", ("VID001",)
        )
        assert task["status"] == "processing"
        assert task["started_at"] is not None

    def test_update_status_to_completed(self, populated_db):
        """測試更新狀態為 completed"""
        repo = QueueRepository(populated_db)

        result = repo.update_status("VID002", "completed")  # VID002 是 processing
        assert result is True

        task = populated_db.fetchone(
            "SELECT * FROM download_queue WHERE video_id = ?", ("VID002",)
        )
        assert task["status"] == "completed"
        assert task["completed_at"] is not None

    def test_reset_to_pending(self, populated_db):
        """測試重置任務為 pending"""
        repo = QueueRepository(populated_db)

        # VID002 是 processing
        result = repo.reset_to_pending("VID002")
        assert result is True

        task = populated_db.fetchone(
            "SELECT * FROM download_queue WHERE video_id = ?", ("VID002",)
        )
        assert task["status"] == "pending"

    def test_get_processing_tasks(self, populated_db):
        """測試獲取處理中的任務"""
        repo = QueueRepository(populated_db)

        tasks = repo.get_processing_tasks()

        assert len(tasks) == 1
        assert tasks[0]["video_id"] == "VID002"

    def test_reset_processing_to_pending(self, populated_db):
        """測試將所有 processing 重置為 pending"""
        repo = QueueRepository(populated_db)

        count = repo.reset_processing_to_pending()

        assert count == 1

        # 驗證沒有 processing 任務了
        tasks = repo.get_processing_tasks()
        assert len(tasks) == 0

    def test_get_stats(self, populated_db):
        """測試獲取佇列統計"""
        repo = QueueRepository(populated_db)

        stats = repo.get_stats()

        assert stats["pending"] == 1
        assert stats["processing"] == 1
        assert stats["completed"] == 1
        assert stats["failed"] == 0

    def test_get_vip_count(self, mock_db, test_factory):
        """測試獲取 VIP 任務數量"""
        # 先插入影片
        video_repo = VideoRepository(mock_db)
        for i in range(5):
            video_repo.insert(test_factory.create_video(f"VID{i}"))

        repo = QueueRepository(mock_db)

        # 插入不同優先級的任務
        mock_db.execute(
            "INSERT INTO download_queue (video_id, priority, status) VALUES (?, ?, ?)",
            ("VID0", 150, "pending"),
        )
        mock_db.execute(
            "INSERT INTO download_queue (video_id, priority, status) VALUES (?, ?, ?)",
            ("VID1", 120, "pending"),
        )
        mock_db.execute(
            "INSERT INTO download_queue (video_id, priority, status) VALUES (?, ?, ?)",
            ("VID2", 80, "pending"),
        )
        mock_db.execute(
            "INSERT INTO download_queue (video_id, priority, status) VALUES (?, ?, ?)",
            ("VID3", 100, "completed"),  # 已完成，不算
        )
        mock_db.commit()

        count = repo.get_vip_count(min_priority=100)

        assert count == 2  # VID0 (150) 和 VID1 (120)

    def test_batch_add_tasks(self, mock_db, test_factory):
        """測試批量添加任務"""
        # 先插入影片
        video_repo = VideoRepository(mock_db)
        for i in range(5):
            video_repo.insert(test_factory.create_video(f"VID{i}"))

        repo = QueueRepository(mock_db)

        tasks = [
            {"video_id": "VID0", "priority": 80, "source": "auto"},
            {"video_id": "VID1", "priority": 90, "source": "manual"},
            {"video_id": "VID2", "priority": 70, "source": "auto"},
        ]

        count = repo.batch_add_tasks(tasks)

        assert count == 3

        stats = repo.get_stats()
        assert stats["pending"] == 3


class TestChannelRepository:
    """ChannelRepository 測試"""

    def test_insert_and_get_by_id(self, mock_db, test_factory):
        """測試插入和查詢頻道"""
        repo = ChannelRepository(mock_db)
        channel = test_factory.create_channel("UC001", "Test Channel")

        result = repo.insert(channel)
        assert result is True

        fetched = repo.get_by_id("UC001")
        assert fetched is not None
        assert fetched["name"] == "Test Channel"

    def test_get_name(self, populated_db):
        """測試獲取頻道名稱"""
        repo = ChannelRepository(populated_db)

        name = repo.get_name("UC001")
        assert name == "Channel A"

        name_none = repo.get_name("UC_NONEXISTENT")
        assert name_none is None

    def test_get_enabled_channels(self, populated_db):
        """測試獲取啟用的頻道"""
        repo = ChannelRepository(populated_db)

        channels = repo.get_enabled_channels()

        # UC003 是 disabled
        assert len(channels) == 2
        channel_ids = [ch["channel_id"] for ch in channels]
        assert "UC001" in channel_ids
        assert "UC002" in channel_ids
        assert "UC003" not in channel_ids

    def test_get_all_ids(self, populated_db):
        """測試獲取所有頻道 ID"""
        repo = ChannelRepository(populated_db)

        ids = repo.get_all_ids()

        assert len(ids) == 3
        assert "UC001" in ids
        assert "UC002" in ids
        assert "UC003" in ids

    def test_get_priority(self, populated_db):
        """測試獲取頻道優先級"""
        repo = ChannelRepository(populated_db)

        priority = repo.get_priority("UC001")
        assert priority == 80

        priority_none = repo.get_priority("UC_NONEXISTENT")
        assert priority_none is None

    def test_get_all_priorities(self, populated_db):
        """測試獲取所有頻道優先級"""
        repo = ChannelRepository(populated_db)

        priorities = repo.get_all_priorities()

        assert priorities["UC001"] == 80
        assert priorities["UC002"] == 60
        assert priorities["UC003"] == 40

    def test_exists(self, populated_db):
        """測試頻道存在性檢查"""
        repo = ChannelRepository(populated_db)

        assert repo.exists("UC001") is True
        assert repo.exists("UC_NONEXISTENT") is False

    def test_update(self, populated_db):
        """測試更新頻道"""
        repo = ChannelRepository(populated_db)

        result = repo.update("UC001", {"name": "Updated Channel", "priority": 99})
        assert result is True

        channel = repo.get_by_id("UC001")
        assert channel["name"] == "Updated Channel"
        assert channel["priority"] == 99

    def test_update_empty_data(self, populated_db):
        """測試空資料更新"""
        repo = ChannelRepository(populated_db)

        result = repo.update("UC001", {})
        assert result is False

    def test_delete_by_ids(self, populated_db):
        """測試批量刪除頻道"""
        repo = ChannelRepository(populated_db)

        count = repo.delete_by_ids(["UC001", "UC002"])

        assert count == 2
        assert repo.exists("UC001") is False
        assert repo.exists("UC002") is False
        assert repo.exists("UC003") is True

    def test_upsert_insert(self, mock_db, test_factory):
        """測試 upsert（插入新頻道）"""
        repo = ChannelRepository(mock_db)
        channel = test_factory.create_channel("UC_NEW", "New Channel")

        result = repo.upsert(channel)
        assert result is True

        fetched = repo.get_by_id("UC_NEW")
        assert fetched["name"] == "New Channel"

    def test_upsert_update(self, populated_db, test_factory):
        """測試 upsert（更新現有頻道）"""
        repo = ChannelRepository(populated_db)
        channel = test_factory.create_channel("UC001", "Updated Name", category="Music")

        result = repo.upsert(channel)
        assert result is True

        fetched = repo.get_by_id("UC001")
        assert fetched["name"] == "Updated Name"
        assert fetched["category"] == "Music"
        # priority 和 enabled 應該保持不變
        assert fetched["priority"] == 80


class TestWatchHistoryRepository:
    """WatchHistoryRepository 測試"""

    def test_add_record(self, mock_db):
        """測試添加監控記錄"""
        repo = WatchHistoryRepository(mock_db)

        result = repo.add_record(
            file_name="video_list.txt", video_count=10, priority=80, status="processed"
        )

        assert result is True

        record = mock_db.fetchone(
            "SELECT * FROM watch_history WHERE file_name = ?", ("video_list.txt",)
        )
        assert record is not None
        assert record["video_count"] == 10

    def test_add_record_with_error(self, mock_db):
        """測試添加帶錯誤的記錄"""
        repo = WatchHistoryRepository(mock_db)

        result = repo.add_record(
            file_name="failed.txt",
            video_count=0,
            status="failed",
            error_msg="Parse error",
        )

        assert result is True

        record = mock_db.fetchone(
            "SELECT * FROM watch_history WHERE file_name = ?", ("failed.txt",)
        )
        assert record["status"] == "failed"
        assert record["error_msg"] == "Parse error"


class TestRepositoryFactory:
    """RepositoryFactory 測試"""

    def test_factory_lazy_loading(self, mock_db):
        """測試工廠懶加載"""
        factory = RepositoryFactory(mock_db)

        # 初始時應該沒有實例
        assert factory._video is None
        assert factory._queue is None
        assert factory._channel is None

        # 訪問後應該創建實例
        video_repo = factory.video
        assert factory._video is not None
        assert isinstance(video_repo, VideoRepository)

    def test_factory_singleton(self, mock_db):
        """測試工廠返回相同實例"""
        factory = RepositoryFactory(mock_db)

        video1 = factory.video
        video2 = factory.video

        assert video1 is video2

    def test_factory_all_repositories(self, mock_db):
        """測試工廠能創建所有類型的 Repository"""
        factory = RepositoryFactory(mock_db)

        assert isinstance(factory.video, VideoRepository)
        assert isinstance(factory.queue, QueueRepository)
        assert isinstance(factory.channel, ChannelRepository)
        assert isinstance(factory.watch_history, WatchHistoryRepository)

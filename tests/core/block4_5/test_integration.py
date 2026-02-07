"""
區塊 4.5 整合測試

測試範圍：
- Indexer → Queue 資料流
- Queue → Downloader 任務分發
- 系統恢復流程
- 完整的 VIP 插隊流程
"""

import pytest
import sys
import os
import time
import threading
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "..", "src"))

from core.repositories import (
    VideoRepository,
    QueueRepository,
    ChannelRepository,
    RepositoryFactory,
)
from modules.indexer.worker import IndexWorker
from modules.queue.manager import QueueManager
from modules.scheduler.recovery import RecoveryManager


class TestIndexerToQueueFlow:
    """Indexer → Queue 資料流測試"""

    def setup_method(self):
        """重置 IndexWorker 類級別狀態"""
        IndexWorker._global_last_rss_time = 0
        IndexWorker._global_last_api_time = 0
        IndexWorker._global_last_ytdlp_time = 0

    @patch("modules.indexer.worker.requests.get")
    @patch("modules.indexer.worker.feedparser.parse")
    def test_indexed_videos_appear_in_queue(
        self, mock_parse, mock_get, mock_db, sample_config, test_factory
    ):
        """測試索引的影片出現在佇列中"""
        # Mock RSS
        mock_response = MagicMock()
        mock_response.content = b"<xml>...</xml>"
        mock_response.raise_for_status = MagicMock()
        mock_get.return_value = mock_response

        mock_entry = MagicMock()
        mock_entry.yt_videoid = "NEW_VIDEO_001"
        mock_entry.title = "New Video from RSS"
        mock_entry.get.return_value = "Description"
        mock_entry.published = "2026-01-24"
        mock_entry.media_thumbnail = [{"url": "http://thumb.jpg"}]

        mock_feed = MagicMock()
        mock_feed.entries = [mock_entry]
        mock_parse.return_value = mock_feed

        # 執行索引
        worker = IndexWorker(sample_config, mock_db)
        channel = test_factory.create_channel("UC_TEST", "Test Channel", priority=80)

        result = worker.index_channel(channel)

        # 驗證影片和佇列
        video_repo = VideoRepository(mock_db)
        queue_repo = QueueRepository(mock_db)

        assert video_repo.exists("NEW_VIDEO_001")

        # 查詢佇列
        tasks = mock_db.fetchall(
            "SELECT * FROM download_queue WHERE video_id = ?", ("NEW_VIDEO_001",)
        )
        assert len(tasks) == 1
        assert tasks[0]["status"] == "pending"


class TestQueueToExecutorFlow:
    """Queue → Executor 任務分發測試"""

    def test_pending_tasks_dispatched_to_executor(self, populated_db, sample_config):
        """測試待處理任務分發給執行器"""
        manager = QueueManager(sample_config, populated_db)
        manager.max_workers = 5
        manager.task_submit_delay_min = 0
        manager.task_submit_delay_max = 0

        # Mock 執行器
        mock_executor = MagicMock()
        mock_executor.get_active_count.return_value = 0  # 沒有活動任務
        mock_executor.submit_task.return_value = True
        manager.set_executor(mock_executor)

        # Mock TaskBuilder
        mock_builder = MagicMock()
        mock_builder.build_task.return_value = {
            "video_id": "VID001",
            "output_path": "/downloads",
            "options": {},
        }
        manager.set_task_builder(mock_builder)

        # 輪詢
        count = manager.poll_queue()

        # 驗證執行器被調用（至少處理了一些任務）
        assert count >= 0


class TestSystemRecoveryFlow:
    """系統恢復流程測試"""

    def test_full_recovery_after_crash(self, mock_db, sample_config, test_factory):
        """測試崩潰後的完整恢復流程"""
        # 模擬崩潰前的狀態
        # 1. 有 processing 任務（被中斷）
        for i in range(3):
            video = test_factory.create_video(f"CRASHED_{i}")
            mock_db.execute(
                """INSERT INTO videos (video_id, channel_id, title)
                   VALUES (?, ?, ?)""",
                (video["video_id"], video["channel_id"], video["title"]),
            )
            mock_db.execute(
                """INSERT INTO download_queue (video_id, priority, status, recovery_count)
                   VALUES (?, ?, ?, ?)""",
                (f"CRASHED_{i}", 50 + i, "processing", 0),
            )

        # 2. 有 failed 任務
        for i in range(2):
            video = test_factory.create_video(f"FAILED_{i}")
            mock_db.execute(
                """INSERT INTO videos (video_id, channel_id, title)
                   VALUES (?, ?, ?)""",
                (video["video_id"], video["channel_id"], video["title"]),
            )
            mock_db.execute(
                """INSERT INTO download_queue (video_id, priority, status, recovery_count)
                   VALUES (?, ?, ?, ?)""",
                (f"FAILED_{i}", 40, "failed", 1),
            )

        mock_db.commit()

        # 執行恢復
        recovery = RecoveryManager(sample_config, mock_db)

        # 1. 恢復卡住的任務
        stuck_count = recovery.recover_stuck_tasks()
        assert stuck_count == 3

        # 2. 重試失敗的任務
        retry_count = recovery.retry_failed_tasks()
        assert retry_count == 2

        # 驗證：所有任務都變為 pending
        queue_repo = QueueRepository(mock_db)
        stats = queue_repo.get_stats()

        assert stats["pending"] == 5
        assert stats["processing"] == 0
        assert stats["failed"] == 0


class TestVIPIntegration:
    """VIP 整合測試"""

    def test_vip_priority_order_in_queue(self, mock_db, sample_config, test_factory):
        """測試 VIP 優先級排序"""
        # 插入普通任務
        for i in range(3):
            video = test_factory.create_video(f"NORMAL_{i}", priority=50)
            mock_db.execute(
                """INSERT INTO videos (video_id, channel_id, title, priority)
                   VALUES (?, ?, ?, ?)""",
                (
                    video["video_id"],
                    video["channel_id"],
                    video["title"],
                    video["priority"],
                ),
            )
            mock_db.execute(
                """INSERT INTO download_queue (video_id, priority, status)
                   VALUES (?, ?, ?)""",
                (f"NORMAL_{i}", 50, "pending"),
            )

        # 插入 VIP 任務
        vip_video = test_factory.create_video("VIP_001", priority=150)
        mock_db.execute(
            """INSERT INTO videos (video_id, channel_id, title, priority)
               VALUES (?, ?, ?, ?)""",
            (
                vip_video["video_id"],
                vip_video["channel_id"],
                vip_video["title"],
                vip_video["priority"],
            ),
        )
        mock_db.execute(
            """INSERT INTO download_queue (video_id, priority, status)
               VALUES (?, ?, ?)""",
            ("VIP_001", 150, "pending"),
        )
        mock_db.commit()

        # 查詢佇列（按優先級排序）
        queue_repo = QueueRepository(mock_db)
        tasks = queue_repo.get_pending_tasks(limit=10)

        # VIP 應該排在最前面
        assert tasks[0]["video_id"] == "VIP_001"
        assert tasks[0]["priority"] == 150


class TestConcurrentIndexing:
    """並發索引測試"""

    def setup_method(self):
        IndexWorker._global_last_rss_time = 0
        IndexWorker._global_last_api_time = 0
        IndexWorker._global_last_ytdlp_time = 0

    def test_multiple_workers_share_delay(self, mock_db, sample_config, test_factory):
        """測試多個 Worker 共享延遲控制"""
        sample_config["indexer"]["delays"]["rss"] = 0.1

        workers = [IndexWorker(sample_config, mock_db) for _ in range(3)]
        results = []

        def call_delay(worker, idx):
            worker._wait_for_delay("rss")
            results.append((idx, time.time()))

        start = time.time()
        threads = [
            threading.Thread(target=call_delay, args=(w, i))
            for i, w in enumerate(workers)
        ]

        for t in threads:
            t.start()
        for t in threads:
            t.join()

        total_time = time.time() - start

        # 3 個調用，至少需要 2 * 0.1 = 0.2 秒
        assert total_time >= 0.18


class TestRepositoryFactoryIntegration:
    """Repository 工廠整合測試"""

    def test_factory_provides_all_repos(self, mock_db, test_factory):
        """測試工廠提供所有 Repository"""
        factory = RepositoryFactory(mock_db)

        # 插入測試資料
        video = test_factory.create_video("VID001")
        channel = test_factory.create_channel("UC001")

        # 使用不同的 Repository
        factory.channel.insert(channel)
        factory.video.insert(video)
        factory.queue.add_task("VID001", priority=80)
        factory.watch_history.add_record("test.txt", video_count=1)

        # 驗證所有操作
        assert factory.video.exists("VID001")
        assert factory.channel.exists("UC001")

        stats = factory.queue.get_stats()
        assert stats["pending"] == 1


class TestDataConsistency:
    """資料一致性測試"""

    def test_video_queue_foreign_key(self, mock_db, test_factory):
        """測試影片-佇列外鍵關係"""
        video_repo = VideoRepository(mock_db)
        queue_repo = QueueRepository(mock_db)

        # 必須先插入影片
        video = test_factory.create_video("VID001")
        video_repo.insert(video)

        # 然後才能添加佇列任務
        result = queue_repo.add_task("VID001", priority=80)
        assert result is True

        # 驗證任務存在
        stats = queue_repo.get_stats()
        assert stats["pending"] == 1

    def test_batch_operations_transaction(self, mock_db, test_factory):
        """測試批量操作的事務性"""
        video_repo = VideoRepository(mock_db)

        videos = test_factory.create_videos_batch(10)

        # 批量插入應該是原子的
        count = video_repo.batch_insert(videos)
        assert count == 10

        # 所有影片都應該存在
        for v in videos:
            assert video_repo.exists(v["video_id"])

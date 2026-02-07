"""
VIPHandler 單元測試

測試範圍：
- VIP 佇列檢測
- 暫停/恢復機制
- 事件處理
"""

import pytest
import sys
import os
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "..", "src"))

from modules.queue.vip_handler import VIPHandler


class TestVIPHandlerInit:
    """VIPHandler 初始化測試"""

    def test_init(self, mock_db, sample_config):
        """測試初始化"""
        with patch("modules.queue.vip_handler.event_bus") as mock_event_bus:
            handler = VIPHandler(sample_config, mock_db)

            assert handler.db is mock_db
            assert handler._queue_repo is not None

            # 驗證事件訂閱
            mock_event_bus.subscribe.assert_called_once()


class TestVIPQueueCheck:
    """VIP 佇列檢測測試"""

    def test_check_vip_queue_empty(self, mock_db, sample_config, test_factory):
        """測試空 VIP 佇列"""
        with patch("modules.queue.vip_handler.event_bus"):
            handler = VIPHandler(sample_config, mock_db)

            vip_tasks = handler.check_vip_queue()

            assert vip_tasks == []

    def test_check_vip_queue_with_vip_tasks(self, mock_db, sample_config, test_factory):
        """測試有 VIP 任務的情況"""
        # 插入影片和 VIP 任務
        video = test_factory.create_video("VIP001", priority=150)
        mock_db.execute(
            """INSERT INTO videos (video_id, channel_id, title, priority)
               VALUES (?, ?, ?, ?)""",
            (video["video_id"], video["channel_id"], video["title"], video["priority"]),
        )
        mock_db.execute(
            """INSERT INTO download_queue (video_id, priority, status)
               VALUES (?, ?, ?)""",
            ("VIP001", 150, "pending"),
        )
        mock_db.commit()

        with patch("modules.queue.vip_handler.event_bus"):
            handler = VIPHandler(sample_config, mock_db)

            vip_tasks = handler.check_vip_queue()

            assert len(vip_tasks) == 1
            assert vip_tasks[0]["video_id"] == "VIP001"
            assert vip_tasks[0]["priority"] == 150

    def test_check_vip_queue_excludes_low_priority(
        self, mock_db, sample_config, test_factory
    ):
        """測試排除低優先級任務"""
        # 插入低優先級任務
        video = test_factory.create_video("NORMAL001", priority=50)
        mock_db.execute(
            """INSERT INTO videos (video_id, channel_id, title, priority)
               VALUES (?, ?, ?, ?)""",
            (video["video_id"], video["channel_id"], video["title"], video["priority"]),
        )
        mock_db.execute(
            """INSERT INTO download_queue (video_id, priority, status)
               VALUES (?, ?, ?)""",
            ("NORMAL001", 50, "pending"),
        )
        mock_db.commit()

        with patch("modules.queue.vip_handler.event_bus"):
            handler = VIPHandler(sample_config, mock_db)

            vip_tasks = handler.check_vip_queue()

            assert len(vip_tasks) == 0  # 50 < 100，不是 VIP

    def test_check_vip_queue_excludes_non_pending(
        self, mock_db, sample_config, test_factory
    ):
        """測試排除非 pending 狀態"""
        # 插入 VIP 但已完成的任務
        video = test_factory.create_video("VIP002", priority=150)
        mock_db.execute(
            """INSERT INTO videos (video_id, channel_id, title, priority)
               VALUES (?, ?, ?, ?)""",
            (video["video_id"], video["channel_id"], video["title"], video["priority"]),
        )
        mock_db.execute(
            """INSERT INTO download_queue (video_id, priority, status)
               VALUES (?, ?, ?)""",
            ("VIP002", 150, "completed"),  # 已完成
        )
        mock_db.commit()

        with patch("modules.queue.vip_handler.event_bus"):
            handler = VIPHandler(sample_config, mock_db)

            vip_tasks = handler.check_vip_queue()

            assert len(vip_tasks) == 0


class TestShouldPauseCurrent:
    """暫停判斷測試"""

    def test_should_pause_no_vip(self, mock_db, sample_config):
        """測試無 VIP 時不暫停"""
        with patch("modules.queue.vip_handler.event_bus"):
            handler = VIPHandler(sample_config, mock_db)

            result = handler._should_pause_current()

            assert result is False

    def test_should_pause_with_vip_and_non_vip_processing(
        self, mock_db, sample_config, test_factory
    ):
        """測試有 VIP 且有非 VIP 處理中時暫停"""
        # 插入 VIP pending 任務
        vip_video = test_factory.create_video("VIP001", priority=150)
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
            ("VIP001", 150, "pending"),
        )

        # 插入非 VIP processing 任務
        normal_video = test_factory.create_video("NORMAL001", priority=50)
        mock_db.execute(
            """INSERT INTO videos (video_id, channel_id, title, priority)
               VALUES (?, ?, ?, ?)""",
            (
                normal_video["video_id"],
                normal_video["channel_id"],
                normal_video["title"],
                normal_video["priority"],
            ),
        )
        mock_db.execute(
            """INSERT INTO download_queue (video_id, priority, status)
               VALUES (?, ?, ?)""",
            ("NORMAL001", 50, "processing"),
        )
        mock_db.commit()

        with patch("modules.queue.vip_handler.event_bus"):
            handler = VIPHandler(sample_config, mock_db)

            result = handler._should_pause_current()

            assert result is True

    def test_should_pause_with_vip_but_no_non_vip_processing(
        self, mock_db, sample_config, test_factory
    ):
        """測試有 VIP 但無非 VIP 處理中時不暫停"""
        # 只插入 VIP pending 任務
        vip_video = test_factory.create_video("VIP001", priority=150)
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
            ("VIP001", 150, "pending"),
        )
        mock_db.commit()

        with patch("modules.queue.vip_handler.event_bus"):
            handler = VIPHandler(sample_config, mock_db)

            result = handler._should_pause_current()

            assert result is False  # 沒有非 VIP 處理中，不需暫停


class TestVIPCount:
    """VIP 數量計算測試（DAO 層驗證）"""

    def test_get_vip_count_zero(self, mock_db, sample_config):
        """測試空佇列的 VIP 數量"""
        with patch("modules.queue.vip_handler.event_bus"):
            handler = VIPHandler(sample_config, mock_db)

            count = handler._queue_repo.get_vip_count(min_priority=100)

            assert count == 0

    def test_get_vip_count_multiple(self, mock_db, sample_config, test_factory):
        """測試多個 VIP 任務"""
        # 插入多個 VIP 任務
        for i in range(3):
            video = test_factory.create_video(f"VIP{i}", priority=100 + i * 10)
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
                (f"VIP{i}", 100 + i * 10, "pending"),
            )
        mock_db.commit()

        with patch("modules.queue.vip_handler.event_bus"):
            handler = VIPHandler(sample_config, mock_db)

            count = handler._queue_repo.get_vip_count(min_priority=100)

            assert count == 3


class TestPauseResumeDownloads:
    """暫停/恢復下載測試"""

    def test_pause_current_downloads(self, mock_db, sample_config):
        """測試暫停當前下載（目前只記錄日誌）"""
        with patch("modules.queue.vip_handler.event_bus"):
            handler = VIPHandler(sample_config, mock_db)

            # 不應拋出異常
            handler.pause_current_downloads()

    def test_resume_downloads(self, mock_db, sample_config):
        """測試恢復下載（目前只記錄日誌）"""
        with patch("modules.queue.vip_handler.event_bus"):
            handler = VIPHandler(sample_config, mock_db)

            # 不應拋出異常
            handler.resume_downloads()

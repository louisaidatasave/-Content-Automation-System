"""
RecoveryManager 單元測試

測試範圍：
- Checkpoint 保存/載入
- 失敗任務重試
- 卡住任務恢復
"""

import pytest
import sys
import os
import json
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "..", "src"))

from modules.scheduler.recovery import RecoveryManager


class TestRecoveryManagerInit:
    """RecoveryManager 初始化測試"""

    def test_init(self, mock_db, sample_config):
        """測試初始化"""
        manager = RecoveryManager(sample_config, mock_db)

        assert manager.db is mock_db
        assert manager._queue_repo is not None
        assert manager.checkpoint_file == Path("data/checkpoint.json")


class TestCheckpoint:
    """Checkpoint 測試"""

    def test_save_checkpoint(self, mock_db, sample_config):
        """測試保存 checkpoint"""
        manager = RecoveryManager(sample_config, mock_db)

        with tempfile.TemporaryDirectory() as tmpdir:
            manager.checkpoint_file = Path(tmpdir) / "checkpoint.json"

            state = {"current_task": "VID001", "progress": 50}
            manager.save_checkpoint(state)

            # 驗證文件存在
            assert manager.checkpoint_file.exists()

            # 驗證內容
            with open(manager.checkpoint_file, "r", encoding="utf-8") as f:
                data = json.load(f)

            assert "timestamp" in data
            assert data["state"] == state

    def test_load_checkpoint(self, mock_db, sample_config):
        """測試載入 checkpoint"""
        manager = RecoveryManager(sample_config, mock_db)

        with tempfile.TemporaryDirectory() as tmpdir:
            manager.checkpoint_file = Path(tmpdir) / "checkpoint.json"

            # 先保存
            state = {"current_task": "VID001", "progress": 50}
            manager.save_checkpoint(state)

            # 再載入
            loaded = manager.load_checkpoint()

            assert loaded == state

    def test_load_checkpoint_not_exists(self, mock_db, sample_config):
        """測試載入不存在的 checkpoint"""
        manager = RecoveryManager(sample_config, mock_db)
        manager.checkpoint_file = Path("/nonexistent/checkpoint.json")

        loaded = manager.load_checkpoint()

        assert loaded == {}

    def test_load_checkpoint_invalid_json(self, mock_db, sample_config):
        """測試載入無效 JSON 的 checkpoint"""
        manager = RecoveryManager(sample_config, mock_db)

        with tempfile.TemporaryDirectory() as tmpdir:
            manager.checkpoint_file = Path(tmpdir) / "checkpoint.json"

            # 寫入無效 JSON
            with open(manager.checkpoint_file, "w") as f:
                f.write("invalid json {{{")

            loaded = manager.load_checkpoint()

            assert loaded == {}


class TestRetryFailedTasks:
    """重試失敗任務測試"""

    def test_retry_failed_tasks_none(self, mock_db, sample_config):
        """測試無失敗任務"""
        manager = RecoveryManager(sample_config, mock_db)

        count = manager.retry_failed_tasks()

        assert count == 0

    def test_retry_failed_tasks(self, mock_db, sample_config, test_factory):
        """測試重試失敗任務"""
        # 插入失敗的任務
        for i in range(3):
            video = test_factory.create_video(f"FAIL{i}")
            mock_db.execute(
                """INSERT INTO videos (video_id, channel_id, title)
                   VALUES (?, ?, ?)""",
                (video["video_id"], video["channel_id"], video["title"]),
            )
            mock_db.execute(
                """INSERT INTO download_queue (video_id, priority, status, recovery_count)
                   VALUES (?, ?, ?, ?)""",
                (f"FAIL{i}", 50, "failed", 0),
            )
        mock_db.commit()

        manager = RecoveryManager(sample_config, mock_db)

        count = manager.retry_failed_tasks()

        assert count == 3

        # 驗證狀態已更新
        tasks = mock_db.fetchall(
            "SELECT * FROM download_queue WHERE status = 'pending'"
        )
        assert len(tasks) == 3

        # 驗證 recovery_count 已增加
        for task in tasks:
            assert task["recovery_count"] == 1

    def test_retry_failed_tasks_respects_max_retries(
        self, mock_db, sample_config, test_factory
    ):
        """測試重試次數限制"""
        # 插入已達重試上限的任務
        video = test_factory.create_video("MAXRETRY")
        mock_db.execute(
            """INSERT INTO videos (video_id, channel_id, title)
               VALUES (?, ?, ?)""",
            (video["video_id"], video["channel_id"], video["title"]),
        )
        mock_db.execute(
            """INSERT INTO download_queue (video_id, priority, status, recovery_count)
               VALUES (?, ?, ?, ?)""",
            ("MAXRETRY", 50, "failed", 3),  # 已達上限
        )
        mock_db.commit()

        manager = RecoveryManager(sample_config, mock_db)

        count = manager.retry_failed_tasks()

        assert count == 0  # 不應重試

        # 驗證狀態未改變
        task = mock_db.fetchone(
            "SELECT * FROM download_queue WHERE video_id = ?", ("MAXRETRY",)
        )
        assert task["status"] == "failed"


class TestRecoverStuckTasks:
    """恢復卡住任務測試"""

    def test_recover_stuck_tasks_none(self, mock_db, sample_config):
        """測試無卡住任務"""
        manager = RecoveryManager(sample_config, mock_db)

        count = manager.recover_stuck_tasks()

        assert count == 0

    def test_recover_stuck_tasks(self, mock_db, sample_config, test_factory):
        """測試恢復卡住任務"""
        # 插入 processing 狀態的任務
        for i in range(2):
            video = test_factory.create_video(f"STUCK{i}")
            mock_db.execute(
                """INSERT INTO videos (video_id, channel_id, title)
                   VALUES (?, ?, ?)""",
                (video["video_id"], video["channel_id"], video["title"]),
            )
            mock_db.execute(
                """INSERT INTO download_queue (video_id, priority, status)
                   VALUES (?, ?, ?)""",
                (f"STUCK{i}", 50, "processing"),
            )
        mock_db.commit()

        manager = RecoveryManager(sample_config, mock_db)

        count = manager.recover_stuck_tasks()

        assert count == 2

        # 驗證狀態已重置為 pending
        tasks = mock_db.fetchall(
            "SELECT * FROM download_queue WHERE status = 'pending'"
        )
        assert len(tasks) == 2

    def test_recover_stuck_tasks_uses_dao(self, mock_db, sample_config, test_factory):
        """測試使用 DAO 層"""
        # 插入 processing 任務
        video = test_factory.create_video("STUCK1")
        mock_db.execute(
            """INSERT INTO videos (video_id, channel_id, title)
               VALUES (?, ?, ?)""",
            (video["video_id"], video["channel_id"], video["title"]),
        )
        mock_db.execute(
            """INSERT INTO download_queue (video_id, priority, status)
               VALUES (?, ?, ?)""",
            ("STUCK1", 50, "processing"),
        )
        mock_db.commit()

        manager = RecoveryManager(sample_config, mock_db)

        # 驗證 DAO 被正確使用
        count = manager._queue_repo.reset_processing_to_pending()

        assert count == 1


class TestRecoveryIntegration:
    """整合測試"""

    def test_full_recovery_workflow(self, mock_db, sample_config, test_factory):
        """測試完整恢復流程"""
        # 模擬異常關閉後的狀態
        # 1. 有 processing 任務
        for i in range(2):
            video = test_factory.create_video(f"PROC{i}")
            mock_db.execute(
                """INSERT INTO videos (video_id, channel_id, title)
                   VALUES (?, ?, ?)""",
                (video["video_id"], video["channel_id"], video["title"]),
            )
            mock_db.execute(
                """INSERT INTO download_queue (video_id, priority, status)
                   VALUES (?, ?, ?)""",
                (f"PROC{i}", 50, "processing"),
            )

        # 2. 有 failed 任務
        for i in range(3):
            video = test_factory.create_video(f"FAIL{i}")
            mock_db.execute(
                """INSERT INTO videos (video_id, channel_id, title)
                   VALUES (?, ?, ?)""",
                (video["video_id"], video["channel_id"], video["title"]),
            )
            mock_db.execute(
                """INSERT INTO download_queue (video_id, priority, status, recovery_count)
                   VALUES (?, ?, ?, ?)""",
                (f"FAIL{i}", 50, "failed", 1),
            )

        mock_db.commit()

        manager = RecoveryManager(sample_config, mock_db)

        # 執行恢復
        stuck_count = manager.recover_stuck_tasks()
        retry_count = manager.retry_failed_tasks()

        assert stuck_count == 2
        assert retry_count == 3

        # 驗證最終狀態
        pending = mock_db.fetchall(
            "SELECT * FROM download_queue WHERE status = 'pending'"
        )
        assert len(pending) == 5  # 2 + 3

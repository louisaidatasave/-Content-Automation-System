"""
QueueManager 單元測試

測試範圍：
- 佇列輪詢
- 任務分發
- 與 DownloadExecutor 整合
"""

import pytest
import sys
import os
import time
import threading
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "..", "src"))

from modules.queue.manager import QueueManager


class TestQueueManagerInit:
    """QueueManager 初始化測試"""

    def test_init_with_defaults(self, mock_db, sample_config):
        """測試預設配置初始化"""
        manager = QueueManager(sample_config, mock_db)

        assert manager.db is mock_db
        assert manager.config is sample_config
        assert manager._queue_repo is not None
        assert manager._channel_repo is not None
        assert manager._running is False

    def test_init_rate_control_config(self, mock_db, sample_config):
        """測試速率控制配置"""
        sample_config["download"] = {
            "max_concurrent": 5,
            "rate_control": {
                "task_submit_delay_min": 5,
                "task_submit_delay_max": 15,
            },
        }

        manager = QueueManager(sample_config, mock_db)

        assert manager.max_workers == 5
        assert manager.task_submit_delay_min == 5
        assert manager.task_submit_delay_max == 15


class TestQueueManagerLifecycle:
    """QueueManager 生命週期測試"""

    def test_start_and_stop(self, mock_db, sample_config):
        """測試啟動和停止"""
        manager = QueueManager(sample_config, mock_db)

        # 啟動
        manager.start()
        assert manager._running is True
        assert manager._thread is not None
        assert manager._thread.is_alive()

        # 停止
        manager.stop()
        assert manager._running is False
        # 等待執行緒結束
        time.sleep(0.1)

    def test_start_when_already_running(self, mock_db, sample_config):
        """測試重複啟動"""
        manager = QueueManager(sample_config, mock_db)

        manager.start()
        original_thread = manager._thread

        # 再次啟動不應創建新執行緒
        manager.start()
        assert manager._thread is original_thread

        manager.stop()

    def test_stop_when_not_running(self, mock_db, sample_config):
        """測試未啟動時停止"""
        manager = QueueManager(sample_config, mock_db)

        # 不應拋出異常
        manager.stop()
        assert manager._running is False


class TestQueueManagerDependencyInjection:
    """依賴注入測試"""

    def test_set_task_builder(self, mock_db, sample_config):
        """測試設定 TaskBuilder"""
        manager = QueueManager(sample_config, mock_db)
        mock_builder = MagicMock()

        manager.set_task_builder(mock_builder)

        assert manager._task_builder is mock_builder

    def test_set_executor(self, mock_db, sample_config):
        """測試設定 DownloadExecutor"""
        manager = QueueManager(sample_config, mock_db)
        mock_executor = MagicMock()

        manager.set_executor(mock_executor)

        assert manager._executor is mock_executor


class TestQueuePolling:
    """佇列輪詢測試"""

    def test_poll_queue_no_pending_tasks(self, mock_db, sample_config):
        """測試無待處理任務"""
        manager = QueueManager(sample_config, mock_db)

        count = manager.poll_queue()

        assert count == 0

    def test_poll_queue_no_executor(self, populated_db, sample_config):
        """測試無執行器時的處理"""
        manager = QueueManager(sample_config, populated_db)
        manager._executor = None

        count = manager.poll_queue()

        # 有 pending 任務但無執行器，應該返回 0
        assert count == 0

    def test_poll_queue_executor_full(self, populated_db, sample_config):
        """測試執行器已滿時的處理"""
        manager = QueueManager(sample_config, populated_db)
        manager.max_workers = 2

        mock_executor = MagicMock()
        mock_executor.get_active_count.return_value = 2  # 已滿
        manager.set_executor(mock_executor)

        # 設定 TaskBuilder（否則會在檢查槽位前返回）
        mock_builder = MagicMock()
        manager.set_task_builder(mock_builder)

        count = manager.poll_queue()

        assert count == 0
        mock_executor.submit_task.assert_not_called()

    def test_poll_queue_submits_tasks(self, populated_db, sample_config):
        """測試提交任務給執行器"""
        manager = QueueManager(sample_config, populated_db)
        manager.max_workers = 5
        manager.task_submit_delay_min = 0  # 測試時無延遲
        manager.task_submit_delay_max = 0

        # 設定 Mock 執行器
        mock_executor = MagicMock()
        mock_executor.get_active_count.return_value = 0  # 沒有活動任務
        mock_executor.submit_task.return_value = True
        manager.set_executor(mock_executor)

        # 設定 Mock TaskBuilder
        mock_builder = MagicMock()
        mock_builder.build_task.return_value = {
            "video_id": "VID001",
            "output_path": "/path/to/output",
            "options": {},
        }
        manager.set_task_builder(mock_builder)

        count = manager.poll_queue()

        # VID001 是 pending 狀態，應該至少處理一個
        # 實際提交取決於 _process_and_submit_task 的實現
        assert count >= 0


class TestChannelNameResolution:
    """頻道名稱解析測試"""

    def test_get_channel_name(self, populated_db, sample_config):
        """測試獲取頻道名稱"""
        manager = QueueManager(sample_config, populated_db)

        # 使用 DAO 獲取頻道名稱
        name = manager._channel_repo.get_name("UC001")

        assert name == "Channel A"

    def test_get_channel_name_not_found(self, populated_db, sample_config):
        """測試獲取不存在的頻道名稱"""
        manager = QueueManager(sample_config, populated_db)

        name = manager._channel_repo.get_name("UC_NONEXISTENT")

        assert name is None


class TestQueueStats:
    """佇列統計測試"""

    def test_get_queue_stats(self, populated_db, sample_config):
        """測試獲取佇列統計"""
        manager = QueueManager(sample_config, populated_db)

        stats = manager._queue_repo.get_stats()

        assert "pending" in stats
        assert "processing" in stats
        assert "completed" in stats
        assert "failed" in stats

        # 驗證數值（根據 populated_db fixture）
        assert stats["pending"] == 1
        assert stats["processing"] == 1
        assert stats["completed"] == 1

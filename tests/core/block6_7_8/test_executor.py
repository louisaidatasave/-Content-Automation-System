"""
DownloadExecutor 測試
驗證 D3 修復：Premieres 處理使用 DAO（mark_as_premieres）
"""

import pytest
import time
from concurrent.futures import Future
from unittest.mock import MagicMock, patch

from modules.downloader.executor import DownloadExecutor


class TestDownloadExecutor:
    """DownloadExecutor 測試類"""

    # ========================================================================
    # D3: Premieres 處理 DAO 測試
    # ========================================================================
    def test_d3_uses_queue_repository(self, mock_db, sample_config):
        """D3: 驗證使用 QueueRepository"""
        with patch("modules.downloader.executor.YtdlpWrapper"):
            with patch("modules.downloader.executor.DownloadUI"):
                with patch("modules.downloader.executor.CompletionHandler"):
                    with patch("modules.downloader.executor.ErrorHandler"):
                        with patch("modules.downloader.executor.ProgressTracker"):
                            executor = DownloadExecutor(sample_config, mock_db)

        assert hasattr(executor, "_queue_repo")
        assert executor._queue_repo is not None

    def test_d3_premieres_uses_dao(self, mock_db, sample_config):
        """D3: Premieres 處理使用 mark_as_premieres"""
        # 插入測試任務
        mock_db.execute(
            "INSERT INTO download_queue (video_id, status) VALUES (?, ?)",
            ("VID001", "pending"),
        )
        mock_db.commit()

        with patch("modules.downloader.executor.YtdlpWrapper"):
            with patch("modules.downloader.executor.DownloadUI"):
                with patch("modules.downloader.executor.CompletionHandler"):
                    with patch("modules.downloader.executor.ErrorHandler"):
                        with patch("modules.downloader.executor.ProgressTracker"):
                            executor = DownloadExecutor(sample_config, mock_db)

        # Mock _update_task_status 和其他需要的組件
        executor._update_task_status = MagicMock()
        executor.ui = MagicMock()
        executor.progress_tracker = MagicMock()

        # 創建模擬的 Future 對象
        future = Future()
        future.set_result(
            {"success": False, "error": "Premieres content", "error_type": "premieres"}
        )

        # 模擬 premieres 回調
        executor._on_download_complete("VID001", future)

        # 驗證狀態已更新
        executor._update_task_status.assert_called_with("VID001", "premieres")

    def test_d3_premieres_dao_mark_as_premieres(self, mock_db, sample_config):
        """D3: 驗證 mark_as_premieres 被調用"""
        mock_db.execute(
            "INSERT INTO download_queue (video_id, status) VALUES (?, ?)",
            ("VID001", "pending"),
        )
        mock_db.commit()

        with patch("modules.downloader.executor.YtdlpWrapper"):
            with patch("modules.downloader.executor.DownloadUI"):
                with patch("modules.downloader.executor.CompletionHandler"):
                    with patch("modules.downloader.executor.ErrorHandler"):
                        with patch("modules.downloader.executor.ProgressTracker"):
                            executor = DownloadExecutor(sample_config, mock_db)

        executor._update_task_status = MagicMock()
        executor.ui = MagicMock()
        executor.progress_tracker = MagicMock()

        # Mock DAO 方法
        with patch.object(executor._queue_repo, "mark_as_premieres") as mock_mark:
            mock_mark.return_value = True

            future = Future()
            future.set_result(
                {
                    "success": False,
                    "error": "Premieres content",
                    "error_type": "premieres",
                }
            )

            executor._on_download_complete("VID001", future)

            # 驗證 mark_as_premieres 被調用
            mock_mark.assert_called_once()
            args = mock_mark.call_args[0]
            assert args[0] == "VID001"
            assert isinstance(args[1], int)  # timestamp

    def test_d3_premieres_not_overwrite_timestamp(self, mock_db, sample_config):
        """D3: 不覆蓋已有的 premieres 時間戳"""
        original_timestamp = int(time.time()) - 3600  # 1 小時前

        mock_db.execute(
            "INSERT INTO download_queue (video_id, status, error_message) VALUES (?, ?, ?)",
            ("VID001", "premieres", f"premieres_at:{original_timestamp}"),
        )
        mock_db.commit()

        with patch("modules.downloader.executor.YtdlpWrapper"):
            with patch("modules.downloader.executor.DownloadUI"):
                with patch("modules.downloader.executor.CompletionHandler"):
                    with patch("modules.downloader.executor.ErrorHandler"):
                        with patch("modules.downloader.executor.ProgressTracker"):
                            executor = DownloadExecutor(sample_config, mock_db)

        executor._update_task_status = MagicMock()
        executor.ui = MagicMock()
        executor.progress_tracker = MagicMock()

        future = Future()
        future.set_result(
            {"success": False, "error": "Premieres content", "error_type": "premieres"}
        )

        executor._on_download_complete("VID001", future)

        # 驗證時間戳未被覆蓋（mark_as_premieres 返回 False 表示已存在）
        row = mock_db.fetchone(
            "SELECT error_message FROM download_queue WHERE video_id = ?",
            ("VID001",),
        )
        assert str(original_timestamp) in row["error_message"]

    # ========================================================================
    # 基礎功能測試
    # ========================================================================
    def test_init(self, mock_db, sample_config):
        """測試初始化"""
        with patch("modules.downloader.executor.YtdlpWrapper"):
            with patch("modules.downloader.executor.DownloadUI"):
                with patch("modules.downloader.executor.CompletionHandler"):
                    with patch("modules.downloader.executor.ErrorHandler"):
                        with patch("modules.downloader.executor.ProgressTracker"):
                            executor = DownloadExecutor(sample_config, mock_db)

        assert executor.config == sample_config
        assert executor.max_workers == sample_config["download"]["max_concurrent"]
        assert executor.active_downloads == {}

    def test_get_stats(self, mock_db, sample_config):
        """測試獲取統計"""
        with patch("modules.downloader.executor.YtdlpWrapper"):
            with patch("modules.downloader.executor.DownloadUI"):
                with patch("modules.downloader.executor.CompletionHandler"):
                    with patch("modules.downloader.executor.ErrorHandler"):
                        with patch("modules.downloader.executor.ProgressTracker"):
                            executor = DownloadExecutor(sample_config, mock_db)

        stats = executor.get_stats()

        assert "total" in stats
        assert "completed" in stats
        assert "failed" in stats
        assert "active" in stats

    def test_get_active_count(self, mock_db, sample_config):
        """測試獲取活躍數量"""
        with patch("modules.downloader.executor.YtdlpWrapper"):
            with patch("modules.downloader.executor.DownloadUI"):
                with patch("modules.downloader.executor.CompletionHandler"):
                    with patch("modules.downloader.executor.ErrorHandler"):
                        with patch("modules.downloader.executor.ProgressTracker"):
                            executor = DownloadExecutor(sample_config, mock_db)

        count = executor.get_active_count()

        assert count == 0

    # ========================================================================
    # 狀態更新測試
    # ========================================================================
    def test_update_task_status(self, mock_db, sample_config):
        """測試任務狀態更新"""
        mock_db.execute(
            "INSERT INTO download_queue (video_id, status) VALUES (?, ?)",
            ("VID001", "pending"),
        )
        mock_db.commit()

        with patch("modules.downloader.executor.YtdlpWrapper"):
            with patch("modules.downloader.executor.DownloadUI"):
                with patch("modules.downloader.executor.CompletionHandler"):
                    with patch("modules.downloader.executor.ErrorHandler"):
                        with patch("modules.downloader.executor.ProgressTracker"):
                            executor = DownloadExecutor(sample_config, mock_db)

        executor._update_task_status("VID001", "processing")

        row = mock_db.fetchone(
            "SELECT status FROM download_queue WHERE video_id = ?",
            ("VID001",),
        )
        assert row["status"] == "processing"

    # ========================================================================
    # 完成回調測試
    # ========================================================================
    def test_on_download_complete_success(self, mock_db, sample_config):
        """測試下載成功回調"""
        mock_db.execute(
            "INSERT INTO download_queue (video_id, status) VALUES (?, ?)",
            ("VID001", "processing"),
        )
        mock_db.commit()

        with patch("modules.downloader.executor.YtdlpWrapper"):
            with patch("modules.downloader.executor.DownloadUI"):
                with patch("modules.downloader.executor.CompletionHandler"):
                    with patch("modules.downloader.executor.ErrorHandler"):
                        with patch("modules.downloader.executor.ProgressTracker"):
                            executor = DownloadExecutor(sample_config, mock_db)

        executor._update_task_status = MagicMock()
        executor.ui = MagicMock()
        executor.progress_tracker = MagicMock()

        # 創建 Future 對象
        future = Future()
        future.set_result({"success": True, "file_path": "/path/to/file.mp4"})

        executor._on_download_complete("VID001", future)

        executor._update_task_status.assert_called_with("VID001", "completed")

    def test_on_download_complete_permanent_failure(self, mock_db, sample_config):
        """測試永久失敗回調"""
        mock_db.execute(
            "INSERT INTO download_queue (video_id, status) VALUES (?, ?)",
            ("VID001", "processing"),
        )
        mock_db.commit()

        with patch("modules.downloader.executor.YtdlpWrapper"):
            with patch("modules.downloader.executor.DownloadUI"):
                with patch("modules.downloader.executor.CompletionHandler"):
                    with patch("modules.downloader.executor.ErrorHandler"):
                        with patch("modules.downloader.executor.ProgressTracker"):
                            executor = DownloadExecutor(sample_config, mock_db)

        executor._update_task_status = MagicMock()
        executor.ui = MagicMock()
        executor.progress_tracker = MagicMock()

        # 創建 Future 對象
        future = Future()
        future.set_result(
            {
                "success": False,
                "error": "Video unavailable",
                "error_type": "unavailable",
            }
        )

        executor._on_download_complete("VID001", future)

        executor._update_task_status.assert_called_with("VID001", "unavailable")

    def test_on_download_complete_regular_failure(self, mock_db, sample_config):
        """測試一般失敗回調"""
        mock_db.execute(
            "INSERT INTO download_queue (video_id, status) VALUES (?, ?)",
            ("VID001", "processing"),
        )
        mock_db.commit()

        with patch("modules.downloader.executor.YtdlpWrapper"):
            with patch("modules.downloader.executor.DownloadUI"):
                with patch("modules.downloader.executor.CompletionHandler"):
                    with patch("modules.downloader.executor.ErrorHandler"):
                        with patch("modules.downloader.executor.ProgressTracker"):
                            executor = DownloadExecutor(sample_config, mock_db)

        executor._update_task_status = MagicMock()
        executor.ui = MagicMock()
        executor.progress_tracker = MagicMock()

        # 創建 Future 對象（一般錯誤）
        future = Future()
        future.set_result(
            {
                "success": False,
                "error": "Network error",
                "error_type": "network",
            }
        )

        executor._on_download_complete("VID001", future)

        executor._update_task_status.assert_called_with("VID001", "failed")

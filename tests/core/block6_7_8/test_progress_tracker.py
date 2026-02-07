"""
ProgressTracker 單元測試

測試目標：
- D7: DAO 層使用（update_download_speed 方法）
- 進度緩存功能
- 節流更新（每 10%）
"""

import pytest
import sys
import os
from datetime import datetime
from unittest.mock import MagicMock, patch

# 添加 src 到路徑 (從 tests/core/block6_7_8/ 往上 3 層到專案根目錄)
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "..", "src"))

from modules.downloader.progress_tracker import ProgressTracker


# ============================================================================
# D7: DAO 層使用測試
# ============================================================================
class TestD7DAOUsage:
    """D7 修復驗證：使用 DAO 層 update_download_speed"""

    def test_queue_repo_initialized(self, mock_db):
        """測試：初始化時建立 QueueRepository"""
        tracker = ProgressTracker(mock_db)

        assert tracker._queue_repo is not None

    def test_update_database_uses_dao(self, mock_db):
        """測試：_update_database 使用 DAO 層"""
        tracker = ProgressTracker(mock_db)

        # Mock DAO 方法
        with patch.object(tracker._queue_repo, "update_download_speed") as mock_update:
            mock_update.return_value = True

            progress = {"speed": "10MB/s", "percent": 50}
            tracker._update_database("VID001", progress)

            mock_update.assert_called_once()
            args = mock_update.call_args[0]
            assert args[0] == "VID001"
            assert args[1] == 10.0  # 解析後的速度值

    def test_update_database_parses_speed(self, mock_db):
        """測試：速度解析正確"""
        tracker = ProgressTracker(mock_db)

        with patch.object(tracker._queue_repo, "update_download_speed") as mock_update:
            mock_update.return_value = True

            # 不同格式的速度
            test_cases = [
                ("10MB/s", 10.0),
                ("5.5MB/s", 5.0),  # 只取整數部分
                ("100KB/s", 100.0),
                ("0MB/s", 0.0),
            ]

            for speed_str, expected in test_cases:
                mock_update.reset_mock()
                progress = {"speed": speed_str, "percent": 50}
                tracker._update_database("VID001", progress)

                args = mock_update.call_args[0]
                assert args[1] == expected, (
                    f"Speed {speed_str} should parse to {expected}"
                )

    def test_update_database_handles_exception(self, mock_db):
        """測試：資料庫更新異常不會中斷流程"""
        tracker = ProgressTracker(mock_db)

        with patch.object(
            tracker._queue_repo,
            "update_download_speed",
            side_effect=Exception("DB error"),
        ):
            # 不應拋出異常
            progress = {"speed": "10MB/s", "percent": 50}
            tracker._update_database("VID001", progress)  # 應該不拋出


# ============================================================================
# 進度緩存測試
# ============================================================================
class TestProgressCache:
    """進度緩存功能測試"""

    def test_cache_initialized_empty(self, mock_db):
        """測試：緩存初始為空"""
        tracker = ProgressTracker(mock_db)

        assert tracker.progress_cache == {}

    def test_track_download_updates_cache(self, mock_db):
        """測試：追蹤下載更新緩存"""
        tracker = ProgressTracker(mock_db)

        progress = {"percent": 25, "speed": "10MB/s", "total": "500MB"}

        tracker.track_download("VID001", progress)

        cached = tracker.progress_cache.get("VID001")
        assert cached is not None
        assert cached["percent"] == 25
        assert cached["speed"] == "10MB/s"
        assert cached["total"] == "500MB"
        assert "updated_at" in cached

    def test_track_download_multiple_videos(self, mock_db):
        """測試：追蹤多個影片"""
        tracker = ProgressTracker(mock_db)

        tracker.track_download("VID001", {"percent": 25, "speed": "10MB/s"})
        tracker.track_download("VID002", {"percent": 50, "speed": "15MB/s"})
        tracker.track_download("VID003", {"percent": 75, "speed": "20MB/s"})

        assert len(tracker.progress_cache) == 3
        assert tracker.progress_cache["VID001"]["percent"] == 25
        assert tracker.progress_cache["VID002"]["percent"] == 50
        assert tracker.progress_cache["VID003"]["percent"] == 75

    def test_track_download_updates_existing(self, mock_db):
        """測試：更新現有進度"""
        tracker = ProgressTracker(mock_db)

        tracker.track_download("VID001", {"percent": 25, "speed": "10MB/s"})
        tracker.track_download("VID001", {"percent": 50, "speed": "15MB/s"})

        cached = tracker.progress_cache.get("VID001")
        assert cached["percent"] == 50
        assert cached["speed"] == "15MB/s"

    def test_get_progress(self, mock_db):
        """測試：獲取進度"""
        tracker = ProgressTracker(mock_db)

        tracker.track_download("VID001", {"percent": 50, "speed": "10MB/s"})

        progress = tracker.get_progress("VID001")
        assert progress["percent"] == 50
        assert progress["speed"] == "10MB/s"

    def test_get_progress_nonexistent(self, mock_db):
        """測試：獲取不存在的進度"""
        tracker = ProgressTracker(mock_db)

        progress = tracker.get_progress("NONEXISTENT")
        assert progress == {}

    def test_clear_progress(self, mock_db):
        """測試：清除進度"""
        tracker = ProgressTracker(mock_db)

        tracker.track_download("VID001", {"percent": 50, "speed": "10MB/s"})
        tracker.track_download("VID002", {"percent": 75, "speed": "15MB/s"})

        tracker.clear_progress("VID001")

        assert "VID001" not in tracker.progress_cache
        assert "VID002" in tracker.progress_cache

    def test_clear_progress_nonexistent(self, mock_db):
        """測試：清除不存在的進度"""
        tracker = ProgressTracker(mock_db)

        # 不應拋出異常
        tracker.clear_progress("NONEXISTENT")


# ============================================================================
# 節流更新測試（每 10%）
# ============================================================================
class TestThrottledUpdates:
    """節流更新測試"""

    def test_update_at_10_percent(self, mock_db):
        """測試：10% 時更新資料庫"""
        tracker = ProgressTracker(mock_db)

        with patch.object(tracker, "_update_database") as mock_update:
            tracker.track_download("VID001", {"percent": 10, "speed": "10MB/s"})
            mock_update.assert_called_once()

    def test_update_at_50_percent(self, mock_db):
        """測試：50% 時更新資料庫"""
        tracker = ProgressTracker(mock_db)

        with patch.object(tracker, "_update_database") as mock_update:
            tracker.track_download("VID001", {"percent": 50, "speed": "10MB/s"})
            mock_update.assert_called_once()

    def test_update_at_100_percent(self, mock_db):
        """測試：100% 時更新資料庫"""
        tracker = ProgressTracker(mock_db)

        with patch.object(tracker, "_update_database") as mock_update:
            tracker.track_download("VID001", {"percent": 100, "speed": "10MB/s"})
            mock_update.assert_called_once()

    def test_no_update_at_25_percent(self, mock_db):
        """測試：25% 時不更新資料庫"""
        tracker = ProgressTracker(mock_db)

        with patch.object(tracker, "_update_database") as mock_update:
            tracker.track_download("VID001", {"percent": 25, "speed": "10MB/s"})
            mock_update.assert_not_called()

    def test_no_update_at_33_percent(self, mock_db):
        """測試：33% 時不更新資料庫"""
        tracker = ProgressTracker(mock_db)

        with patch.object(tracker, "_update_database") as mock_update:
            tracker.track_download("VID001", {"percent": 33, "speed": "10MB/s"})
            mock_update.assert_not_called()

    def test_update_at_0_percent(self, mock_db):
        """測試：0% 時更新資料庫"""
        tracker = ProgressTracker(mock_db)

        with patch.object(tracker, "_update_database") as mock_update:
            tracker.track_download("VID001", {"percent": 0, "speed": "0MB/s"})
            mock_update.assert_called_once()

    def test_throttled_update_sequence(self, mock_db):
        """測試：完整進度序列的節流"""
        tracker = ProgressTracker(mock_db)

        with patch.object(tracker, "_update_database") as mock_update:
            # 模擬 0% 到 100% 的進度
            for percent in range(0, 101, 5):
                tracker.track_download(
                    "VID001", {"percent": percent, "speed": "10MB/s"}
                )

            # 只在 0, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100 時更新（11 次）
            assert mock_update.call_count == 11


# ============================================================================
# 邊界情況測試
# ============================================================================
class TestEdgeCases:
    """邊界情況測試"""

    def test_missing_progress_fields(self, mock_db):
        """測試：缺少進度欄位"""
        tracker = ProgressTracker(mock_db)

        # 空進度
        tracker.track_download("VID001", {})

        cached = tracker.progress_cache.get("VID001")
        assert cached["percent"] == 0
        assert cached["speed"] == ""
        assert cached["total"] == ""

    def test_invalid_speed_format(self, mock_db):
        """測試：無效速度格式"""
        tracker = ProgressTracker(mock_db)

        with patch.object(tracker._queue_repo, "update_download_speed") as mock_update:
            # 這會導致解析錯誤，但不應中斷
            progress = {"speed": "invalid", "percent": 10}
            tracker._update_database("VID001", progress)

            # 解析結果為 0
            if mock_update.called:
                args = mock_update.call_args[0]
                assert args[1] == 0.0

    def test_empty_video_id(self, mock_db):
        """測試：空影片 ID"""
        tracker = ProgressTracker(mock_db)

        tracker.track_download("", {"percent": 50, "speed": "10MB/s"})

        assert "" in tracker.progress_cache

    def test_updated_at_timestamp(self, mock_db):
        """測試：更新時間戳"""
        tracker = ProgressTracker(mock_db)

        before = datetime.now()
        tracker.track_download("VID001", {"percent": 50, "speed": "10MB/s"})
        after = datetime.now()

        cached = tracker.progress_cache.get("VID001")
        assert before <= cached["updated_at"] <= after

    def test_concurrent_video_tracking(self, mock_db):
        """測試：並發影片追蹤"""
        tracker = ProgressTracker(mock_db)

        # 交錯更新多個影片
        for i in range(5):
            for vid_num in range(3):
                video_id = f"VID00{vid_num + 1}"
                percent = (i + 1) * 20
                tracker.track_download(
                    video_id, {"percent": percent, "speed": f"{10 + vid_num}MB/s"}
                )

        # 所有影片都應該有最新進度
        assert tracker.progress_cache["VID001"]["percent"] == 100
        assert tracker.progress_cache["VID002"]["percent"] == 100
        assert tracker.progress_cache["VID003"]["percent"] == 100

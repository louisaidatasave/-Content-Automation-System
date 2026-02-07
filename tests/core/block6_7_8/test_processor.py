"""
PostProcessor 測試
驗證 D5 修復：WinError 5 重試機制（safe_move）
驗證 D10 修復：DAO 層使用（update_post_process）
"""

import pytest
import os
import tempfile
import shutil
from pathlib import Path
from unittest.mock import MagicMock, patch, call

from modules.downloader.processor import PostProcessor, safe_move


class TestSafeMove:
    """safe_move 函數測試（D5 修復）"""

    def test_d5_safe_move_success(self, temp_dir):
        """D5: 正常移動成功"""
        src = Path(temp_dir) / "source.txt"
        dst = Path(temp_dir) / "dest.txt"
        src.write_text("test content", encoding="utf-8")

        result = safe_move(str(src), str(dst))

        assert result is True
        assert not src.exists()
        assert dst.exists()
        assert dst.read_text(encoding="utf-8") == "test content"

    def test_d5_safe_move_retry_on_permission_error(self, temp_dir):
        """D5: PermissionError 時重試"""
        src = Path(temp_dir) / "source.txt"
        dst = Path(temp_dir) / "dest.txt"
        src.write_text("test content", encoding="utf-8")

        call_count = 0
        original_move = shutil.move

        def mock_move(s, d):
            nonlocal call_count
            call_count += 1
            if call_count < 3:
                raise PermissionError("Access denied")
            return original_move(s, d)

        with patch("modules.downloader.processor.shutil.move", side_effect=mock_move):
            with patch("modules.downloader.processor.time.sleep"):  # 跳過等待
                result = safe_move(str(src), str(dst), max_retries=5, base_delay=0.1)

        assert result is True
        assert call_count == 3

    def test_d5_safe_move_max_retries_exceeded(self, temp_dir):
        """D5: 超過最大重試次數時拋出異常"""
        src = Path(temp_dir) / "source.txt"
        dst = Path(temp_dir) / "dest.txt"
        src.write_text("test content", encoding="utf-8")

        with patch(
            "modules.downloader.processor.shutil.move",
            side_effect=PermissionError("Access denied"),
        ):
            with patch("modules.downloader.processor.time.sleep"):
                with pytest.raises(PermissionError):
                    safe_move(str(src), str(dst), max_retries=3, base_delay=0.1)


class TestPostProcessor:
    """PostProcessor 測試類"""

    # ========================================================================
    # D10: DAO 層使用測試
    # ========================================================================
    def test_d10_uses_queue_repository(self, mock_db, sample_config):
        """D10: 驗證使用 QueueRepository"""
        processor = PostProcessor(sample_config, mock_db)

        assert hasattr(processor, "_queue_repo")
        assert processor._queue_repo is not None

    def test_d10_update_database_uses_dao(self, mock_db, sample_config):
        """D10: _update_database 使用 DAO"""
        # 插入測試任務
        mock_db.execute(
            "INSERT INTO download_queue (video_id, status) VALUES (?, ?)",
            ("VID001", "processing"),
        )
        mock_db.commit()

        processor = PostProcessor(sample_config, mock_db)

        results = {
            "final_location": "/path/to/final.mp4",
            "warnings": ["warning1", "warning2"],
        }

        processor._update_database("VID001", results)

        # 驗證資料庫已更新
        row = mock_db.fetchone(
            "SELECT final_path, post_processed, post_process_warnings FROM download_queue WHERE video_id = ?",
            ("VID001",),
        )

        assert row is not None
        assert row["final_path"] == "/path/to/final.mp4"
        assert row["post_processed"] == 1
        assert "warning1" in row["post_process_warnings"]

    # ========================================================================
    # 檔案名標準化測試
    # ========================================================================
    def test_sanitize_filename_removes_illegal_chars(self, mock_db, sample_config):
        """測試移除非法字符"""
        processor = PostProcessor(sample_config, mock_db)

        result = processor._sanitize_filename('test<>:"/\\|?*file')

        assert "<" not in result
        assert ">" not in result
        assert ":" not in result
        assert '"' not in result
        assert "/" not in result
        assert "\\" not in result
        assert "|" not in result
        assert "?" not in result
        assert "*" not in result

    def test_sanitize_filename_limits_length(self, mock_db, sample_config):
        """測試檔名長度限制"""
        processor = PostProcessor(sample_config, mock_db)

        long_name = "a" * 300
        result = processor._sanitize_filename(long_name)

        assert len(result) <= 200

    def test_sanitize_filename_removes_extra_spaces(self, mock_db, sample_config):
        """測試移除多餘空格"""
        processor = PostProcessor(sample_config, mock_db)

        result = processor._sanitize_filename("test   multiple   spaces")

        assert "   " not in result
        assert result == "test multiple spaces"

    # ========================================================================
    # 檔案標準化測試
    # ========================================================================
    def test_standardize_filename(self, mock_db, sample_config, temp_dir):
        """測試檔案名標準化"""
        # 建立帶非法字符的檔案
        bad_name = Path(temp_dir) / "test_file.mp4"
        bad_name.touch()

        processor = PostProcessor(sample_config, mock_db)
        task_info = {}

        result = processor._standardize_filename(str(bad_name), task_info)

        # 名稱沒變時應返回原路徑
        assert result == str(bad_name)

    # ========================================================================
    # 檔案整理測試
    # ========================================================================
    def test_organize_files_by_channel(self, mock_db, sample_config, temp_dir):
        """測試按頻道整理"""
        # 設定輸出目錄
        sample_config["download"]["output_path"] = temp_dir

        # 建立測試檔案
        src_file = Path(temp_dir) / "source" / "test.mp4"
        src_file.parent.mkdir(parents=True, exist_ok=True)
        src_file.touch()

        processor = PostProcessor(sample_config, mock_db)
        task_info = {
            "channel_name": "Test Channel",
            "post_process": {"organize_by": "channel"},
        }

        result = processor._organize_files(str(src_file), [], task_info)

        assert result["success"] is True
        assert (
            "Test_Channel" in result["final_location"]
            or "Test Channel" in result["final_location"]
        )

    def test_organize_files_tvshow_format(self, mock_db, sample_config, temp_dir):
        """測試 TV Show 格式整理"""
        sample_config["download"]["output_path"] = temp_dir

        src_file = Path(temp_dir) / "source" / "test.mp4"
        src_file.parent.mkdir(parents=True, exist_ok=True)
        src_file.touch()

        processor = PostProcessor(sample_config, mock_db)
        task_info = {
            "channel_name": "Test Channel",
            "post_process": {"organize_by": "tvshow"},
        }

        result = processor._organize_files(str(src_file), [], task_info)

        assert result["success"] is True
        assert "Season" in result["final_location"]

    # ========================================================================
    # NFO 生成整合測試
    # ========================================================================
    def test_generate_nfo_lazy_init(self, mock_db, sample_config, temp_dir):
        """測試 NFO 生成器延遲初始化"""
        processor = PostProcessor(sample_config, mock_db)

        assert processor._nfo_generator is None

        # 建立測試檔案
        test_file = Path(temp_dir) / "test.mp4"
        test_file.touch()

        task_info = {"video_id": "VID001"}
        processor._generate_nfo(str(test_file), task_info)

        # 現在應該已初始化
        assert processor._nfo_generator is not None

    # ========================================================================
    # 完整流程測試
    # ========================================================================
    def test_process_completed_download_success(self, mock_db, sample_config, temp_dir):
        """測試完整後處理流程"""
        sample_config["download"]["output_path"] = temp_dir

        # 建立測試檔案
        test_file = Path(temp_dir) / "test_video.mp4"
        test_file.write_bytes(b"fake video content")

        # 插入測試任務
        mock_db.execute(
            "INSERT INTO download_queue (video_id, status) VALUES (?, ?)",
            ("VID001", "processing"),
        )
        mock_db.commit()

        processor = PostProcessor(sample_config, mock_db)

        task_info = {
            "video_id": "VID001",
            "channel_name": "Test Channel",
            "post_process": {},  # 無後處理
        }

        with patch.object(processor, "_generate_nfo", return_value={"success": True}):
            result = processor.process_completed_download(
                "VID001", str(test_file), task_info
            )

        assert result["success"] is True
        assert result["video_id"] == "VID001"

    def test_process_completed_download_file_not_exists(self, mock_db, sample_config):
        """測試檔案不存在時返回錯誤"""
        processor = PostProcessor(sample_config, mock_db)

        result = processor.process_completed_download(
            "VID001",
            "/nonexistent/path.mp4",
            {"video_id": "VID001"},
        )

        assert result["success"] is False
        assert "不存在" in result["error"]

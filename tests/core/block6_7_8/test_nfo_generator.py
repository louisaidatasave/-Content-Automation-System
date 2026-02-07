"""
NFOGenerator 測試
驗證 D6 修復：表名 video_archive -> videos
"""

import pytest
import os
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

from modules.downloader.nfo_generator import NFOGenerator


class TestNFOGenerator:
    """NFOGenerator 測試類"""

    # ========================================================================
    # D6: 表名修復測試
    # ========================================================================
    def test_d6_uses_correct_table_name(self, mock_db, sample_config):
        """D6: 驗證使用正確的表名 'videos' 而非 'video_archive'"""
        # 插入測試資料到 videos 表
        mock_db.execute(
            """INSERT INTO videos 
               (video_id, channel_id, title, description, duration, upload_date, view_count, thumbnail_url)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                "VID001",
                "UC001",
                "Test Title",
                "Test Desc",
                600,
                "2026-01-24",
                1000,
                "https://example.com/thumb.jpg",
            ),
        )
        mock_db.commit()

        generator = NFOGenerator(sample_config, mock_db)

        # 呼叫 _get_video_info 應該能正確取得資料
        result = generator._get_video_info("VID001")

        assert result is not None
        assert result["video_id"] == "VID001"
        assert result["title"] == "Test Title"

    def test_d6_returns_none_for_missing_video(self, mock_db, sample_config):
        """D6: 不存在的影片應返回 None"""
        generator = NFOGenerator(sample_config, mock_db)
        result = generator._get_video_info("NONEXISTENT")
        assert result is None

    # ========================================================================
    # NFO 生成測試
    # ========================================================================
    def test_generate_episode_nfo(self, mock_db, sample_config, temp_dir):
        """測試單集 NFO 生成"""
        # 建立測試影片檔案
        video_file = Path(temp_dir) / "test_video.mp4"
        video_file.touch()

        generator = NFOGenerator(sample_config, mock_db)

        video_info = {
            "video_id": "VID001",
            "title": "Test Video Title",
            "channel_name": "Test Channel",
            "description": "This is a test description",
            "duration": 600,
            "upload_date": "2026-01-24",
        }
        task_info = {"video_id": "VID001"}

        nfo_path = generator._generate_episode_nfo(
            str(video_file), video_info, task_info
        )

        # 驗證 NFO 檔案已建立
        assert os.path.exists(nfo_path)
        assert nfo_path.endswith(".nfo")

        # 驗證內容包含正確資訊
        with open(nfo_path, "r", encoding="utf-8") as f:
            content = f.read()
            assert "Test Video Title" in content
            assert "episodedetails" in content

    def test_generate_nfo_with_db_info(self, mock_db, sample_config, temp_dir):
        """測試從資料庫獲取資訊生成 NFO"""
        # 插入測試資料
        mock_db.execute(
            """INSERT INTO videos 
               (video_id, channel_id, title, description, duration, upload_date, view_count, thumbnail_url)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                "VID001",
                "UC001",
                "DB Title",
                "DB Description",
                1200,
                "2026-01-20",
                5000,
                "https://example.com/thumb.jpg",
            ),
        )
        mock_db.commit()

        # 建立測試檔案
        video_file = Path(temp_dir) / "test_video.mp4"
        video_file.touch()

        generator = NFOGenerator(sample_config, mock_db)
        task_info = {"video_id": "VID001", "title": "Task Title"}

        result = generator.generate_nfo(str(video_file), task_info)

        assert result["success"] is True
        assert result["nfo_file"] is not None

        # 驗證使用了 DB 資訊
        with open(result["nfo_file"], "r", encoding="utf-8") as f:
            content = f.read()
            assert "DB Title" in content

    def test_generate_nfo_fallback_to_task_info(self, mock_db, sample_config, temp_dir):
        """測試無 DB 資料時回退到 task_info"""
        video_file = Path(temp_dir) / "test_video.mp4"
        video_file.touch()

        generator = NFOGenerator(sample_config, mock_db)
        task_info = {
            "video_id": "NONEXISTENT",
            "title": "Fallback Title",
            "channel_name": "Fallback Channel",
        }

        result = generator.generate_nfo(str(video_file), task_info)

        assert result["success"] is True

    # ========================================================================
    # tvshow.nfo 測試
    # ========================================================================
    def test_generate_tvshow_nfo(self, mock_db, sample_config, temp_dir):
        """測試頻道 NFO 生成"""
        video_file = Path(temp_dir) / "test_video.mp4"
        video_file.touch()

        generator = NFOGenerator(sample_config, mock_db)
        video_info = {
            "channel_name": "Test Channel",
            "channel_id": "UC001",
        }

        result = generator._generate_tvshow_nfo(str(video_file), video_info)

        assert result is not None
        assert "tvshow.nfo" in result
        assert os.path.exists(result)

    def test_tvshow_nfo_not_overwritten(self, mock_db, sample_config, temp_dir):
        """測試已存在的 tvshow.nfo 不會被覆蓋"""
        # 預先建立 tvshow.nfo
        tvshow_nfo = Path(temp_dir) / "tvshow.nfo"
        tvshow_nfo.write_text("existing content", encoding="utf-8")

        video_file = Path(temp_dir) / "test_video.mp4"
        video_file.touch()

        generator = NFOGenerator(sample_config, mock_db)
        video_info = {"channel_name": "New Channel", "channel_id": "UC001"}

        result = generator._generate_tvshow_nfo(str(video_file), video_info)

        # 應返回現有檔案路徑
        assert result == str(tvshow_nfo)

        # 內容應保持不變
        assert tvshow_nfo.read_text(encoding="utf-8") == "existing content"

    # ========================================================================
    # XML 格式化測試
    # ========================================================================
    def test_xml_indent(self, mock_db, sample_config):
        """測試 XML 縮排功能"""
        import xml.etree.ElementTree as ET

        generator = NFOGenerator(sample_config, mock_db)

        root = ET.Element("test")
        child = ET.SubElement(root, "child")
        child.text = "value"

        generator._indent_xml(root)

        # 驗證有縮排
        assert "\n" in ET.tostring(root, encoding="unicode")

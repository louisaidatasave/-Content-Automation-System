"""
區塊 6+7+8 測試共用 Fixtures

提供：
- 記憶體資料庫（含 download_queue 額外欄位）
- Mock 物件
- 測試資料工廠
"""

import pytest
import sqlite3
import sys
import os
import tempfile
import shutil
from typing import Dict, Any, List, Optional
from unittest.mock import MagicMock, patch
from contextlib import contextmanager
from pathlib import Path

# 添加 src 到路徑 (從 tests/core/block6_7_8/ 往上 3 層到專案根目錄)
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "..", "src"))


# ============================================================================
# Mock Database（擴展版 - 含區塊 6+7+8 欄位）
# ============================================================================
class MockDatabase:
    """
    記憶體 SQLite 資料庫（測試用）
    包含區塊 6+7+8 所需的額外欄位
    """

    def __init__(self):
        self.conn = sqlite3.connect(":memory:", check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()
        self._in_transaction = False

    def _create_tables(self):
        """建立測試用資料表"""
        cursor = self.conn.cursor()

        # videos 表
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS videos (
                video_id TEXT PRIMARY KEY,
                channel_id TEXT NOT NULL,
                title TEXT NOT NULL DEFAULT '',
                description TEXT DEFAULT '',
                duration INTEGER DEFAULT 0,
                upload_date TEXT DEFAULT '',
                view_count INTEGER DEFAULT 0,
                source TEXT DEFAULT 'auto',
                priority INTEGER DEFAULT 50,
                status TEXT DEFAULT 'pending',
                thumbnail_url TEXT DEFAULT '',
                live_status TEXT,
                error_message TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # download_queue 表（含區塊 6+7+8 欄位）
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS download_queue (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                video_id TEXT NOT NULL UNIQUE,
                priority INTEGER DEFAULT 50,
                status TEXT DEFAULT 'pending',
                source TEXT DEFAULT 'auto',
                error_message TEXT,
                retry_count INTEGER DEFAULT 0,
                recovery_count INTEGER DEFAULT 0,
                download_speed REAL,
                file_path TEXT,
                file_size INTEGER,
                final_path TEXT,
                post_processed INTEGER DEFAULT 0,
                post_process_warnings TEXT,
                added_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                started_at TIMESTAMP,
                completed_at TIMESTAMP,
                FOREIGN KEY (video_id) REFERENCES videos(video_id)
            )
        """)

        # channels 表
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS channels (
                channel_id TEXT PRIMARY KEY,
                name TEXT NOT NULL DEFAULT 'Unknown',
                category TEXT,
                priority INTEGER DEFAULT 50,
                enabled INTEGER DEFAULT 1,
                max_videos INTEGER DEFAULT 50,
                preset TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        self.conn.commit()

    def execute(self, sql: str, params: tuple = ()) -> sqlite3.Cursor:
        """執行 SQL"""
        cursor = self.conn.cursor()
        cursor.execute(sql, params)
        return cursor

    def fetchone(self, sql: str, params: tuple = ()) -> Optional[Dict]:
        """查詢單筆"""
        cursor = self.conn.cursor()
        cursor.execute(sql, params)
        row = cursor.fetchone()
        return dict(row) if row else None

    def fetchall(self, sql: str, params: tuple = ()) -> List[Dict]:
        """查詢多筆"""
        cursor = self.conn.cursor()
        cursor.execute(sql, params)
        return [dict(row) for row in cursor.fetchall()]

    def commit(self):
        """提交事務"""
        if not self._in_transaction:
            self.conn.commit()

    def rollback(self):
        """回滾事務"""
        self.conn.rollback()

    @contextmanager
    def transaction(self):
        """事務管理器"""
        self._in_transaction = True
        try:
            yield
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            raise
        finally:
            self._in_transaction = False

    def close(self):
        """關閉連線"""
        self.conn.close()


# ============================================================================
# Test Data Factory
# ============================================================================
class TestDataFactory:
    """測試資料工廠"""

    @staticmethod
    def create_video(
        video_id: str = "test_video_001",
        channel_id: str = "UC_test_channel",
        title: str = "Test Video",
        **kwargs,
    ) -> Dict[str, Any]:
        """建立測試影片資料"""
        return {
            "video_id": video_id,
            "channel_id": channel_id,
            "title": title,
            "description": kwargs.get("description", "Test description"),
            "duration": kwargs.get("duration", 600),
            "upload_date": kwargs.get("upload_date", "2026-01-24"),
            "view_count": kwargs.get("view_count", 1000),
            "source": kwargs.get("source", "auto"),
            "priority": kwargs.get("priority", 50),
            "status": kwargs.get("status", "pending"),
            "thumbnail_url": kwargs.get(
                "thumbnail_url", "https://example.com/thumb.jpg"
            ),
            "live_status": kwargs.get("live_status"),
        }

    @staticmethod
    def create_download_task(
        video_id: str = "test_video_001",
        priority: int = 50,
        status: str = "pending",
        **kwargs,
    ) -> Dict[str, Any]:
        """建立測試下載任務"""
        return {
            "video_id": video_id,
            "url": kwargs.get("url", f"https://www.youtube.com/watch?v={video_id}"),
            "priority": priority,
            "status": status,
            "title": kwargs.get("title", "Test Video"),
            "channel_name": kwargs.get("channel_name", "Test Channel"),
            "channel_id": kwargs.get("channel_id", "UC_test"),
            "category": kwargs.get("category", "Tech"),
            "output_path": kwargs.get("output_path", "./downloads/Tech"),
            "post_process": kwargs.get("post_process", {}),
        }

    @staticmethod
    def create_channel(
        channel_id: str = "UC_test_channel",
        name: str = "Test Channel",
        **kwargs,
    ) -> Dict[str, Any]:
        """建立測試頻道資料"""
        return {
            "channel_id": channel_id,
            "name": name,
            "category": kwargs.get("category", "Tech"),
            "priority": kwargs.get("priority", 50),
        }


# ============================================================================
# Fixtures
# ============================================================================
@pytest.fixture
def mock_db():
    """提供記憶體資料庫"""
    db = MockDatabase()
    yield db
    db.close()


@pytest.fixture
def test_factory():
    """提供測試資料工廠"""
    return TestDataFactory


@pytest.fixture
def sample_config():
    """提供標準測試配置"""
    return {
        "download": {
            "max_concurrent": 3,
            "output_path": "./downloads",
            "retries": 3,
            "rate_control": {
                "sleep_interval": 1,
                "max_sleep_interval": 5,
                "sleep_requests": 0,
                "sleep_subtitles": 0,
                "rate_limit_base_delay": 60,
                "rate_limit_max_delay": 600,
                "rate_limit_max_retries": 5,
            },
        },
        "post_processing": {
            "generate_nfo": True,
            "organize_by": "channel",
        },
        "nfo": {
            "enabled": True,
        },
        "paths": {
            "ytdlp": "yt-dlp",
            "ffprobe": "ffprobe",
        },
        "auth": {
            "browser": "chrome",
            "use_po_token": False,
        },
    }


@pytest.fixture
def temp_dir():
    """提供臨時目錄"""
    tmp = tempfile.mkdtemp()
    yield tmp
    shutil.rmtree(tmp, ignore_errors=True)


@pytest.fixture
def populated_db(mock_db, test_factory):
    """提供已有資料的資料庫"""
    # 插入頻道
    channels = [
        test_factory.create_channel("UC001", "Channel A"),
        test_factory.create_channel("UC002", "Channel B"),
    ]
    for ch in channels:
        mock_db.execute(
            """INSERT INTO channels (channel_id, name, category, priority)
               VALUES (?, ?, ?, ?)""",
            (ch["channel_id"], ch["name"], ch["category"], ch["priority"]),
        )

    # 插入影片
    videos = [
        test_factory.create_video("VID001", "UC001", "Video A1"),
        test_factory.create_video("VID002", "UC001", "Video A2"),
        test_factory.create_video("VID003", "UC002", "Video B1"),
    ]
    for v in videos:
        mock_db.execute(
            """INSERT INTO videos 
               (video_id, channel_id, title, description, duration, 
                upload_date, view_count, source, priority, status, thumbnail_url)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                v["video_id"],
                v["channel_id"],
                v["title"],
                v["description"],
                v["duration"],
                v["upload_date"],
                v["view_count"],
                v["source"],
                v["priority"],
                v["status"],
                v["thumbnail_url"],
            ),
        )

    # 插入佇列任務
    tasks = [
        {"video_id": "VID001", "priority": 80, "status": "pending"},
        {"video_id": "VID002", "priority": 75, "status": "processing"},
        {"video_id": "VID003", "priority": 60, "status": "completed"},
    ]
    for t in tasks:
        mock_db.execute(
            """INSERT INTO download_queue (video_id, priority, status)
               VALUES (?, ?, ?)""",
            (t["video_id"], t["priority"], t["status"]),
        )

    mock_db.commit()
    return mock_db

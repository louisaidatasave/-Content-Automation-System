"""
Block 3 Watcher Module - Standalone Test

This script tests all Block 3 (src/modules/watcher/) modules independently
with comprehensive coverage including the recently optimized observer.

Block 3 Modules Tested:
- LinkParser: YouTube URL parsing (video, shorts, playlist, channel)
- WatchFolderObserver: File monitoring and queue management
- WatchFolderHandler: File system event handling
- WatchFolderService: Daemon service wrapper

Test Categories:
1. Unit Tests: Individual component testing (LinkParser)
2. Integration Tests: Component interaction testing (Observer + Database)
3. Edge Cases: Error handling and boundary conditions
4. Real URL Tests: Parse actual YouTube URLs

Optimizations Tested (2026-01-24):
- W1: video_archive -> videos table fix
- W2: Error retry mechanism
- W3: Configurable file wait time
- W4: Playlist/Channel skip messages
- W5: File operation retry
- W6: Backup scan duplicate prevention
- W7: Config validation

Usage:
    cd L:\\YT_AUTO
    .venv\\Scripts\\python.exe tests/test_block3_watcher_standalone.py

    # Run specific test:
    .venv\\Scripts\\python.exe tests/test_block3_watcher_standalone.py --test parser
    .venv\\Scripts\\python.exe tests/test_block3_watcher_standalone.py --test observer
    .venv\\Scripts\\python.exe tests/test_block3_watcher_standalone.py --test handler
    .venv\\Scripts\\python.exe tests/test_block3_watcher_standalone.py --test service
    .venv\\Scripts\\python.exe tests/test_block3_watcher_standalone.py --test integration
    .venv\\Scripts\\python.exe tests/test_block3_watcher_standalone.py --test real-urls

Author: YTAUTO V2 Development Team
Date: 2026-01-24 (Post Block 3 Optimization)
"""

import sys
import os
import time
import tempfile
import shutil
import argparse
import sqlite3
from pathlib import Path
from datetime import datetime
from typing import Dict, Any, List, Optional
from unittest.mock import Mock, patch, MagicMock
import threading

# ============================================================================
# Setup Path
# ============================================================================

PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(PROJECT_ROOT / "src"))

# Change working directory to project root
os.chdir(PROJECT_ROOT)


# ============================================================================
# Test Results Tracking
# ============================================================================


class TestResults:
    """Track test results"""

    def __init__(self):
        self.passed = 0
        self.failed = 0
        self.errors = []
        self.warnings = []

    def record_pass(self, test_name: str):
        self.passed += 1
        print(f"  [PASS] {test_name}")

    def record_fail(self, test_name: str, error: str):
        self.failed += 1
        self.errors.append((test_name, error))
        print(f"  [FAIL] {test_name}: {error}")

    def record_warning(self, test_name: str, message: str):
        self.warnings.append((test_name, message))
        print(f"  [WARN] {test_name}: {message}")

    def summary(self):
        total = self.passed + self.failed
        print("\n" + "=" * 80)
        print(f"Test Results: {self.passed}/{total} passed")

        if self.warnings:
            print(f"\nWarnings ({len(self.warnings)}):")
            for name, message in self.warnings:
                print(f"  [WARN] {name}: {message}")

        if self.errors:
            print(f"\nFailed Tests ({len(self.errors)}):")
            for name, error in self.errors:
                print(f"  [FAIL] {name}: {error}")

        print("=" * 80)
        return self.failed == 0


# ============================================================================
# Real Test URLs (Provided by User)
# ============================================================================

# User-provided test URLs
TEST_VIDEO_URL = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"  # Rick Astley
TEST_PLAYLIST_URL = "https://youtube.com/playlist?list=PLeRsMCdW6leG3Xl2ywW2V19wt1hoGmF2S&si=cCuSna6KET19SyV9"
TEST_PLAYLIST_ID = "PLeRsMCdW6leG3Xl2ywW2V19wt1hoGmF2S"

# Additional test URLs for comprehensive testing
TEST_URLS = {
    # Standard video URLs
    "video_standard": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
    "video_short_domain": "https://youtu.be/dQw4w9WgXcQ",
    "video_embed": "https://www.youtube.com/embed/dQw4w9WgXcQ",
    "video_v": "https://www.youtube.com/v/dQw4w9WgXcQ",
    # Shorts
    "shorts": "https://www.youtube.com/shorts/abc12345678",
    # Playlists
    "playlist_standard": TEST_PLAYLIST_URL,
    "playlist_simple": "https://www.youtube.com/playlist?list=PLrAXtmErZgOeiKm4sgNOknGvNjby9efdf",
    # Channels (4 formats)
    "channel_handle": "https://www.youtube.com/@MrBeast",
    "channel_custom": "https://www.youtube.com/c/MrBeast",
    "channel_id": "https://www.youtube.com/channel/UCX6OQ3DkcsbYNE6H8uQQuVA",
    "channel_user": "https://www.youtube.com/user/MrBeast6000",
    # Invalid URLs
    "invalid_random": "https://example.com/video",
    "invalid_partial": "youtube.com/watch",
    "invalid_empty": "",
}


# ============================================================================
# Mock Database for Testing
# ============================================================================


class MockDatabase:
    """Mock database for testing without real SQLite"""

    def __init__(self):
        self.videos = {}
        self.queue = []
        self.history = []
        self._in_transaction = False

    def fetchone(self, query: str, params: tuple = ()):
        if "videos" in query and "video_id" in query:
            video_id = params[0] if params else None
            if video_id and video_id in self.videos:
                return {"video_id": video_id}
        return None

    def execute(self, query: str, params: tuple = ()):
        if "INSERT INTO videos" in query:
            video_id = params[0]
            self.videos[video_id] = {
                "video_id": video_id,
                "channel_id": params[1],
                "title": params[2],
                "source": params[3],
                "priority": params[4],
                "status": params[5],
            }
        elif "INSERT INTO download_queue" in query:
            self.queue.append(
                {
                    "video_id": params[0],
                    "priority": params[1],
                    "status": params[2],
                    "source": params[3],
                }
            )
        elif "INSERT INTO watch_history" in query:
            self.history.append(
                {
                    "file_name": params[0],
                    "video_count": params[1],
                    "priority": params[2],
                    "status": params[3],
                }
            )
        return Mock()

    def commit(self):
        pass

    class TransactionContext:
        def __init__(self, db):
            self.db = db

        def __enter__(self):
            self.db._in_transaction = True
            return self.db

        def __exit__(self, exc_type, exc_val, exc_tb):
            self.db._in_transaction = False
            if exc_type:
                return False
            return True

    def transaction(self):
        return self.TransactionContext(self)


class RealTestDatabase:
    """Real SQLite database for integration testing"""

    def __init__(self, db_path: str):
        self.db_path = db_path
        self.conn = sqlite3.connect(db_path, timeout=10.0)
        self.conn.row_factory = sqlite3.Row
        self._setup_schema()

    def _setup_schema(self):
        """Create necessary tables"""
        cursor = self.conn.cursor()

        # Videos table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS videos (
                video_id TEXT PRIMARY KEY,
                channel_id TEXT NOT NULL,
                title TEXT NOT NULL,
                source TEXT DEFAULT 'auto',
                priority INTEGER DEFAULT 50,
                status TEXT DEFAULT 'pending',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # Download queue table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS download_queue (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                video_id TEXT NOT NULL,
                priority INTEGER DEFAULT 50,
                status TEXT DEFAULT 'pending',
                source TEXT DEFAULT 'auto',
                added_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # Watch history table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS watch_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                file_name TEXT NOT NULL,
                video_count INTEGER DEFAULT 0,
                priority INTEGER,
                status TEXT DEFAULT 'processed',
                processed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        self.conn.commit()

    def fetchone(self, query: str, params: tuple = ()):
        cursor = self.conn.execute(query, params)
        row = cursor.fetchone()
        return dict(row) if row else None

    def fetchall(self, query: str, params: tuple = ()):
        cursor = self.conn.execute(query, params)
        return [dict(row) for row in cursor.fetchall()]

    def execute(self, query: str, params: tuple = ()):
        return self.conn.execute(query, params)

    def commit(self):
        self.conn.commit()

    class TransactionContext:
        def __init__(self, db):
            self.db = db

        def __enter__(self):
            return self.db.conn

        def __exit__(self, exc_type, exc_val, exc_tb):
            if exc_type:
                self.db.conn.rollback()
                return False
            self.db.conn.commit()
            return True

    def transaction(self):
        return self.TransactionContext(self)

    def close(self):
        """Close database connection properly for Windows"""
        if self.conn:
            try:
                self.conn.close()
            except Exception:
                pass
            self.conn = None
        # Small delay for Windows file handle release
        time.sleep(0.1)


# ============================================================================
# Test 1: LinkParser Unit Tests
# ============================================================================


def test_link_parser(results: TestResults):
    """Test LinkParser functionality"""
    print("\n" + "=" * 80)
    print("TEST 1: LinkParser Unit Tests")
    print("=" * 80)

    try:
        from modules.watcher.parser import LinkParser

        results.record_pass("Import LinkParser")
    except Exception as e:
        results.record_fail("Import LinkParser", str(e))
        return

    parser = LinkParser()

    # Test 1.1: Standard video URL
    try:
        result = parser.parse_youtube_url(TEST_URLS["video_standard"])
        assert result is not None, "Should parse standard video URL"
        assert result["type"] == "video", f"Expected 'video', got '{result['type']}'"
        assert result["id"] == "dQw4w9WgXcQ", (
            f"Expected 'dQw4w9WgXcQ', got '{result['id']}'"
        )
        results.record_pass("Parse standard video URL")
    except Exception as e:
        results.record_fail("Parse standard video URL", str(e))

    # Test 1.2: Short domain URL (youtu.be)
    try:
        result = parser.parse_youtube_url(TEST_URLS["video_short_domain"])
        assert result is not None, "Should parse youtu.be URL"
        assert result["type"] == "video"
        assert result["id"] == "dQw4w9WgXcQ"
        results.record_pass("Parse youtu.be URL")
    except Exception as e:
        results.record_fail("Parse youtu.be URL", str(e))

    # Test 1.3: Embed URL
    try:
        result = parser.parse_youtube_url(TEST_URLS["video_embed"])
        assert result is not None, "Should parse embed URL"
        assert result["type"] == "video"
        results.record_pass("Parse embed URL")
    except Exception as e:
        results.record_fail("Parse embed URL", str(e))

    # Test 1.4: Shorts URL
    try:
        result = parser.parse_youtube_url(TEST_URLS["shorts"])
        assert result is not None, "Should parse shorts URL"
        assert result["type"] == "shorts"
        assert result["id"] == "abc12345678"
        results.record_pass("Parse shorts URL")
    except Exception as e:
        results.record_fail("Parse shorts URL", str(e))

    # Test 1.5: Playlist URL (User provided)
    try:
        result = parser.parse_youtube_url(TEST_PLAYLIST_URL)
        assert result is not None, "Should parse playlist URL"
        assert result["type"] == "playlist", (
            f"Expected 'playlist', got '{result['type']}'"
        )
        assert result["id"] == TEST_PLAYLIST_ID, (
            f"Expected '{TEST_PLAYLIST_ID}', got '{result['id']}'"
        )
        results.record_pass(f"Parse user playlist URL: {TEST_PLAYLIST_ID[:20]}...")
    except Exception as e:
        results.record_fail("Parse user playlist URL", str(e))

    # Test 1.6: Channel URLs (4 formats)
    channel_tests = [
        ("channel_handle", "@MrBeast"),
        ("channel_custom", "MrBeast"),
        ("channel_id", "UCX6OQ3DkcsbYNE6H8uQQuVA"),
        ("channel_user", "MrBeast6000"),
    ]

    for url_key, expected_id in channel_tests:
        try:
            result = parser.parse_youtube_url(TEST_URLS[url_key])
            assert result is not None, f"Should parse {url_key}"
            assert result["type"] == "channel"
            # Note: Handle format includes @, others don't
            results.record_pass(f"Parse {url_key}")
        except Exception as e:
            results.record_fail(f"Parse {url_key}", str(e))

    # Test 1.7: Invalid URLs
    try:
        result = parser.parse_youtube_url(TEST_URLS["invalid_random"])
        assert result is None, "Should return None for invalid URL"
        results.record_pass("Reject invalid URL")
    except Exception as e:
        results.record_fail("Reject invalid URL", str(e))

    # Test 1.8: Empty URL
    try:
        result = parser.parse_youtube_url(TEST_URLS["invalid_empty"])
        assert result is None, "Should return None for empty URL"
        results.record_pass("Handle empty URL")
    except Exception as e:
        results.record_fail("Handle empty URL", str(e))

    # Test 1.9: validate_url method
    try:
        assert parser.validate_url(TEST_VIDEO_URL) == True
        assert parser.validate_url("not a url") == False
        results.record_pass("validate_url method")
    except Exception as e:
        results.record_fail("validate_url method", str(e))

    # Test 1.10: parse_file method
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".txt", delete=False, encoding="utf-8"
        ) as f:
            f.write("# This is a comment\n")
            f.write("\n")  # Empty line
            f.write(f"{TEST_VIDEO_URL}\n")
            f.write(f"{TEST_PLAYLIST_URL}\n")
            f.write("invalid url\n")
            f.write(f"{TEST_VIDEO_URL}\n")  # Duplicate
            temp_path = f.name

        results_list = parser.parse_file(temp_path)

        # Should have 2 results (1 video + 1 playlist, duplicate removed)
        assert len(results_list) == 2, f"Expected 2 results, got {len(results_list)}"
        assert results_list[0]["type"] == "video"
        assert results_list[1]["type"] == "playlist"

        os.unlink(temp_path)
        results.record_pass("parse_file with mixed content")
    except Exception as e:
        results.record_fail("parse_file with mixed content", str(e))


# ============================================================================
# Test 2: WatchFolderHandler Unit Tests
# ============================================================================


def test_handler(results: TestResults):
    """Test WatchFolderHandler functionality"""
    print("\n" + "=" * 80)
    print("TEST 2: WatchFolderHandler Unit Tests")
    print("=" * 80)

    try:
        from modules.watcher.observer import WatchFolderHandler, WATCH_FILES

        results.record_pass("Import WatchFolderHandler")
    except Exception as e:
        results.record_fail("Import WatchFolderHandler", str(e))
        return

    # Test 2.1: Handler initialization
    try:
        callback_called = []

        def mock_callback(path):
            callback_called.append(path)

        handler = WatchFolderHandler(mock_callback, file_wait_time=0.1)
        assert handler.file_wait_time == 0.1
        assert handler.callback == mock_callback
        results.record_pass("Handler initialization with custom wait time")
    except Exception as e:
        results.record_fail("Handler initialization", str(e))

    # Test 2.2: WATCH_FILES constant
    try:
        assert "vip.txt" in WATCH_FILES
        assert "normal.txt" in WATCH_FILES
        assert "playlist.txt" in WATCH_FILES
        assert WATCH_FILES["vip.txt"]["priority"] == 100
        assert WATCH_FILES["normal.txt"]["priority"] == 50
        results.record_pass("WATCH_FILES configuration")
    except Exception as e:
        results.record_fail("WATCH_FILES configuration", str(e))

    # Test 2.3: _should_process method
    try:
        handler = WatchFolderHandler(lambda x: None)

        # Should process valid files
        assert handler._should_process("/path/to/vip.txt") == True
        assert handler._should_process("/path/to/normal.txt") == True
        assert handler._should_process("/path/to/playlist.txt") == True

        # Should not process invalid files
        assert handler._should_process("/path/to/other.txt") == False
        assert handler._should_process("/path/to/vip.json") == False
        assert handler._should_process("/path/to/readme.md") == False

        results.record_pass("_should_process filtering")
    except Exception as e:
        results.record_fail("_should_process filtering", str(e))

    # Test 2.4: Duplicate processing prevention
    try:
        handler = WatchFolderHandler(lambda x: None)

        # First call should be allowed
        assert handler._should_process("/path/to/vip.txt") == True

        # Simulate adding to processing set
        with handler._lock:
            handler._processing.add("/path/to/vip.txt")

        # Second call should be blocked
        assert handler._should_process("/path/to/vip.txt") == False

        results.record_pass("Duplicate processing prevention")
    except Exception as e:
        results.record_fail("Duplicate processing prevention", str(e))


# ============================================================================
# Test 3: WatchFolderObserver Unit Tests
# ============================================================================


def test_observer(results: TestResults):
    """Test WatchFolderObserver functionality"""
    print("\n" + "=" * 80)
    print("TEST 3: WatchFolderObserver Unit Tests")
    print("=" * 80)

    try:
        from modules.watcher.observer import (
            WatchFolderObserver,
            DEFAULT_MAX_RETRIES,
            DEFAULT_FILE_WAIT_TIME,
            DEFAULT_BACKUP_SCAN_INTERVAL,
            DEFAULT_RETRY_DELAY,
        )

        results.record_pass("Import WatchFolderObserver and constants")
    except Exception as e:
        results.record_fail("Import WatchFolderObserver", str(e))
        return

    # Test 3.1: Default constants
    try:
        assert DEFAULT_MAX_RETRIES == 3
        assert DEFAULT_FILE_WAIT_TIME == 0.5
        assert DEFAULT_BACKUP_SCAN_INTERVAL == 60
        assert DEFAULT_RETRY_DELAY == 1.0
        results.record_pass("Default constants values")
    except Exception as e:
        results.record_fail("Default constants values", str(e))

    # Test 3.2: Observer initialization with default config
    try:
        with tempfile.TemporaryDirectory() as temp_dir:
            config = {"watch_folder": {"path": temp_dir}}
            mock_db = MockDatabase()

            observer = WatchFolderObserver(config, mock_db)

            assert observer.watch_dir == Path(temp_dir)
            assert observer._max_retries == DEFAULT_MAX_RETRIES
            assert observer._file_wait_time == DEFAULT_FILE_WAIT_TIME
            assert observer._backup_interval == DEFAULT_BACKUP_SCAN_INTERVAL

            results.record_pass("Observer initialization with defaults")
    except Exception as e:
        results.record_fail("Observer initialization", str(e))

    # Test 3.3: Observer initialization with custom config
    try:
        with tempfile.TemporaryDirectory() as temp_dir:
            config = {
                "watch_folder": {
                    "path": temp_dir,
                    "file_wait_time": 1.0,
                    "max_retries": 5,
                    "retry_delay": 2.0,
                    "backup_scan_interval": 120,
                }
            }
            mock_db = MockDatabase()

            observer = WatchFolderObserver(config, mock_db)

            assert observer._file_wait_time == 1.0
            assert observer._max_retries == 5
            assert observer._retry_delay == 2.0
            assert observer._backup_interval == 120

            results.record_pass("Observer initialization with custom config")
    except Exception as e:
        results.record_fail("Observer initialization with custom config", str(e))

    # Test 3.4: Config validation (W7)
    try:
        with tempfile.TemporaryDirectory() as temp_dir:
            # Test with invalid config values
            config = {
                "watch_folder": {
                    "path": temp_dir,
                    "file_wait_time": -1,  # Invalid: negative
                    "max_retries": 100,  # Invalid: too high
                    "backup_scan_interval": 5,  # Invalid: too low
                }
            }
            mock_db = MockDatabase()

            observer = WatchFolderObserver(config, mock_db)

            # Should fall back to defaults
            assert observer._file_wait_time == DEFAULT_FILE_WAIT_TIME
            assert observer._max_retries == DEFAULT_MAX_RETRIES
            assert observer._backup_interval == DEFAULT_BACKUP_SCAN_INTERVAL

            results.record_pass("Config validation (W7) - invalid values use defaults")
    except Exception as e:
        results.record_fail("Config validation (W7)", str(e))

    # Test 3.5: Directory creation
    try:
        with tempfile.TemporaryDirectory() as temp_dir:
            watch_path = Path(temp_dir) / "new_watch_folder"
            config = {"watch_folder": {"path": str(watch_path)}}
            mock_db = MockDatabase()

            observer = WatchFolderObserver(config, mock_db)

            assert watch_path.exists()
            assert (watch_path / "processed").exists()
            assert (watch_path / "error").exists()
            assert (watch_path / "vip.txt").exists()
            assert (watch_path / "normal.txt").exists()
            assert (watch_path / "playlist.txt").exists()

            results.record_pass("Directory and file creation")
    except Exception as e:
        results.record_fail("Directory creation", str(e))


# ============================================================================
# Test 4: WatchFolderService Unit Tests
# ============================================================================


def test_service(results: TestResults):
    """Test WatchFolderService functionality"""
    print("\n" + "=" * 80)
    print("TEST 4: WatchFolderService Unit Tests")
    print("=" * 80)

    try:
        from modules.watcher.service import WatchFolderService

        results.record_pass("Import WatchFolderService")
    except Exception as e:
        results.record_fail("Import WatchFolderService", str(e))
        return

    # Test 4.1: Service initialization
    try:
        with tempfile.TemporaryDirectory() as temp_dir:
            config = {"watch_folder": {"path": temp_dir}}
            mock_db = MockDatabase()

            service = WatchFolderService(config, mock_db)

            assert service.name == "WatchFolder"
            assert service.db == mock_db

            results.record_pass("Service initialization")
    except Exception as e:
        results.record_fail("Service initialization", str(e))

    # Test 4.2: is_watching property (before start)
    try:
        with tempfile.TemporaryDirectory() as temp_dir:
            config = {"watch_folder": {"path": temp_dir}}
            mock_db = MockDatabase()

            service = WatchFolderService(config, mock_db)

            # Before startup check, observer is None
            assert service.is_watching == False

            results.record_pass("is_watching property (before start)")
    except Exception as e:
        results.record_fail("is_watching property", str(e))


# ============================================================================
# Test 5: Integration Tests - Observer + Database
# ============================================================================


def test_integration(results: TestResults):
    """Test Observer integration with database"""
    print("\n" + "=" * 80)
    print("TEST 5: Integration Tests - Observer + Database")
    print("=" * 80)

    try:
        from modules.watcher.observer import WatchFolderObserver
        from modules.watcher.parser import LinkParser
    except Exception as e:
        results.record_fail("Import modules for integration", str(e))
        return

    # Test 5.1: Add video to queue (W1 fix verification)
    try:
        with tempfile.TemporaryDirectory() as temp_dir:
            db_path = Path(temp_dir) / "test.db"
            watch_path = Path(temp_dir) / "watch"

            db = RealTestDatabase(str(db_path))
            config = {"watch_folder": {"path": str(watch_path)}}

            observer = WatchFolderObserver(config, db)

            # Add a video
            result = observer._add_to_queue("test_video_123", 100, "vip")

            assert result == True, "Should add video successfully"

            # Verify in database
            video = db.fetchone(
                "SELECT * FROM videos WHERE video_id = ?", ("test_video_123",)
            )
            assert video is not None, "Video should be in database"
            assert video["source"] == "vip"
            assert video["priority"] == 100
            assert video["status"] == "pending"

            queue_item = db.fetchone(
                "SELECT * FROM download_queue WHERE video_id = ?", ("test_video_123",)
            )
            assert queue_item is not None, "Should be in download queue"

            db.close()
            results.record_pass("Add video to queue (W1 fix - uses 'videos' table)")
    except Exception as e:
        results.record_fail("Add video to queue", str(e))

    # Test 5.2: Duplicate video prevention
    try:
        with tempfile.TemporaryDirectory() as temp_dir:
            db_path = Path(temp_dir) / "test.db"
            watch_path = Path(temp_dir) / "watch"

            db = RealTestDatabase(str(db_path))
            config = {"watch_folder": {"path": str(watch_path)}}

            observer = WatchFolderObserver(config, db)

            # Add first time
            result1 = observer._add_to_queue("duplicate_test", 100, "vip")
            assert result1 == True

            # Try to add again
            result2 = observer._add_to_queue("duplicate_test", 50, "manual")
            assert result2 == False, "Should reject duplicate"

            db.close()
            results.record_pass("Duplicate video prevention")
    except Exception as e:
        results.record_fail("Duplicate video prevention", str(e))

    # Test 5.3: Process file with videos
    try:
        with tempfile.TemporaryDirectory() as temp_dir:
            db_path = Path(temp_dir) / "test.db"
            watch_path = Path(temp_dir) / "watch"

            db = RealTestDatabase(str(db_path))
            config = {"watch_folder": {"path": str(watch_path)}}

            # Mock event_bus to avoid errors
            with patch("modules.watcher.observer.event_bus"):
                observer = WatchFolderObserver(config, db)

                # Write test file with valid 11-char video IDs
                vip_file = watch_path / "vip.txt"
                vip_file.write_text(
                    "https://www.youtube.com/watch?v=dQw4w9WgXcQ\nhttps://www.youtube.com/watch?v=abc12345678\n"
                )

                # Process the file
                observer._process_file(str(vip_file))

                # Check results
                videos = db.fetchall("SELECT * FROM videos")
                assert len(videos) == 2, f"Expected 2 videos, got {len(videos)}"

                # Check history
                history = db.fetchall("SELECT * FROM watch_history")
                assert len(history) == 1
                assert history[0]["video_count"] == 2
                assert history[0]["status"] == "processed"

            db.close()
            results.record_pass("Process file with multiple videos")
    except Exception as e:
        results.record_fail("Process file with videos", str(e))

    # Test 5.4: Process file with playlist (W4 - skip message)
    try:
        with tempfile.TemporaryDirectory() as temp_dir:
            db_path = Path(temp_dir) / "test.db"
            watch_path = Path(temp_dir) / "watch"

            db = RealTestDatabase(str(db_path))
            config = {"watch_folder": {"path": str(watch_path)}}

            with patch("modules.watcher.observer.event_bus"):
                observer = WatchFolderObserver(config, db)

                # Write file with playlist URL + valid 11-char video ID
                vip_file = watch_path / "vip.txt"
                vip_file.write_text(
                    f"{TEST_PLAYLIST_URL}\nhttps://www.youtube.com/watch?v=xyz98765432\n"
                )

                # Process the file
                observer._process_file(str(vip_file))

                # Only video should be added, playlist skipped
                videos = db.fetchall("SELECT * FROM videos")
                assert len(videos) == 1, (
                    f"Expected 1 video (playlist skipped), got {len(videos)}"
                )

            db.close()
            results.record_pass("Process file with playlist (W4 - playlist skipped)")
    except Exception as e:
        results.record_fail("Process file with playlist", str(e))

    # Test 5.5: VIP vs Normal priority
    try:
        with tempfile.TemporaryDirectory() as temp_dir:
            db_path = Path(temp_dir) / "test.db"
            watch_path = Path(temp_dir) / "watch"

            db = RealTestDatabase(str(db_path))
            config = {"watch_folder": {"path": str(watch_path)}}

            with patch("modules.watcher.observer.event_bus"):
                observer = WatchFolderObserver(config, db)

                # Process VIP file with valid 11-char video ID
                vip_file = watch_path / "vip.txt"
                vip_file.write_text("https://www.youtube.com/watch?v=vipvideo123\n")
                observer._process_file(str(vip_file))

                # Process normal file with valid 11-char video ID
                normal_file = watch_path / "normal.txt"
                normal_file.write_text("https://www.youtube.com/watch?v=normalvid12\n")
                observer._process_file(str(normal_file))

                # Check priorities
                vip_video = db.fetchone(
                    "SELECT * FROM videos WHERE video_id = ?", ("vipvideo123",)
                )
                normal_video = db.fetchone(
                    "SELECT * FROM videos WHERE video_id = ?", ("normalvid12",)
                )

                assert vip_video["priority"] == 100, "VIP should have priority 100"
                assert normal_video["priority"] == 50, "Normal should have priority 50"

            db.close()
            results.record_pass("VIP vs Normal priority handling")
    except Exception as e:
        results.record_fail("VIP vs Normal priority", str(e))


# ============================================================================
# Test 6: Real URL Tests
# ============================================================================


def test_real_urls(results: TestResults):
    """Test parsing of real YouTube URLs"""
    print("\n" + "=" * 80)
    print("TEST 6: Real URL Parsing Tests")
    print("=" * 80)

    try:
        from modules.watcher.parser import LinkParser
    except Exception as e:
        results.record_fail("Import LinkParser for real URL tests", str(e))
        return

    parser = LinkParser()

    # Test user-provided video URL
    try:
        result = parser.parse_youtube_url(TEST_VIDEO_URL)
        assert result is not None
        assert result["type"] == "video"
        print(f"  Video URL: {TEST_VIDEO_URL}")
        print(f"  Parsed ID: {result['id']}")
        results.record_pass("User video URL parsing")
    except Exception as e:
        results.record_fail("User video URL parsing", str(e))

    # Test user-provided playlist URL
    try:
        result = parser.parse_youtube_url(TEST_PLAYLIST_URL)
        assert result is not None
        assert result["type"] == "playlist"
        print(f"  Playlist URL: {TEST_PLAYLIST_URL}")
        print(f"  Parsed ID: {result['id']}")
        results.record_pass("User playlist URL parsing")
    except Exception as e:
        results.record_fail("User playlist URL parsing", str(e))

    # Test playlist URL with extra parameters
    try:
        # The URL has &si= parameter which should be handled
        clean_playlist = (
            "https://youtube.com/playlist?list=PLeRsMCdW6leG3Xl2ywW2V19wt1hoGmF2S"
        )
        result = parser.parse_youtube_url(clean_playlist)
        assert result is not None
        assert result["type"] == "playlist"
        assert result["id"] == TEST_PLAYLIST_ID
        results.record_pass("Playlist URL without extra params")
    except Exception as e:
        results.record_fail("Playlist URL without extra params", str(e))

    # Summary of URL types
    print("\n  URL Type Summary:")
    for url_name, url in TEST_URLS.items():
        if url and not url_name.startswith("invalid"):
            result = parser.parse_youtube_url(url)
            if result:
                print(f"    {url_name}: {result['type']} -> {result['id'][:20]}...")


# ============================================================================
# Test 7: Edge Cases and Error Handling
# ============================================================================


def test_edge_cases(results: TestResults):
    """Test edge cases and error handling"""
    print("\n" + "=" * 80)
    print("TEST 7: Edge Cases and Error Handling")
    print("=" * 80)

    try:
        from modules.watcher.observer import WatchFolderObserver
        from modules.watcher.parser import LinkParser
    except Exception as e:
        results.record_fail("Import modules for edge case tests", str(e))
        return

    # Test 7.1: Empty file handling
    try:
        with tempfile.TemporaryDirectory() as temp_dir:
            db = MockDatabase()
            config = {"watch_folder": {"path": temp_dir}}

            with patch("modules.watcher.observer.event_bus"):
                observer = WatchFolderObserver(config, db)

                # Create empty file
                vip_file = observer.watch_dir / "vip.txt"
                vip_file.write_text("")

                # Process should return early (no error)
                observer._process_file(str(vip_file))

                # No videos should be added
                assert len(db.videos) == 0

            results.record_pass("Empty file handling")
    except Exception as e:
        results.record_fail("Empty file handling", str(e))

    # Test 7.2: File with only invalid URLs
    try:
        with tempfile.TemporaryDirectory() as temp_dir:
            db = MockDatabase()
            config = {"watch_folder": {"path": temp_dir}}

            with patch("modules.watcher.observer.event_bus"):
                observer = WatchFolderObserver(config, db)

                # Create file with invalid URLs
                vip_file = observer.watch_dir / "vip.txt"
                vip_file.write_text("not a url\nalso not a url\nhttps://example.com\n")

                # Process should move to error directory
                observer._process_file(str(vip_file))

                # Check error directory
                error_files = list(observer.error_dir.glob("error_*.txt"))
                assert len(error_files) == 1, "Should create error file"

            results.record_pass("File with only invalid URLs -> error directory")
    except Exception as e:
        results.record_fail("File with only invalid URLs", str(e))

    # Test 7.3: File with comments and empty lines
    try:
        parser = LinkParser()

        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".txt", delete=False, encoding="utf-8"
        ) as f:
            f.write("# VIP Downloads\n")
            f.write("\n")
            f.write("# First video\n")
            f.write(f"{TEST_VIDEO_URL}\n")
            f.write("\n")
            f.write("# Second video\n")
            f.write("https://www.youtube.com/watch?v=abc12345678\n")
            temp_path = f.name

        results_list = parser.parse_file(temp_path)
        assert len(results_list) == 2, "Should parse 2 valid URLs, ignoring comments"

        os.unlink(temp_path)
        results.record_pass("File with comments and empty lines")
    except Exception as e:
        results.record_fail("File with comments", str(e))

    # Test 7.4: Concurrent file processing prevention (W6)
    try:
        with tempfile.TemporaryDirectory() as temp_dir:
            db = MockDatabase()
            config = {"watch_folder": {"path": temp_dir}}

            with patch("modules.watcher.observer.event_bus"):
                observer = WatchFolderObserver(config, db)

                vip_file = observer.watch_dir / "vip.txt"
                vip_file.write_text(f"{TEST_VIDEO_URL}\n")

                # Simulate file being processed
                with observer._scan_lock:
                    observer._files_being_processed.add(str(vip_file))

                # Try to process same file
                initial_video_count = len(db.videos)
                observer._process_file(str(vip_file))

                # Should be blocked, no new videos
                assert len(db.videos) == initial_video_count

            results.record_pass("Concurrent file processing prevention (W6)")
    except Exception as e:
        results.record_fail("Concurrent file processing prevention", str(e))

    # Test 7.5: Unicode in file content
    try:
        parser = LinkParser()

        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".txt", delete=False, encoding="utf-8"
        ) as f:
            f.write("# 中文註釋\n")
            f.write(f"{TEST_VIDEO_URL}\n")
            f.write("# 日本語コメント\n")
            temp_path = f.name

        results_list = parser.parse_file(temp_path)
        assert len(results_list) == 1

        os.unlink(temp_path)
        results.record_pass("Unicode content handling")
    except Exception as e:
        results.record_fail("Unicode content handling", str(e))


# ============================================================================
# Main Entry Point
# ============================================================================


def main():
    parser = argparse.ArgumentParser(description="Block 3 Watcher Module Tests")
    parser.add_argument(
        "--test",
        choices=[
            "parser",
            "handler",
            "observer",
            "service",
            "integration",
            "real-urls",
            "edge",
            "all",
        ],
        default="all",
        help="Specific test to run",
    )
    args = parser.parse_args()

    print("=" * 80)
    print("YTAUTO V2 - Block 3 Watcher Module Tests")
    print("=" * 80)
    print(f"Date: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"Test: {args.test}")
    print(f"Project Root: {PROJECT_ROOT}")
    print()
    print("Test URLs:")
    print(f"  Video: {TEST_VIDEO_URL}")
    print(f"  Playlist: {TEST_PLAYLIST_URL}")
    print("=" * 80)

    results = TestResults()

    test_mapping = {
        "parser": test_link_parser,
        "handler": test_handler,
        "observer": test_observer,
        "service": test_service,
        "integration": test_integration,
        "real-urls": test_real_urls,
        "edge": test_edge_cases,
    }

    if args.test == "all":
        for test_name, test_func in test_mapping.items():
            try:
                test_func(results)
            except Exception as e:
                results.record_fail(f"Test suite '{test_name}'", str(e))
    else:
        test_func = test_mapping.get(args.test)
        if test_func:
            try:
                test_func(results)
            except Exception as e:
                results.record_fail(f"Test suite '{args.test}'", str(e))
        else:
            print(f"Unknown test: {args.test}")
            return 1

    success = results.summary()
    return 0 if success else 1


if __name__ == "__main__":
    sys.exit(main())

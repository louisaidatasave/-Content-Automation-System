"""
IndexWorker 單元測試

測試範圍：
- 三階段索引策略 (RSS → API → yt-dlp)
- 多執行緒延遲控制 (Q2 修復驗證)
- 過濾和優先級計算
- 批量寫入
"""

import pytest
import sys
import os
import time
import threading
from unittest.mock import MagicMock, patch, PropertyMock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "..", "src"))

from modules.indexer.worker import (
    IndexWorker,
    DEFAULT_DELAY_RSS,
    DEFAULT_DELAY_API,
    DEFAULT_DELAY_YTDLP,
)


class TestIndexWorkerInit:
    """IndexWorker 初始化測試"""

    def test_init_with_defaults(self, mock_db, sample_config):
        """測試預設配置初始化"""
        worker = IndexWorker(sample_config, mock_db)

        assert worker.db is mock_db
        assert worker.config is sample_config
        assert worker._video_repo is not None
        assert worker._queue_repo is not None

    def test_init_delay_config(self, mock_db, sample_config):
        """測試延遲配置讀取"""
        sample_config["indexer"]["delays"] = {
            "rss": 15,
            "api": 2,
            "ytdlp": 120,
        }

        worker = IndexWorker(sample_config, mock_db)

        assert worker._delay_rss == 15
        assert worker._delay_api == 2
        assert worker._delay_ytdlp == 120

    def test_init_default_delays(self, mock_db):
        """測試無配置時使用預設延遲"""
        config = {}  # 空配置
        worker = IndexWorker(config, mock_db)

        assert worker._delay_rss == DEFAULT_DELAY_RSS
        assert worker._delay_api == DEFAULT_DELAY_API
        assert worker._delay_ytdlp == DEFAULT_DELAY_YTDLP


class TestDelayControl:
    """延遲控制測試（Q2 修復驗證）"""

    def setup_method(self):
        """每個測試前重置類級別狀態"""
        IndexWorker._global_last_rss_time = 0
        IndexWorker._global_last_api_time = 0
        IndexWorker._global_last_ytdlp_time = 0

    def test_class_level_shared_state(self, mock_db, sample_config):
        """驗證類級別共享狀態"""
        # 確認是類屬性而非實例屬性
        assert hasattr(IndexWorker, "_global_last_rss_time")
        assert hasattr(IndexWorker, "_global_last_api_time")
        assert hasattr(IndexWorker, "_global_last_ytdlp_time")
        assert hasattr(IndexWorker, "_delay_lock")

    def test_delay_lock_exists(self, mock_db, sample_config):
        """驗證鎖機制存在"""
        assert isinstance(IndexWorker._delay_lock, type(threading.Lock()))

    def test_wait_for_delay_rss(self, mock_db, sample_config):
        """測試 RSS 延遲等待"""
        sample_config["indexer"]["delays"]["rss"] = 0.1  # 100ms
        worker = IndexWorker(sample_config, mock_db)

        # 第一次調用不需等待
        start = time.time()
        worker._wait_for_delay("rss")
        first_call_time = time.time() - start

        # 第二次調用需要等待
        start = time.time()
        worker._wait_for_delay("rss")
        second_call_time = time.time() - start

        assert first_call_time < 0.05  # 第一次幾乎不等
        assert second_call_time >= 0.08  # 第二次需要等待接近 100ms

    def test_shared_delay_between_instances(self, mock_db, sample_config):
        """測試多實例共享延遲（Q2 核心驗證）"""
        sample_config["indexer"]["delays"]["rss"] = 0.15  # 150ms

        worker1 = IndexWorker(sample_config, mock_db)
        worker2 = IndexWorker(sample_config, mock_db)

        # worker1 調用
        worker1._wait_for_delay("rss")
        call1_time = IndexWorker._global_last_rss_time

        # worker2 應該等待
        start = time.time()
        worker2._wait_for_delay("rss")
        wait_time = time.time() - start

        # worker2 應該有等待時間
        assert wait_time >= 0.1  # 至少等待一段時間

    def test_concurrent_delay_thread_safety(self, mock_db, sample_config):
        """測試多執行緒下的延遲控制（Q2 並發安全驗證）"""
        sample_config["indexer"]["delays"]["rss"] = 0.1  # 100ms

        workers = [IndexWorker(sample_config, mock_db) for _ in range(3)]
        call_times = []
        errors = []

        def call_with_delay(worker, idx):
            try:
                worker._wait_for_delay("rss")
                call_times.append((idx, time.time()))
            except Exception as e:
                errors.append((idx, str(e)))

        # 同時啟動 3 個執行緒
        threads = [
            threading.Thread(target=call_with_delay, args=(w, i))
            for i, w in enumerate(workers)
        ]

        start = time.time()
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        total_time = time.time() - start

        # 不應該有錯誤
        assert len(errors) == 0

        # 3 個調用應該至少花費 2 * 100ms = 200ms（串行執行）
        assert total_time >= 0.18  # 允許一些誤差

        # 調用應該是按順序的（時間遞增）
        sorted_times = sorted(call_times, key=lambda x: x[1])
        for i in range(len(sorted_times) - 1):
            time_diff = sorted_times[i + 1][1] - sorted_times[i][1]
            assert time_diff >= 0.08  # 每次調用間隔至少 80ms

    def test_different_delay_types_independent(self, mock_db, sample_config):
        """測試不同延遲類型獨立"""
        sample_config["indexer"]["delays"] = {
            "rss": 0.1,
            "api": 0.1,
            "ytdlp": 0.1,
        }

        worker = IndexWorker(sample_config, mock_db)

        # 調用 RSS
        worker._wait_for_delay("rss")
        rss_time = IndexWorker._global_last_rss_time

        # 立即調用 API（不需等待）
        start = time.time()
        worker._wait_for_delay("api")
        api_wait = time.time() - start

        # API 不應該因為 RSS 而等待
        assert api_wait < 0.05


class TestRSSIndexing:
    """RSS 索引測試"""

    def setup_method(self):
        """重置延遲狀態"""
        IndexWorker._global_last_rss_time = 0
        IndexWorker._global_last_api_time = 0
        IndexWorker._global_last_ytdlp_time = 0

    @patch("modules.indexer.worker.requests.get")
    @patch("modules.indexer.worker.feedparser.parse")
    def test_index_channel_from_rss_success(
        self, mock_parse, mock_get, mock_db, sample_config
    ):
        """測試 RSS 索引成功"""
        # Mock HTTP 響應
        mock_response = MagicMock()
        mock_response.content = b"<xml>...</xml>"
        mock_response.raise_for_status = MagicMock()
        mock_get.return_value = mock_response

        # Mock feedparser
        mock_entry = MagicMock()
        mock_entry.yt_videoid = "VID001"
        mock_entry.title = "Test Video"
        mock_entry.get.return_value = "Description"
        mock_entry.published = "2026-01-24"
        mock_entry.media_thumbnail = [{"url": "http://thumb.jpg"}]

        mock_feed = MagicMock()
        mock_feed.entries = [mock_entry]
        mock_parse.return_value = mock_feed

        worker = IndexWorker(sample_config, mock_db)
        videos = worker.index_channel_from_rss("UC_TEST")

        assert len(videos) == 1
        assert videos[0]["video_id"] == "VID001"
        assert videos[0]["title"] == "Test Video"

    @patch("modules.indexer.worker.requests.get")
    def test_index_channel_from_rss_timeout(self, mock_get, mock_db, sample_config):
        """測試 RSS 索引超時處理"""
        mock_get.side_effect = Exception("Connection timeout")

        worker = IndexWorker(sample_config, mock_db)
        videos = worker.index_channel_from_rss("UC_TEST")

        assert videos == []

    @patch("modules.indexer.worker.requests.get")
    @patch("modules.indexer.worker.feedparser.parse")
    def test_index_channel_from_rss_empty_feed(
        self, mock_parse, mock_get, mock_db, sample_config
    ):
        """測試 RSS 空 feed 處理"""
        mock_response = MagicMock()
        mock_response.content = b"<xml></xml>"
        mock_get.return_value = mock_response

        mock_feed = MagicMock()
        mock_feed.entries = []
        mock_parse.return_value = mock_feed

        worker = IndexWorker(sample_config, mock_db)
        videos = worker.index_channel_from_rss("UC_TEST")

        assert videos == []


class TestAPIIndexing:
    """API 索引測試"""

    def setup_method(self):
        IndexWorker._global_last_rss_time = 0
        IndexWorker._global_last_api_time = 0
        IndexWorker._global_last_ytdlp_time = 0

    def test_index_channel_from_api_success(
        self, mock_db, sample_config, mock_youtube_api, test_factory
    ):
        """測試 API 索引成功"""
        worker = IndexWorker(sample_config, mock_db, youtube_api=mock_youtube_api)

        videos = worker.index_channel_from_api("UC_TEST")

        assert len(videos) == 5
        mock_youtube_api.get_channel_videos.assert_called_once_with(
            "UC_TEST", max_results=50
        )

    def test_index_channel_from_api_no_client(self, mock_db, sample_config):
        """測試無 API 客戶端的處理"""
        worker = IndexWorker(sample_config, mock_db, youtube_api=None)

        videos = worker.index_channel_from_api("UC_TEST")

        assert videos == []

    def test_index_channel_from_api_exception(
        self, mock_db, sample_config, mock_youtube_api
    ):
        """測試 API 異常處理"""
        mock_youtube_api.get_channel_videos.side_effect = Exception(
            "API quota exceeded"
        )

        worker = IndexWorker(sample_config, mock_db, youtube_api=mock_youtube_api)
        videos = worker.index_channel_from_api("UC_TEST")

        assert videos == []


class TestThreeStageStrategy:
    """三階段策略測試"""

    def setup_method(self):
        IndexWorker._global_last_rss_time = 0
        IndexWorker._global_last_api_time = 0
        IndexWorker._global_last_ytdlp_time = 0

    @patch.object(IndexWorker, "index_channel_from_rss")
    @patch.object(IndexWorker, "index_channel_from_api")
    @patch.object(IndexWorker, "index_channel_from_ytdlp")
    def test_rss_success_skips_api_and_ytdlp(
        self, mock_ytdlp, mock_api, mock_rss, mock_db, sample_config, test_factory
    ):
        """測試 RSS 成功後跳過 API 和 yt-dlp"""
        mock_rss.return_value = [test_factory.create_video("VID001")]

        worker = IndexWorker(sample_config, mock_db)
        channel = test_factory.create_channel("UC_TEST")

        result = worker.index_channel(channel)

        mock_rss.assert_called_once()
        mock_api.assert_not_called()
        mock_ytdlp.assert_not_called()
        assert result["source"] == "rss"

    @patch.object(IndexWorker, "index_channel_from_rss")
    @patch.object(IndexWorker, "index_channel_from_api")
    @patch.object(IndexWorker, "index_channel_from_ytdlp")
    def test_rss_fail_tries_api(
        self,
        mock_ytdlp,
        mock_api,
        mock_rss,
        mock_db,
        sample_config,
        mock_youtube_api,
        test_factory,
    ):
        """測試 RSS 失敗後嘗試 API"""
        mock_rss.return_value = []
        mock_api.return_value = [test_factory.create_video("VID001")]

        worker = IndexWorker(sample_config, mock_db, youtube_api=mock_youtube_api)
        channel = test_factory.create_channel("UC_TEST")

        result = worker.index_channel(channel)

        mock_rss.assert_called_once()
        mock_api.assert_called_once()
        mock_ytdlp.assert_not_called()
        assert result["source"] == "api"

    @patch.object(IndexWorker, "index_channel_from_rss")
    @patch.object(IndexWorker, "index_channel_from_api")
    @patch.object(IndexWorker, "index_channel_from_ytdlp")
    def test_rss_and_api_fail_tries_ytdlp(
        self,
        mock_ytdlp,
        mock_api,
        mock_rss,
        mock_db,
        sample_config,
        mock_youtube_api,
        test_factory,
    ):
        """測試 RSS 和 API 都失敗後使用 yt-dlp"""
        mock_rss.return_value = []
        mock_api.return_value = []
        mock_ytdlp.return_value = [test_factory.create_video("VID001")]

        worker = IndexWorker(sample_config, mock_db, youtube_api=mock_youtube_api)
        channel = test_factory.create_channel("UC_TEST")

        result = worker.index_channel(channel)

        mock_rss.assert_called_once()
        mock_api.assert_called_once()
        mock_ytdlp.assert_called_once()
        assert result["source"] == "ytdlp"

    @patch.object(IndexWorker, "index_channel_from_rss")
    @patch.object(IndexWorker, "index_channel_from_api")
    @patch.object(IndexWorker, "index_channel_from_ytdlp")
    def test_all_methods_fail(
        self,
        mock_ytdlp,
        mock_api,
        mock_rss,
        mock_db,
        sample_config,
        mock_youtube_api,
        test_factory,
    ):
        """測試所有方法都失敗"""
        mock_rss.return_value = []
        mock_api.return_value = []
        mock_ytdlp.return_value = []

        worker = IndexWorker(sample_config, mock_db, youtube_api=mock_youtube_api)
        channel = test_factory.create_channel("UC_TEST")

        result = worker.index_channel(channel)

        assert result["source"] is None
        assert result["new_videos"] == 0

    @patch.object(IndexWorker, "index_channel_from_rss")
    def test_no_api_client_skips_to_ytdlp(
        self, mock_rss, mock_db, sample_config, test_factory
    ):
        """測試無 API 客戶端時跳過 API 階段"""
        mock_rss.return_value = []

        worker = IndexWorker(sample_config, mock_db, youtube_api=None)

        with patch.object(worker, "index_channel_from_ytdlp") as mock_ytdlp:
            mock_ytdlp.return_value = [test_factory.create_video("VID001")]
            channel = test_factory.create_channel("UC_TEST")

            result = worker.index_channel(channel)

            mock_ytdlp.assert_called_once()
            assert result["source"] == "ytdlp"


class TestBatchSaveVideos:
    """批量保存影片測試"""

    def setup_method(self):
        IndexWorker._global_last_rss_time = 0
        IndexWorker._global_last_api_time = 0
        IndexWorker._global_last_ytdlp_time = 0

    def test_batch_save_new_videos(self, mock_db, sample_config, test_factory):
        """測試批量保存新影片"""
        worker = IndexWorker(sample_config, mock_db)

        videos = test_factory.create_videos_batch(5)
        channel = test_factory.create_channel()

        count = worker._batch_save_videos_to_db(videos, channel)

        assert count == 5

        # 驗證資料庫
        saved = mock_db.fetchall("SELECT * FROM videos")
        assert len(saved) == 5

        queued = mock_db.fetchall("SELECT * FROM download_queue")
        assert len(queued) == 5

    def test_batch_save_skips_existing(self, mock_db, sample_config, test_factory):
        """測試跳過已存在的影片"""
        worker = IndexWorker(sample_config, mock_db)

        # 先插入一個影片
        existing = test_factory.create_video("video_001")
        mock_db.execute(
            """INSERT INTO videos (video_id, channel_id, title) VALUES (?, ?, ?)""",
            (existing["video_id"], existing["channel_id"], existing["title"]),
        )
        mock_db.commit()

        # 嘗試保存包含已存在影片的列表
        videos = test_factory.create_videos_batch(5)  # 包含 video_001
        channel = test_factory.create_channel()

        count = worker._batch_save_videos_to_db(videos, channel)

        # 應該只保存 4 個（跳過 video_001）
        assert count == 4

    def test_batch_save_empty_list(self, mock_db, sample_config, test_factory):
        """測試空列表保存"""
        worker = IndexWorker(sample_config, mock_db)
        channel = test_factory.create_channel()

        count = worker._batch_save_videos_to_db([], channel)

        assert count == 0

    def test_batch_save_handles_none_values(self, mock_db, sample_config, test_factory):
        """測試處理 None 值（Q4 修復驗證）"""
        worker = IndexWorker(sample_config, mock_db)

        # 創建帶有 None 值的影片
        video = test_factory.create_video("VID001")
        video["duration"] = None
        video["view_count"] = None
        video["priority"] = None

        channel = test_factory.create_channel()

        # 不應該拋出異常
        count = worker._batch_save_videos_to_db([video], channel)

        assert count == 1

        # 驗證使用了預設值
        saved = mock_db.fetchone("SELECT * FROM videos WHERE video_id = ?", ("VID001",))
        assert saved["duration"] == 0
        assert saved["view_count"] == 0

        queued = mock_db.fetchone(
            "SELECT * FROM download_queue WHERE video_id = ?", ("VID001",)
        )
        assert queued["priority"] == 50  # 預設優先級

"""
[SPEC 06] Index Worker - 索引工作單元
執行單個頻道的索引工作（三階段策略：RSS → API → yt-dlp）
"""

import logging
import feedparser
import subprocess
import json
import time
import threading
import requests
from typing import Dict, Any, List, Optional, TYPE_CHECKING
from datetime import datetime

from .filter import FilterEngine
from .metadata import MetadataParser
from .priority import PriorityCalculator
from core.repositories import VideoRepository, QueueRepository

if TYPE_CHECKING:
    from ..subscription.youtube_api import YouTubeAPIClient

logger = logging.getLogger(__name__)

# 延遲控制預設值（秒）
DEFAULT_DELAY_RSS = 10  # RSS 請求間隔
DEFAULT_DELAY_API = 1  # API 請求間隔
DEFAULT_DELAY_YTDLP = 60  # yt-dlp 請求間隔（高風險，需要更長延遲）


class IndexWorker:
    """索引工作單元（三階段策略：RSS → API → yt-dlp）"""

    # ===== 類級別共享狀態（多執行緒安全） =====
    # 所有 IndexWorker 實例共享這些時間戳，確保全局延遲控制
    _global_last_rss_time: float = 0
    _global_last_api_time: float = 0
    _global_last_ytdlp_time: float = 0
    _delay_lock = threading.Lock()  # 保護時間戳的讀寫

    def __init__(
        self,
        config: Dict[str, Any],
        database,
        youtube_api: Optional["YouTubeAPIClient"] = None,
    ):
        """
        初始化索引工作單元

        Args:
            config: 配置字典
            database: 資料庫實例
            youtube_api: YouTube API 客戶端（可選，用於三階段策略）
        """
        self.config = config
        self.db = database
        self.youtube_api = youtube_api

        # 初始化 Repository（DAO 層）
        self._video_repo = VideoRepository(database)
        self._queue_repo = QueueRepository(database)

        self.filter_engine = FilterEngine(config)
        self.metadata_parser = MetadataParser()
        self.priority_calculator = PriorityCalculator(config)

        # 從配置讀取延遲設定（可配置化）
        indexer_config = config.get("indexer", {})
        delays = indexer_config.get("delays", {})
        self._delay_rss = delays.get("rss", DEFAULT_DELAY_RSS)
        self._delay_api = delays.get("api", DEFAULT_DELAY_API)
        self._delay_ytdlp = delays.get("ytdlp", DEFAULT_DELAY_YTDLP)

        logger.debug(
            f"[IndexWorker] Delays: RSS={self._delay_rss}s, API={self._delay_api}s, yt-dlp={self._delay_ytdlp}s"
        )

    def _wait_for_delay(self, delay_type: str) -> None:
        """
        等待適當的延遲時間（多執行緒安全）

        使用類級別鎖確保多個 IndexWorker 實例之間正確協調延遲。
        這防止多執行緒同時發送請求，避免觸發速率限制。

        Args:
            delay_type: 延遲類型 ('rss', 'api', 'ytdlp')
        """
        with IndexWorker._delay_lock:
            current_time = time.time()

            if delay_type == "rss":
                elapsed = current_time - IndexWorker._global_last_rss_time
                if elapsed < self._delay_rss:
                    wait_time = self._delay_rss - elapsed
                    logger.debug(
                        f"[IndexWorker] Waiting {wait_time:.1f}s for RSS delay"
                    )
                    time.sleep(wait_time)
                IndexWorker._global_last_rss_time = time.time()

            elif delay_type == "api":
                elapsed = current_time - IndexWorker._global_last_api_time
                if elapsed < self._delay_api:
                    wait_time = self._delay_api - elapsed
                    logger.debug(
                        f"[IndexWorker] Waiting {wait_time:.1f}s for API delay"
                    )
                    time.sleep(wait_time)
                IndexWorker._global_last_api_time = time.time()

            elif delay_type == "ytdlp":
                elapsed = current_time - IndexWorker._global_last_ytdlp_time
                if elapsed < self._delay_ytdlp:
                    wait_time = self._delay_ytdlp - elapsed
                    logger.debug(
                        f"[IndexWorker] Waiting {wait_time:.1f}s for yt-dlp delay"
                    )
                    time.sleep(wait_time)
                IndexWorker._global_last_ytdlp_time = time.time()

    def index_channel(self, channel: Dict[str, Any]) -> Dict[str, Any]:
        """
        索引頻道（三階段策略：RSS → API → yt-dlp）

        Args:
            channel: 頻道配置

        Returns:
            索引結果（不寫入 DB，只返回處理後的影片列表）
        """
        result = {
            "new_videos": 0,
            "filtered_videos": 0,
            "total_videos": 0,
            "videos": [],  # 新增：返回處理後的影片列表（供批量寫入）
            "source": None,  # 新增：記錄數據來源
        }

        videos = []

        # 階段 1: 嘗試 RSS 索引（免費、快速）
        self._wait_for_delay("rss")
        videos = self.index_channel_from_rss(channel["channel_id"])
        if videos:
            result["source"] = "rss"
            logger.debug(
                f"[IndexWorker] RSS success: {channel['name']} ({len(videos)} videos)"
            )

        # 階段 2: RSS 失敗，嘗試 API 索引（付費、可靠）
        if not videos and self.youtube_api and self.youtube_api.has_quota_available():
            logger.info(f"[IndexWorker] RSS failed, trying API: {channel['name']}")
            self._wait_for_delay("api")
            videos = self.index_channel_from_api(channel["channel_id"])
            if videos:
                result["source"] = "api"
                logger.debug(
                    f"[IndexWorker] API success: {channel['name']} ({len(videos)} videos)"
                )

        # 階段 3: API 也失敗，使用 yt-dlp 索引（高風險、最後手段）
        if not videos:
            logger.info(
                f"[IndexWorker] API failed/unavailable, using yt-dlp: {channel['name']}"
            )
            self._wait_for_delay("ytdlp")
            videos = self.index_channel_from_ytdlp(channel["channel_id"])
            if videos:
                result["source"] = "ytdlp"
                logger.debug(
                    f"[IndexWorker] yt-dlp success: {channel['name']} ({len(videos)} videos)"
                )

        if not videos:
            logger.warning(
                f"[IndexWorker] All methods failed for channel: {channel['name']}"
            )
            return result

        result["total_videos"] = len(videos)

        # 應用過濾規則
        filtered_videos = []
        for video in videos:
            if self.filter_engine.check_video(video, channel):
                filtered_videos.append(video)
            else:
                result["filtered_videos"] += 1

        logger.info(
            f"[IndexWorker] {channel['name']}: "
            f"{len(filtered_videos)}/{len(videos)} videos passed filter (source: {result['source']})"
        )

        # 計算優先順序
        for video in filtered_videos:
            priority = self.priority_calculator.calculate(video, channel)
            video["priority"] = priority
            video["channel_name"] = channel.get("name", "")

        # 批量寫入 DB（單一事務，提高效率）
        new_count = self._batch_save_videos_to_db(filtered_videos, channel)

        result["videos"] = filtered_videos
        result["new_videos"] = new_count

        return result

    def index_channel_from_api(self, channel_id: str) -> List[Dict[str, Any]]:
        """
        從 YouTube API 索引頻道（階段 2）

        Args:
            channel_id: 頻道 ID

        Returns:
            影片列表
        """
        if not self.youtube_api:
            logger.debug("[IndexWorker] YouTube API client not available")
            return []

        try:
            logger.debug(f"[IndexWorker] API indexing: {channel_id}")
            videos = self.youtube_api.get_channel_videos(channel_id, max_results=50)

            if videos:
                logger.debug(f"[IndexWorker] API fetched {len(videos)} videos")
            return videos

        except Exception as e:
            logger.debug(f"[IndexWorker] API indexing failed: {e}")
            return []

    def index_channel_from_rss(self, channel_id: str) -> List[Dict[str, Any]]:
        """
        從 RSS Feed 索引頻道

        Args:
            channel_id: 頻道 ID

        Returns:
            影片列表
        """
        rss_url = f"https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}"

        try:
            logger.debug(f"[IndexWorker] RSS indexing: {channel_id}")

            # 使用 requests 獲取 RSS（會自動走 HTTP_PROXY 代理）
            import requests

            response = requests.get(rss_url, timeout=30)
            response.raise_for_status()
            feed = feedparser.parse(response.content)

            if not feed.entries:
                return []

            videos = []
            for entry in feed.entries:
                video = {
                    "video_id": entry.yt_videoid,
                    "channel_id": channel_id,
                    "title": entry.title,
                    "description": entry.get("summary", ""),
                    "upload_date": entry.published,
                    "thumbnail_url": entry.media_thumbnail[0]["url"]
                    if entry.get("media_thumbnail")
                    else "",
                }
                videos.append(video)

            logger.debug(f"[IndexWorker] RSS fetched {len(videos)} videos")
            return videos

        except Exception as e:
            logger.debug(f"[IndexWorker] RSS indexing failed: {e}")
            return []

    def index_channel_from_ytdlp(self, channel_id: str) -> List[Dict[str, Any]]:
        """
        使用 yt-dlp 索引頻道

        Args:
            channel_id: 頻道 ID

        Returns:
            影片列表
        """
        channel_url = f"https://www.youtube.com/channel/{channel_id}/videos"

        try:
            logger.debug(f"[IndexWorker] yt-dlp indexing: {channel_id}")

            # 執行 yt-dlp
            ytdlp_path = self.config.get("paths", {}).get(
                "ytdlp", "tools/bin/yt-dlp.exe"
            )
            cmd = [
                ytdlp_path,
                "--dump-json",
                "--flat-playlist",
                "--playlist-end",
                "50",  # 只獲取最新 50 個影片
                channel_url,
            ]

            result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)

            if result.returncode != 0:
                logger.error(f"[IndexWorker] yt-dlp failed: {result.stderr}")
                return []

            # 解析輸出
            videos = []
            for line in result.stdout.strip().split("\n"):
                if not line:
                    continue

                try:
                    data = json.loads(line)
                    video = self.metadata_parser.parse_ytdlp_output(data)
                    if video:
                        videos.append(video)
                except json.JSONDecodeError:
                    continue

            logger.debug(f"[IndexWorker] yt-dlp fetched {len(videos)} videos")
            return videos

        except subprocess.TimeoutExpired:
            logger.error("[IndexWorker] yt-dlp timeout")
            return []
        except Exception as e:
            logger.error(f"[IndexWorker] yt-dlp indexing failed: {e}")
            return []

    def _batch_save_videos_to_db(
        self, videos: List[Dict[str, Any]], channel: Dict[str, Any]
    ) -> int:
        """
        批量保存影片到資料庫（單一事務，提高效率）

        Args:
            videos: 影片列表
            channel: 頻道配置

        Returns:
            新增的影片數量
        """
        if not videos:
            return 0

        # 檢查並重排隊已超過 24 小時的 Premieres 影片
        self._requeue_ended_premieres(videos)

        new_count = 0

        try:
            with self.db.transaction():
                # 批量查詢已存在的 video_id（使用 DAO）
                video_ids = [v["video_id"] for v in videos]
                existing_ids = self._video_repo.batch_exists(video_ids)

                # 只插入新影片
                for video in videos:
                    if video["video_id"] in existing_ids:
                        continue

                    # 安全取值：處理 None 值
                    duration = video.get("duration")
                    duration = int(duration) if duration is not None else 0
                    view_count = video.get("view_count")
                    view_count = int(view_count) if view_count is not None else 0
                    priority = video.get("priority")
                    priority = int(priority) if priority is not None else 50

                    # 插入影片記錄到 videos
                    self.db.execute(
                        """INSERT OR IGNORE INTO videos
                           (video_id, channel_id, title, description, duration, 
                            upload_date, view_count, thumbnail_url, live_status)
                           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                        (
                            video["video_id"],
                            channel["channel_id"],
                            video.get("title", "") or "",
                            video.get("description", "") or "",
                            duration,
                            video.get("upload_date", "") or "",
                            view_count,
                            video.get("thumbnail_url", "") or "",
                            video.get("live_status"),
                        ),
                    )

                    # 插入佇列記錄
                    self.db.execute(
                        """INSERT OR IGNORE INTO download_queue 
                           (video_id, priority, status)
                           VALUES (?, ?, ?)""",
                        (video["video_id"], priority, "pending"),
                    )

                    new_count += 1

            logger.debug(f"[IndexWorker] Batch saved {new_count} new videos")

        except Exception as e:
            logger.error(f"[IndexWorker] Failed to batch save videos: {e}")

        return new_count

    def _requeue_ended_premieres(self, indexed_videos: List[Dict[str, Any]]) -> int:
        """
        重新排隊已超過 24 小時的 Premieres 影片

        設計考量：
        - Premieres 通常在 24 小時內結束
        - 等待 24 小時後再重試，避免頻繁失敗
        - 使用 error_message 欄位記錄「第一次」標記時間
        - 重試失敗時不更新時間戳，確保 24 小時後一定會重排隊

        Args:
            indexed_videos: 本次索引的影片列表

        Returns:
            重新排隊的數量
        """
        MIN_WAIT_HOURS = 24
        MIN_WAIT_SECONDS = MIN_WAIT_HOURS * 3600

        # 建立本次索引的 video_id 集合
        indexed_ids = {v["video_id"] for v in indexed_videos}

        # 查詢 premieres 狀態的影片（含 error_message）
        # 重要：只處理已有時間戳的影片，避免與 executor 寫入時間戳產生競爭條件
        premieres_videos = self.db.fetchall(
            """SELECT dq.video_id, dq.error_message 
               FROM download_queue dq
               WHERE dq.status = 'premieres'
                 AND dq.error_message LIKE 'premieres_at:%'"""
        )

        if not premieres_videos:
            return 0

        requeued = 0
        current_time = time.time()

        for row in premieres_videos:
            video_id = row["video_id"]

            # 只處理本次索引包含的影片（確保頻道還在追蹤）
            if video_id not in indexed_ids:
                continue

            # 解析標記時間（使用 `or ''` 處理 None 值）
            error_message = row.get("error_message") or ""
            marked_time = 0

            if "premieres_at:" in error_message:
                try:
                    marked_time = int(
                        error_message.split("premieres_at:")[1].split()[0]
                    )
                except (ValueError, IndexError):
                    pass

            # 檢查是否已超過 24 小時
            if marked_time > 0:
                elapsed = current_time - marked_time
                if elapsed < MIN_WAIT_SECONDS:
                    hours_remaining = (MIN_WAIT_SECONDS - elapsed) / 3600
                    logger.debug(
                        f"[IndexWorker] Premieres {video_id}: {hours_remaining:.1f}h remaining"
                    )
                    continue  # 還沒到 24 小時，跳過

            # 重設為 pending（使用 DAO）
            try:
                self._queue_repo.reset_to_pending(video_id)
                logger.info(f"[IndexWorker] Requeued premiere after 24h: {video_id}")
                requeued += 1
            except Exception as e:
                logger.warning(
                    f"[IndexWorker] Failed to requeue premiere {video_id}: {e}"
                )

        if requeued > 0:
            logger.info(f"[IndexWorker] Requeued {requeued} premieres after 24h wait")

        return requeued

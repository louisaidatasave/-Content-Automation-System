"""
[SPEC 04] RSS Fetcher - YouTube RSS Feed 獲取器
優先使用 RSS Feed 獲取頻道資訊（快速、無配額限制）
"""

import logging
import time
import feedparser
import requests
from typing import Dict, Any, Optional, List

logger = logging.getLogger(__name__)


class RSSFetcher:
    """YouTube RSS Feed 獲取器"""

    RSS_URL_TEMPLATE = (
        "https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}"
    )

    def __init__(self):
        """初始化 RSS 獲取器"""
        self.timeout = 10

    def get_channel_info(self, channel_id: str) -> Optional[Dict[str, Any]]:
        """
        通過 RSS Feed 獲取頻道資訊

        Args:
            channel_id: 頻道 ID

        Returns:
            頻道資訊字典，失敗返回 None
        """
        try:
            rss_url = self.RSS_URL_TEMPLATE.format(channel_id=channel_id)

            # 使用 requests 獲取 RSS（會自動走 HTTP_PROXY 代理）
            logger.debug(f"[RSS] Fetching channel RSS | channel_id={channel_id}")
            response = requests.get(rss_url, timeout=self.timeout)
            response.raise_for_status()
            feed = feedparser.parse(response.content)

            # 檢查是否成功
            if feed.bozo:
                logger.warning(f"[RSS] RSS parse failed | channel_id={channel_id}")
                return None

            if not feed.entries:
                logger.warning(f"[RSS] RSS empty | channel_id={channel_id}")
                return None

            # 從 feed 中提取頻道資訊
            channel_info = {
                "channel_id": channel_id,
                "name": feed.feed.get("title", ""),
                "description": feed.feed.get("subtitle", ""),
                "link": feed.feed.get("link", ""),
                "latest_videos": [],
            }

            # 提取最新影片（最多 15 個）
            for entry in feed.entries[:15]:
                video_info = {
                    "video_id": entry.get("yt_videoid", ""),
                    "title": entry.get("title", ""),
                    "published": entry.get("published", ""),
                    "link": entry.get("link", ""),
                }
                channel_info["latest_videos"].append(video_info)

            logger.debug(
                f"[RSS] ✓ Fetch success | channel={channel_info['name']} videos={len(channel_info['latest_videos'])}"
            )
            return channel_info

        except Exception as e:
            logger.error(f"[RSS] ✗ Fetch failed | channel_id={channel_id} error={e}")
            return None

    def batch_get_channels(
        self, channel_ids: List[str], delay: float = 10.0
    ) -> Dict[str, Dict[str, Any]]:
        """
        批次獲取多個頻道資訊（帶延遲控制）

        Args:
            channel_ids: 頻道 ID 列表
            delay: 請求間隔（秒），預設 10 秒

        Returns:
            頻道資訊字典 {channel_id: info}
        """
        results = {}

        for i, channel_id in enumerate(channel_ids):
            # 第一個請求不需要等待
            if i > 0 and delay > 0:
                logger.debug(f"[RSS] Waiting {delay}s before next request...")
                time.sleep(delay)

            info = self.get_channel_info(channel_id)
            if info:
                results[channel_id] = info

        logger.info(
            f"[RSS] Batch fetch completed | success={len(results)}/{len(channel_ids)}"
        )
        return results

    def verify_channel_exists(self, channel_id: str) -> bool:
        """
        驗證頻道是否存在

        Args:
            channel_id: 頻道 ID

        Returns:
            是否存在
        """
        info = self.get_channel_info(channel_id)
        return info is not None

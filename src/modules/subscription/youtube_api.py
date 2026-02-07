"""
[SPEC 04] YouTube API Client - YouTube API 封裝
處理 YouTube Data API 的認證和請求
"""

import logging
import pickle
from pathlib import Path
from typing import List, Dict, Any, Optional
from datetime import datetime

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from .api_key_manager import APIKeyManager

logger = logging.getLogger(__name__)

# YouTube API 權限範圍
SCOPES = ["https://www.googleapis.com/auth/youtube.readonly"]

# 每日配額限制
DAILY_QUOTA_LIMIT = 10000


class YouTubeAPIClient:
    """YouTube API 客戶端（混合模式：OAuth + API Key）"""

    def __init__(self, credentials_file: str = "config/youtube_credentials.json"):
        """
        初始化 YouTube API 客戶端

        Args:
            credentials_file: OAuth 憑證文件路徑
        """
        self.credentials_file = Path(credentials_file)
        self.token_file = Path("data/youtube_token.pickle")

        # OAuth 服務（用於私人數據）
        self.credentials: Optional[Credentials] = None
        self.youtube = None

        # API Key Manager（用於公開數據）
        self.api_key_manager = APIKeyManager()

        # 配額統計（含每日重置）
        self.oauth_quota_used = 0
        self.api_key_quota_used = 0
        self._quota_reset_date = datetime.now().date()

    def _check_quota_reset(self) -> None:
        """檢查並執行每日配額重置"""
        today = datetime.now().date()
        if today > self._quota_reset_date:
            logger.info(
                f"[YouTubeAPI] Daily quota reset | previous_date={self._quota_reset_date} new_date={today}"
            )
            self.oauth_quota_used = 0
            self.api_key_quota_used = 0
            self._quota_reset_date = today

    def authenticate(self) -> bool:
        """
        執行 OAuth 認證

        Returns:
            是否認證成功
        """
        logger.info("[YouTubeAPI] Starting authentication...")

        # 嘗試載入已保存的憑證
        if self.token_file.exists():
            try:
                with open(self.token_file, "rb") as token:
                    self.credentials = pickle.load(token)
                logger.info("[YouTubeAPI] Loaded saved credentials")
            except Exception as e:
                logger.warning(f"[YouTubeAPI] Failed to load credentials | error={e}")

        # 如果憑證無效或不存在，重新認證
        if not self.credentials or not self.credentials.valid:
            if (
                self.credentials
                and self.credentials.expired
                and self.credentials.refresh_token
            ):
                logger.info("[YouTubeAPI] Refreshing credentials...")
                try:
                    self.credentials.refresh(Request())
                except Exception as e:
                    error_str = str(e).lower()
                    # 區分錯誤類型：只有 token 真的無效時才清空
                    if (
                        "invalid_grant" in error_str
                        or "revoked" in error_str
                        or "invalid_client" in error_str
                    ):
                        logger.error(
                            f"[YouTubeAPI] ✗ Token invalid, need re-auth | error={e}"
                        )
                        self.credentials = None
                    else:
                        # 網路問題等暫時性錯誤，保留 credentials 不清空
                        logger.warning(
                            f"[YouTubeAPI] ⚠ Refresh failed (network?), keeping credentials | error={e}"
                        )

            if not self.credentials:
                if not self.credentials_file.exists():
                    logger.error(
                        f"[YouTubeAPI] ✗ Credentials file not found | path={self.credentials_file}"
                    )
                    logger.error(
                        "[YouTubeAPI]   Please download OAuth credentials from Google Cloud Console"
                    )
                    return False

                logger.info("[YouTubeAPI] Running OAuth flow...")
                try:
                    flow = InstalledAppFlow.from_client_secrets_file(
                        str(self.credentials_file), SCOPES
                    )
                    self.credentials = flow.run_local_server(port=0)
                except Exception as e:
                    logger.error(
                        f"[YouTubeAPI] ✗ OAuth authentication failed | error={e}"
                    )
                    return False

            # 保存憑證
            self.token_file.parent.mkdir(parents=True, exist_ok=True)
            with open(self.token_file, "wb") as token:
                pickle.dump(self.credentials, token)
            logger.info("[YouTubeAPI] Credentials saved")

        # 建立 YouTube API 服務
        try:
            self.youtube = build("youtube", "v3", credentials=self.credentials)
            logger.info("[YouTubeAPI] ✓ Authentication successful")
            return True
        except Exception as e:
            logger.error(f"[YouTubeAPI] ✗ Build service failed | error={e}")
            return False

    def _get_api_key_service(self):
        """
        獲取 API Key 服務（用於公開數據）

        Returns:
            YouTube API 服務實例，如果沒有 API Key 則返回 None
        """
        if not self.api_key_manager.has_keys():
            return None

        try:
            current_key = self.api_key_manager.get_current_key()
            return build("youtube", "v3", developerKey=current_key)
        except Exception as e:
            logger.error(f"[APIKey] ✗ Build service failed | error={e}")
            return None

    def get_subscriptions(self) -> List[Dict[str, Any]]:
        """
        獲取用戶的訂閱列表

        Returns:
            訂閱頻道列表
        """
        if not self.youtube:
            logger.error("[YouTubeAPI] ✗ Not authenticated, cannot get subscriptions")
            return []

        logger.info("[YouTubeAPI] Fetching subscriptions...")

        subscriptions = []
        next_page_token = None
        api_calls = 0  # 追蹤 API 調用次數

        try:
            while True:
                request = self.youtube.subscriptions().list(
                    part="snippet", mine=True, maxResults=50, pageToken=next_page_token
                )

                response = request.execute()
                api_calls += 1  # 每次 API 調用 +1

                for item in response.get("items", []):
                    snippet = item["snippet"]
                    subscriptions.append(
                        {
                            "channel_id": snippet["resourceId"]["channelId"],
                            "name": snippet["title"],
                            "description": snippet.get("description", ""),
                            "thumbnail": snippet["thumbnails"]
                            .get("default", {})
                            .get("url", ""),
                        }
                    )

                next_page_token = response.get("nextPageToken")
                if not next_page_token:
                    break

            logger.info(
                f"[YouTubeAPI] ✓ Fetched {len(subscriptions)} subscriptions in {api_calls} API calls"
            )

            # 統計 OAuth 配額使用（按 API 調用次數計算）
            self.oauth_quota_used += api_calls

            return subscriptions

        except Exception as e:
            logger.error(
                f"[YouTubeAPI] ✗ Get subscriptions failed | error={e}", exc_info=True
            )
            return []

    def get_channel_details(self, channel_id: str) -> Optional[Dict[str, Any]]:
        """
        獲取頻道詳細信息（混合模式：API Key 優先，OAuth 備用）

        策略：
        1. 優先用 API Key（省 OAuth 配額）
        2. API Key 失敗 → 輪替到下一個
        3. 所有 API Keys 都失敗 → 降級到 OAuth
        4. OAuth 也失敗 → 返回 None

        Args:
            channel_id: 頻道 ID

        Returns:
            頻道信息字典
        """
        # 策略 1: 優先用 API Key
        if self.api_key_manager.has_keys():
            for attempt in range(self.api_key_manager.get_key_count()):
                try:
                    youtube = self._get_api_key_service()
                    if not youtube:
                        break

                    request = youtube.channels().list(
                        part="snippet,statistics,topicDetails", id=channel_id
                    )
                    response = request.execute()

                    if response.get("items"):
                        self.api_key_quota_used += 1
                        logger.debug(
                            f"[APIKey] ✓ Channel fetched | channel_id={channel_id}"
                        )
                        return self._parse_channel_response(response["items"][0])

                except HttpError as e:
                    if e.resp.status == 403:  # Quota exceeded
                        logger.warning("[APIKey] Quota exhausted, rotating to next")
                        self.api_key_manager.mark_key_exhausted()
                        continue
                    else:
                        logger.warning(
                            f"[APIKey] Request failed | status={e.resp.status} error={e}"
                        )
                        break

                except Exception as e:
                    logger.warning(f"[APIKey] Unknown error | error={e}")
                    break

        # 策略 2: 降級到 OAuth
        logger.debug(f"[OAuth] Fallback to OAuth | channel_id={channel_id}")
        if self.youtube:
            try:
                request = self.youtube.channels().list(
                    part="snippet,statistics,topicDetails", id=channel_id
                )
                response = request.execute()

                if response.get("items"):
                    self.oauth_quota_used += 1
                    logger.debug(f"[OAuth] ✓ Channel fetched | channel_id={channel_id}")
                    return self._parse_channel_response(response["items"][0])

            except Exception as e:
                logger.error(f"[OAuth] ✗ Request failed | error={e}")

        logger.warning(f"[API] All methods failed | channel_id={channel_id}")
        return None

    def _parse_channel_response(self, item: Dict[str, Any]) -> Dict[str, Any]:
        """
        解析頻道響應（統一格式）

        Args:
            item: API 響應的 item

        Returns:
            標準化的頻道信息字典
        """
        snippet = item["snippet"]
        statistics = item.get("statistics", {})

        return {
            "channel_id": item["id"],
            "name": snippet["title"],
            "description": snippet.get("description", ""),
            "thumbnail": snippet["thumbnails"].get("default", {}).get("url", ""),
            "subscriber_count": int(statistics.get("subscriberCount", 0)),
            "video_count": int(statistics.get("videoCount", 0)),
            "topicCategories": item.get("topicDetails", {}).get("topicCategories", []),
        }

    def get_channel_info_dual_strategy(
        self, channel_id: str, rss_fetcher=None
    ) -> Optional[Dict[str, Any]]:
        """
        雙重策略獲取頻道資訊
        1. 優先使用 RSS（快速、無配額限制）
        2. RSS 失敗時使用 API（可靠、有配額限制）

        Args:
            channel_id: 頻道 ID
            rss_fetcher: RSS 獲取器實例（可選）

        Returns:
            頻道信息字典
        """
        # 策略 1: 優先使用 RSS
        if rss_fetcher:
            logger.debug(f"[DualStrategy] Trying RSS | channel_id={channel_id}")
            rss_info = rss_fetcher.get_channel_info(channel_id)
            if rss_info:
                logger.debug(
                    f"[DualStrategy] ✓ RSS success | channel={rss_info['name']}"
                )
                return rss_info
            logger.debug("[DualStrategy] RSS failed, switching to API")

        # 策略 2: RSS 失敗時使用 API
        logger.debug(f"[DualStrategy] Using API | channel_id={channel_id}")
        api_info = self.get_channel_details(channel_id)
        if api_info:
            logger.debug(f"[DualStrategy] ✓ API success | channel={api_info['name']}")
        else:
            logger.warning(
                f"[DualStrategy] ✗ Both methods failed | channel_id={channel_id}"
            )

        return api_info

    def get_channel_videos(
        self, channel_id: str, max_results: int = 50
    ) -> List[Dict[str, Any]]:
        """
        獲取頻道的影片列表（混合模式：API Key 優先，OAuth 備用）

        流程：
        1. channels.list 獲取 uploadsPlaylistId
        2. playlistItems.list 獲取影片列表

        Args:
            channel_id: 頻道 ID
            max_results: 最大結果數（預設 50）

        Returns:
            影片列表
        """
        videos = []

        # 選擇 API 服務（API Key 優先）
        youtube = None
        use_api_key = False

        if self.api_key_manager.has_keys():
            youtube = self._get_api_key_service()
            use_api_key = True

        if not youtube and self.youtube:
            youtube = self.youtube
            use_api_key = False

        if not youtube:
            logger.error("[YouTubeAPI] ✗ No available API service")
            return []

        try:
            # Step 1: 獲取頻道的 uploads playlist ID
            channel_request = youtube.channels().list(
                part="contentDetails", id=channel_id
            )
            channel_response = channel_request.execute()

            if not channel_response.get("items"):
                logger.warning(
                    f"[YouTubeAPI] Channel not found | channel_id={channel_id}"
                )
                return []

            uploads_playlist_id = channel_response["items"][0]["contentDetails"][
                "relatedPlaylists"
            ]["uploads"]

            # 配額統計（channels.list = 1 單位）
            if use_api_key:
                self.api_key_quota_used += 1
            else:
                self.oauth_quota_used += 1

            # Step 2: 獲取播放列表中的影片
            next_page_token = None
            fetched_count = 0

            while fetched_count < max_results:
                # 計算本次請求數量
                request_count = min(50, max_results - fetched_count)

                playlist_request = youtube.playlistItems().list(
                    part="snippet,contentDetails",
                    playlistId=uploads_playlist_id,
                    maxResults=request_count,
                    pageToken=next_page_token,
                )
                playlist_response = playlist_request.execute()

                # 配額統計（playlistItems.list = 1 單位）
                if use_api_key:
                    self.api_key_quota_used += 1
                else:
                    self.oauth_quota_used += 1

                for item in playlist_response.get("items", []):
                    snippet = item["snippet"]
                    content_details = item.get("contentDetails", {})

                    video = {
                        "video_id": content_details.get(
                            "videoId", snippet["resourceId"]["videoId"]
                        ),
                        "channel_id": channel_id,
                        "title": snippet["title"],
                        "description": snippet.get("description", ""),
                        "upload_date": snippet.get("publishedAt", ""),
                        "thumbnail_url": snippet["thumbnails"]
                        .get("default", {})
                        .get("url", ""),
                    }
                    videos.append(video)
                    fetched_count += 1

                next_page_token = playlist_response.get("nextPageToken")
                if not next_page_token:
                    break

            logger.info(
                f"[YouTubeAPI] ✓ Fetched {len(videos)} videos from channel | channel_id={channel_id}"
            )
            return videos

        except HttpError as e:
            if e.resp.status == 403 and use_api_key:
                logger.warning(
                    "[YouTubeAPI] API Key quota exhausted, marking as exhausted"
                )
                self.api_key_manager.mark_key_exhausted()
            logger.error(f"[YouTubeAPI] ✗ Get channel videos failed | error={e}")
            return []
        except Exception as e:
            logger.error(f"[YouTubeAPI] ✗ Get channel videos failed | error={e}")
            return []

    def get_quota_status(self) -> Dict[str, Any]:
        """
        獲取配額使用狀態

        Returns:
            配額統計字典
        """
        # 先檢查是否需要重置
        self._check_quota_reset()

        total_used = self.oauth_quota_used + self.api_key_quota_used
        return {
            "oauth_used": self.oauth_quota_used,
            "api_key_used": self.api_key_quota_used,
            "api_key_status": self.api_key_manager.get_status(),
            "total_used": total_used,
            "daily_limit": DAILY_QUOTA_LIMIT,
            "remaining": DAILY_QUOTA_LIMIT - total_used,
            "reset_date": str(self._quota_reset_date),
        }

    def has_quota_available(self) -> bool:
        """
        檢查是否還有可用配額

        Returns:
            是否有可用配額
        """
        # 先檢查是否需要重置
        self._check_quota_reset()

        # 計算總用量
        total_used = self.oauth_quota_used + self.api_key_quota_used

        # 檢查是否超過每日限制
        if total_used >= DAILY_QUOTA_LIMIT:
            logger.warning(
                f"[YouTubeAPI] Daily quota exhausted | used={total_used}/{DAILY_QUOTA_LIMIT}"
            )
            return False

        return True

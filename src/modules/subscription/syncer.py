"""
[SPEC 04] Subscription Syncer - 訂閱同步器
同步 YouTube 訂閱到資料庫（純 DB 模式）
"""

import logging
import json
import subprocess
from pathlib import Path
from typing import Dict, Any, List, Optional
from datetime import datetime

from .youtube_api import YouTubeAPIClient
from .rss_fetcher import RSSFetcher
from core.event_bus import event_bus, EventType
from core.database import Database
from .categorization.semantic_analyzer import SemanticCategorizer

logger = logging.getLogger(__name__)


class SubscriptionSyncer:
    """訂閱同步器"""

    def __init__(self, config: Dict[str, Any], db: Database = None):
        """
        初始化訂閱同步器

        Args:
            config: 配置字典
            db: 資料庫實例（可選）
        """
        self.config = config
        self.db = db

        self.api_client = YouTubeAPIClient()
        self.rss_fetcher = RSSFetcher()

        # 初始化自動分類器 [2.4.1]
        self.categorizer = SemanticCategorizer(config)

        # 同步統計
        self.sync_stats = {
            "new_channels": 0,
            "removed_channels": 0,
            "updated_channels": 0,
            "name_changes": 0,
        }

    def _get_channel_data_via_ytdlp(
        self, channel_id: str, max_videos: int = 10
    ) -> Optional[Dict]:
        """
        使用 yt-dlp 獲取頻道數據（用於自動分類）

        與 test_improved_categorization.py 的 get_channel_metadata 一致

        Args:
            channel_id: 頻道 ID
            max_videos: 最多獲取幾個影片

        Returns:
            頻道數據字典，包含 recent_videos（含 title, description, tags）
        """
        channel_url = f"https://www.youtube.com/channel/{channel_id}/videos"

        try:
            logger.debug(f"[yt-dlp] Fetching channel data | channel_id={channel_id}")

            # 使用本地的 yt-dlp
            ytdlp_path = Path(
                self.config.get("paths", {}).get("ytdlp", "tools/bin/yt-dlp.exe")
            )
            if not ytdlp_path.exists():
                logger.warning(f"[yt-dlp] yt-dlp not found | path={ytdlp_path}")
                return None

            cmd = [
                str(ytdlp_path),
                "--dump-json",
                "--skip-download",
                "--no-warnings",
                "--playlist-end",
                str(max_videos),
                "--socket-timeout",
                "30",
                channel_url,
            ]

            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=120,
                encoding="utf-8",
                errors="ignore",
            )

            if result.returncode != 0:
                logger.debug(
                    f"[yt-dlp] Fetch failed | error={result.stderr[:100] if result.stderr else 'unknown'}"
                )
                return None

            # 解析每個影片的信息
            videos = []
            for line in result.stdout.strip().split("\n"):
                if not line:
                    continue

                try:
                    data = json.loads(line)

                    video_info = {
                        "title": data.get("title", ""),
                        "description": data.get("description", "")[:500],  # 只取前500字
                        "tags": data.get("tags", []) or [],
                    }

                    videos.append(video_info)

                except json.JSONDecodeError:
                    continue

            if not videos:
                logger.debug(f"[yt-dlp] No video data | channel_id={channel_id}")
                return None

            logger.debug(
                f"[yt-dlp] ✓ Fetched {len(videos)} videos | channel_id={channel_id}"
            )
            return {"recent_videos": videos}

        except subprocess.TimeoutExpired:
            logger.debug(f"[yt-dlp] Timeout | channel_id={channel_id}")
            return None
        except Exception as e:
            logger.debug(f"[yt-dlp] Error | channel_id={channel_id} error={e}")
            return None

    def sync_subscriptions(
        self, cached_subscriptions: Optional[List[Dict]] = None
    ) -> bool:
        """
        執行完整同步流程

        Args:
            cached_subscriptions: 預先獲取的訂閱列表（可選，避免重複 API 調用）

        Returns:
            是否同步成功
        """
        logger.info("[SubscriptionSync] Starting sync...")
        event_bus.publish(EventType.SUBSCRIPTION_SYNC_STARTED, {})

        try:
            # 使用緩存數據或重新獲取
            if cached_subscriptions:
                api_subscriptions = cached_subscriptions
                logger.debug("[SubscriptionSync] Using cached subscription data")
            else:
                # 1. OAuth 認證
                if not self.api_client.authenticate():
                    logger.error("[SubscriptionSync] ✗ Authentication failed")
                    event_bus.publish(
                        EventType.SUBSCRIPTION_SYNC_FAILED,
                        {"reason": "authentication_failed"},
                    )
                    return False

                # 2. 獲取 API 訂閱列表
                api_subscriptions = self.api_client.get_subscriptions()
                if not api_subscriptions:
                    logger.warning("[SubscriptionSync] No subscriptions found")
                    return False

            # 3. 載入本地配置（從 DB）
            local_config = self._load_local_config_from_db()

            # 4. 差異比對與合併
            merged_config = self._compare_and_merge(api_subscriptions, local_config)

            # 5. 檢查資料庫連接
            if not self.db:
                logger.error("[SubscriptionSync] ✗ Database not available")
                return False

            # 6. 更新資料庫（唯一存儲）
            self._update_database(merged_config)

            # 7. 生成同步報告
            report = self._generate_sync_report(api_subscriptions)

            logger.info(f"[SubscriptionSync] ✓ Sync completed")
            logger.info(
                f"[SubscriptionSync]   added={self.sync_stats['new_channels']} removed={self.sync_stats['removed_channels']} updated={self.sync_stats['updated_channels']}"
            )

            # 記錄配額使用情況
            quota_status = self.api_client.get_quota_status()
            logger.info(
                f"[QuotaStats] oauth={quota_status['oauth_used']} api_key={quota_status['api_key_used']} total={quota_status['total_used']}"
            )

            # 配額警告
            if quota_status["api_key_used"] > 8000:
                logger.warning("[QuotaWarning] API Key quota near limit!")

            event_bus.publish(
                EventType.SUBSCRIPTION_SYNC_COMPLETED,
                {
                    "total_channels": len(api_subscriptions),
                    "stats": self.sync_stats,
                    "report_file": report,
                },
            )

            return True

        except Exception as e:
            logger.error(f"[SubscriptionSync] ✗ Sync failed | error={e}", exc_info=True)
            event_bus.publish(EventType.SUBSCRIPTION_SYNC_FAILED, {"reason": str(e)})
            return False

    def check_for_changes(self) -> tuple[bool, Dict[str, int], Optional[List[Dict]]]:
        """
        檢查是否有訂閱變更（條件式更新策略）

        設計原則：有變更才更新 YAML，無變更不寫入

        Returns:
            (has_changes, diff_info, api_subscriptions) - 是否有變更，差異資訊，API數據（供重用）
        """
        diff_info = {"added": 0, "removed": 0, "renamed": 0}

        try:
            # 1. OAuth 認證
            if not self.api_client.authenticate():
                logger.error("[ChangeCheck] ✗ Authentication failed")
                return False, diff_info, None

            # 2. 獲取 API 訂閱列表
            api_subscriptions = self.api_client.get_subscriptions()
            if not api_subscriptions:
                logger.warning("[ChangeCheck] No subscriptions found")
                return False, diff_info, None

            # 3. 載入本地配置（從 DB）
            local_config = self._load_local_config_from_db()

            # 4. 建立 ID 集合
            api_channel_ids = {sub["channel_id"] for sub in api_subscriptions}
            api_channel_map = {sub["channel_id"]: sub for sub in api_subscriptions}

            local_channel_ids = set()
            local_channel_map = {}
            for category in local_config.get("categories", []):
                for channel in category.get("channels", []):
                    local_channel_ids.add(channel["channel_id"])
                    local_channel_map[channel["channel_id"]] = channel

            # 5. 計算差異
            added = api_channel_ids - local_channel_ids
            removed = local_channel_ids - api_channel_ids

            # 檢查名稱變更
            renamed = 0
            for channel_id in api_channel_ids & local_channel_ids:
                if (
                    api_channel_map[channel_id]["name"]
                    != local_channel_map[channel_id]["name"]
                ):
                    renamed += 1

            diff_info = {
                "added": len(added),
                "removed": len(removed),
                "renamed": renamed,
            }

            has_changes = (
                diff_info["added"] > 0
                or diff_info["removed"] > 0
                or diff_info["renamed"] > 0
            )

            logger.info(
                f"[ChangeCheck] added={diff_info['added']} removed={diff_info['removed']} renamed={diff_info['renamed']}"
            )

            # 返回 api_subscriptions 供 sync_subscriptions 重用
            return has_changes, diff_info, api_subscriptions

        except Exception as e:
            logger.error(f"[ChangeCheck] ✗ Check failed | error={e}")
            return False, diff_info, None

    def _load_local_config_from_db(self) -> Dict[str, Any]:
        """
        從資料庫載入本地頻道配置

        Returns:
            配置字典（與原 YAML 格式相容）
        """
        if not self.db:
            logger.warning("[SubscriptionSync] No database connection")
            return {"categories": []}

        try:
            # 從 DB 讀取所有頻道
            channels = self.db.fetchall("""
                SELECT channel_id, name, category, priority, enabled,
                       preset, max_videos, category_confidence, category_method
                FROM channels
                ORDER BY category, priority DESC
            """)

            if not channels:
                logger.info("[SubscriptionSync] No channels in database, creating new")
                return {"categories": []}

            # 按分類組織
            categories_map: Dict[str, Dict] = {}
            for ch in channels:
                cat_name = ch["category"] or "未分類"
                if cat_name not in categories_map:
                    categories_map[cat_name] = {
                        "name": cat_name,
                        "enabled": True,
                        "channels": [],
                    }

                categories_map[cat_name]["channels"].append(
                    {
                        "channel_id": ch["channel_id"],
                        "name": ch["name"],
                        "priority": ch["priority"] or 50,
                        "enabled": bool(ch["enabled"]),
                        "preset": ch.get("preset"),
                        "max_videos": ch.get("max_videos") or 50,
                    }
                )

            logger.info(
                f"[SubscriptionSync] Loaded {len(channels)} channels from database"
            )
            return {"categories": list(categories_map.values())}

        except Exception as e:
            logger.error(f"[SubscriptionSync] Failed to load from DB: {e}")
            return {"categories": []}

    def _compare_and_merge(
        self, api_subscriptions: List[Dict[str, Any]], local_config: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        比對並合併訂閱（含移除標記、名稱變更追蹤）

        Args:
            api_subscriptions: API 訂閱列表
            local_config: 本地配置

        Returns:
            合併後的配置
        """
        logger.info("[SubscriptionSync] Comparing subscription differences...")

        # 重置統計
        self.sync_stats = {
            "new_channels": 0,
            "removed_channels": 0,
            "updated_channels": 0,
            "name_changes": 0,
        }

        # 建立 API 頻道 ID 集合和映射
        api_channel_ids: Set[str] = set()
        api_channel_map: Dict[str, Dict] = {}
        for sub in api_subscriptions:
            api_channel_ids.add(sub["channel_id"])
            api_channel_map[sub["channel_id"]] = sub

        # 建立本地頻道映射
        local_channel_map: Dict[str, Dict] = {}
        for category in local_config.get("categories", []):
            for channel in category.get("channels", []):
                local_channel_map[channel["channel_id"]] = {
                    "channel": channel,
                    "category": category,
                }

        local_channel_ids = set(local_channel_map.keys())

        # 1. 找出新增的頻道
        new_channel_ids = api_channel_ids - local_channel_ids
        self.sync_stats["new_channels"] = len(new_channel_ids)
        logger.info(f"[SubscriptionSync] New channels | count={len(new_channel_ids)}")

        # 2. 找出移除的頻道（標記 [REMOVED]）
        removed_channel_ids = local_channel_ids - api_channel_ids
        self.sync_stats["removed_channels"] = len(removed_channel_ids)
        if removed_channel_ids:
            logger.info(
                f"[SubscriptionSync] Removed channels | count={len(removed_channel_ids)}"
            )

        # 3. 檢查名稱變更
        for channel_id in api_channel_ids & local_channel_ids:
            api_name = api_channel_map[channel_id]["name"]
            local_name = local_channel_map[channel_id]["channel"]["name"]

            if api_name != local_name:
                self.sync_stats["name_changes"] += 1
                logger.info(
                    f"[SubscriptionSync] Name changed | from={local_name} to={api_name}"
                )

        # 合併配置
        merged_config = local_config.copy()
        if "categories" not in merged_config:
            merged_config["categories"] = []

        # 4. 處理新增頻道（含自動分類 [2.4.1]）
        if new_channel_ids:
            logger.info(
                f"[SubscriptionSync] Processing {len(new_channel_ids)} new channels..."
            )

            for channel_id in new_channel_ids:
                channel_info = api_channel_map[channel_id]

                # [2.4.1] 自動分類
                category_name = "未分類"
                confidence = 0.0
                method = "disabled"

                if self.categorizer.enabled:
                    # 準備頻道數據供分類器分析
                    channel_data = {
                        "channel_id": channel_id,
                        "name": channel_info["name"],
                        "description": channel_info.get("description", ""),
                    }

                    # [改進] 優先使用 yt-dlp 獲取完整數據（含 tags）
                    try:
                        # 1. 優先使用 yt-dlp（最完整，有 tags）
                        ytdlp_data = self._get_channel_data_via_ytdlp(
                            channel_id, max_videos=10
                        )
                        if ytdlp_data and ytdlp_data.get("recent_videos"):
                            channel_data["recent_videos"] = ytdlp_data["recent_videos"]
                            logger.debug(
                                f"[AutoCategory] Using yt-dlp data | channel={channel_info['name']}"
                            )
                        else:
                            # 2. Fallback: 使用 RSS（只有標題）
                            rss_info = self.rss_fetcher.get_channel_info(channel_id)
                            if rss_info and rss_info.get("latest_videos"):
                                channel_data["recent_videos"] = rss_info[
                                    "latest_videos"
                                ]
                                logger.debug(
                                    f"[AutoCategory] Using RSS data | channel={channel_info['name']}"
                                )

                        # 3. 如果需要 topicCategories，使用 API
                        if self.categorizer.weights.get("api_topics", 0) > 0:
                            api_details = self.api_client.get_channel_details(
                                channel_id
                            )
                            if api_details:
                                channel_data["topicCategories"] = api_details.get(
                                    "topicCategories", []
                                )
                    except Exception as e:
                        logger.warning(
                            f"[AutoCategory] Failed to get channel details | channel_id={channel_id} error={e}"
                        )

                    # 執行分類
                    category_name, confidence, method = self.categorizer.categorize(
                        channel_data
                    )
                    logger.info(
                        f"[AutoCategory] {channel_info['name']} → {category_name} | confidence={confidence:.2f} method={method}"
                    )

                # 找到或創建目標分類
                target_category = None
                for category in merged_config["categories"]:
                    if category["name"] == category_name:
                        target_category = category
                        break

                if not target_category:
                    # 創建新分類
                    target_category = {
                        "name": category_name,
                        "priority": 50,
                        "enabled": True,
                        "channels": [],
                    }
                    merged_config["categories"].append(target_category)
                    logger.info(
                        f"[SubscriptionSync] Created new category | name={category_name}"
                    )

                # 添加頻道到目標分類
                new_channel = {
                    "channel_id": channel_id,
                    "name": channel_info["name"],  # 直接使用原名，靠 added_at 判斷新舊
                    "priority": 50,
                    "enabled": True,  # 新頻道自動啟用
                    "max_videos": 50,
                    "added_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    # [2.4.1] 自動分類資訊
                    "category_confidence": confidence,
                    "category_method": method,
                }

                target_category["channels"].append(new_channel)

        # 5. 處理移除頻道（直接刪除，不保留）
        if removed_channel_ids:
            for category in merged_config["categories"]:
                category["channels"] = [
                    ch
                    for ch in category["channels"]
                    if ch["channel_id"] not in removed_channel_ids
                ]

        # 6. 更新現有頻道名稱
        for category in merged_config["categories"]:
            for channel in category["channels"]:
                channel_id = channel["channel_id"]
                if channel_id in api_channel_map:
                    api_name = api_channel_map[channel_id]["name"]
                    current_name = channel["name"]

                    if api_name != current_name:
                        # 記錄名稱變更歷史
                        if "name_history" not in channel:
                            channel["name_history"] = []
                        channel["name_history"].append(
                            {
                                "old_name": current_name,
                                "new_name": api_name,
                                "changed_at": datetime.now().strftime(
                                    "%Y-%m-%d %H:%M:%S"
                                ),
                            }
                        )

                        # 直接更新名稱
                        channel["name"] = api_name
                        self.sync_stats["updated_channels"] += 1

        # 更新版本和同步時間
        merged_config["last_sync"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        return merged_config

    def _get_channel_data_three_tier(self, channel_id: str, basic_info: Dict) -> Dict:
        """
        三層策略獲取頻道數據

        策略優先級：
        1. yt-dlp（最完整，無配額，但較慢）
        2. RSS（快速，無配額，但數據少）
        3. API（完整，有配額，快速）- 使用 API Key 優先

        Args:
            channel_id: 頻道 ID
            basic_info: 基本頻道信息

        Returns:
            頻道數據字典
        """
        strategy = self.config.get("subscription", {}).get(
            "data_strategy", "ytdlp_first"
        )

        channel_data = {
            "channel_id": channel_id,
            "name": basic_info["name"],
            "description": basic_info.get("description", ""),
        }

        if strategy == "ytdlp_first":
            # 策略 1: yt-dlp 優先（目前方案）
            ytdlp_data = self._get_channel_data_via_ytdlp(channel_id, max_videos=10)
            if ytdlp_data and ytdlp_data.get("recent_videos"):
                channel_data["recent_videos"] = ytdlp_data["recent_videos"]
                logger.debug(
                    f"[ThreeTier] yt-dlp success | channel={basic_info['name']}"
                )
                return channel_data

            # Fallback: RSS
            rss_info = self.rss_fetcher.get_channel_info(channel_id)
            if rss_info and rss_info.get("latest_videos"):
                channel_data["recent_videos"] = rss_info["latest_videos"]
                logger.debug(f"[ThreeTier] RSS success | channel={basic_info['name']}")
                return channel_data

            # Fallback: API（使用 API Key 優先）
            api_details = self.api_client.get_channel_details(channel_id)
            if api_details:
                channel_data.update(api_details)
                logger.debug(f"[ThreeTier] API success | channel={basic_info['name']}")
                return channel_data

        elif strategy == "api_first":
            # 策略 2: API 優先（快速但消耗配額）
            api_details = self.api_client.get_channel_details(channel_id)
            if api_details:
                channel_data.update(api_details)
                return channel_data

            # Fallback: yt-dlp
            ytdlp_data = self._get_channel_data_via_ytdlp(channel_id, max_videos=10)
            if ytdlp_data and ytdlp_data.get("recent_videos"):
                channel_data["recent_videos"] = ytdlp_data["recent_videos"]
                return channel_data

        elif strategy == "balanced":
            # 策略 3: 平衡模式（RSS + API topicCategories）
            # RSS 獲取影片
            rss_info = self.rss_fetcher.get_channel_info(channel_id)
            if rss_info:
                channel_data["recent_videos"] = rss_info["latest_videos"]

            # API 獲取 topicCategories（如果需要）
            if self.categorizer.weights.get("api_topics", 0) > 0:
                api_details = self.api_client.get_channel_details(channel_id)
                if api_details:
                    channel_data["topicCategories"] = api_details.get(
                        "topicCategories", []
                    )

            return channel_data

        return channel_data

    def _update_database(self, config: Dict[str, Any]) -> None:
        """
        更新資料庫中的頻道資訊（純 DB 模式 - 唯一存儲）

        Args:
            config: 配置字典
        """
        if not self.db:
            logger.error("[SubscriptionSync] ✗ Database not available")
            return

        logger.info("[SubscriptionSync] Updating database...")

        try:
            with self.db.transaction():
                # 獲取當前 DB 中的所有頻道 ID
                existing_rows = self.db.fetchall("SELECT channel_id FROM channels")
                existing_ids = {row["channel_id"] for row in existing_rows}

                # 收集配置中的所有頻道 ID
                config_ids = set()

                for category in config.get("categories", []):
                    for channel in category.get("channels", []):
                        config_ids.add(channel["channel_id"])

                        # 檢查頻道是否已存在
                        existing = self.db.fetchone(
                            "SELECT priority, enabled FROM channels WHERE channel_id = ?",
                            (channel["channel_id"],),
                        )

                        if existing:
                            # UPDATE：保留手動設定的 priority 和 enabled
                            self.db.execute(
                                """
                                UPDATE channels SET
                                    name = ?,
                                    category = ?,
                                    category_confidence = ?,
                                    category_method = ?,
                                    updated_at = CURRENT_TIMESTAMP
                                WHERE channel_id = ?
                            """,
                                (
                                    channel["name"],
                                    category["name"],
                                    channel.get("category_confidence"),
                                    channel.get("category_method"),
                                    channel["channel_id"],
                                ),
                            )
                        else:
                            # INSERT：新頻道使用預設值
                            self.db.execute(
                                """
                                INSERT INTO channels (
                                    channel_id, name, category, priority, enabled,
                                    preset, max_videos, category_confidence, category_method,
                                    updated_at
                                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                            """,
                                (
                                    channel["channel_id"],
                                    channel["name"],
                                    category["name"],
                                    channel.get("priority", 50),
                                    1 if channel.get("enabled", True) else 0,
                                    channel.get("preset"),
                                    channel.get("max_videos", 50),
                                    channel.get("category_confidence"),
                                    channel.get("category_method"),
                                ),
                            )

                # 刪除不在配置中的頻道（已取消訂閱）
                removed_ids = existing_ids - config_ids
                if removed_ids:
                    placeholders = ",".join("?" * len(removed_ids))
                    self.db.execute(
                        f"DELETE FROM channels WHERE channel_id IN ({placeholders})",
                        tuple(removed_ids),
                    )
                    logger.info(
                        f"[SubscriptionSync] Removed {len(removed_ids)} unsubscribed channels"
                    )

            logger.info("[SubscriptionSync] ✓ Database updated")

        except Exception as e:
            logger.error(f"[SubscriptionSync] ✗ Database update failed | error={e}")
            raise

    def _generate_sync_report(self, api_subscriptions: List[Dict]) -> str:
        """
        生成同步報告

        Args:
            api_subscriptions: API 訂閱列表

        Returns:
            報告文件路徑
        """
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        report_file = Path("data/reports") / f"sync_report_{timestamp}.json"
        report_file.parent.mkdir(parents=True, exist_ok=True)

        report = {
            "timestamp": timestamp,
            "storage": "database",  # 標記使用 DB 存儲
            "total_subscriptions": len(api_subscriptions),
            "statistics": self.sync_stats,
            "channels": [
                {"channel_id": sub["channel_id"], "name": sub["name"]}
                for sub in api_subscriptions
            ],
        }

        with open(report_file, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)

        logger.info(
            f"[SubscriptionSync] ✓ Sync report generated | file={report_file.name}"
        )
        return str(report_file)

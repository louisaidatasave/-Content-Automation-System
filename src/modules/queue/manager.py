"""
[SPEC 07] Queue Manager - 統一佇列管理器
管理 download queue 的 polling 和 task 分發
整合 TaskBuilder 生成任務配置，提交給 DownloadExecutor

區塊連接：[3] Watch Folder → [4] 影片索引 → [5] 佇列管理 → [6] 下載執行

優化：
- 任務提交間隔控制（防止突發流量）
- 隨機延遲模擬人類行為
"""

import logging
import time
import random
import threading
from typing import Dict, Any, List, Optional, TYPE_CHECKING

from core.event_bus import event_bus, EventType
from core.repositories import QueueRepository, ChannelRepository
from .task_builder import TaskBuilder
from .config_loader import ConfigLoader

if TYPE_CHECKING:
    from modules.downloader import DownloadExecutor

logger = logging.getLogger(__name__)


class QueueManager:
    """統一佇列管理器 - 連接 [3][4] 輸入層與 [6] 下載執行層"""

    def __init__(self, config: Dict[str, Any], database):
        """
        初始化佇列管理器

        Args:
            config: 配置字典
            database: 資料庫實例
        """
        self.config = config
        self.db = database

        download_config = config.get("download", {})
        rate_control = download_config.get("rate_control", {})

        self.poll_interval = 5  # 每 5 秒檢查一次
        self.max_workers = download_config.get("max_concurrent") or 2

        # 任務提交延遲配置（防止突發流量）
        self.task_submit_delay_min = rate_control.get("task_submit_delay_min", 3)
        self.task_submit_delay_max = rate_control.get("task_submit_delay_max", 8)

        self._running = False
        self._thread: Optional[threading.Thread] = None

        # 初始化 Repository（DAO 層）
        self._queue_repo = QueueRepository(database)
        self._channel_repo = ChannelRepository(database)

        # 整合 TaskBuilder 和 ConfigLoader（傳入 DB 實例）
        self._config_loader = ConfigLoader(
            config.get("paths", {}).get("config_dir", "./config"), db=self.db
        )
        self._task_builder: Optional[TaskBuilder] = None
        self._executor: Optional["DownloadExecutor"] = None

        # 注意：TaskBuilder 由外部注入（DownloadService），不在此初始化
        # 這樣可以確保配置一致性，避免重複初始化

    def _init_task_builder(self) -> None:
        """初始化 TaskBuilder（載入 channels 和 presets 配置）"""
        try:
            channels_config = self._config_loader.load_channels_config()
            presets_config = self._config_loader.load_presets_config()

            self._task_builder = TaskBuilder(
                config=self.config,
                channels_config=channels_config,
                presets_config=presets_config,
            )
            logger.info("[QueueManager] ✓ TaskBuilder initialized")
        except Exception as e:
            logger.error(f"[QueueManager] Failed to init TaskBuilder: {e}")
            self._task_builder = None

    def set_task_builder(self, task_builder: TaskBuilder) -> None:
        """
        設定 TaskBuilder（由外部注入，覆蓋內部初始化的實例）

        Args:
            task_builder: TaskBuilder 實例
        """
        self._task_builder = task_builder
        logger.info("[QueueManager] ✓ TaskBuilder set (external)")

    def set_executor(self, executor: "DownloadExecutor") -> None:
        """
        設定下載執行器（由外部注入，實現依賴注入）

        Args:
            executor: DownloadExecutor 實例
        """
        self._executor = executor
        logger.info("[QueueManager] ✓ DownloadExecutor connected")

    def start(self) -> None:
        """啟動佇列管理器"""
        if self._running:
            logger.warning("[QueueManager] 佇列管理器已在運行")
            return

        self._running = True
        self._thread = threading.Thread(target=self._poll_loop, daemon=True)
        self._thread.start()

        logger.info("[QueueManager] ✓ 佇列管理器已啟動")

    def stop(self) -> None:
        """停止佇列管理器"""
        if not self._running:
            return

        self._running = False
        if self._thread:
            self._thread.join(timeout=10)

        logger.info("[QueueManager] ✓ 佇列管理器已停止")

    def _poll_loop(self) -> None:
        """輪詢循環"""
        while self._running:
            try:
                self.poll_queue()
                time.sleep(self.poll_interval)
            except Exception as e:
                logger.error(f"[QueueManager] 輪詢失敗: {e}", exc_info=True)
                time.sleep(60)

    def poll_queue(self) -> int:
        """
        輪詢佇列並分發任務

        流程：
        1. 從資料庫獲取 pending 任務
        2. 檢查執行器可用槽位
        3. 使用 TaskBuilder 生成完整任務配置
        4. 提交給 DownloadExecutor 執行

        Returns:
            處理的任務數量
        """
        # 檢查執行器是否已連接
        if not self._executor:
            logger.debug("[QueueManager] 執行器未連接，跳過輪詢")
            return 0

        # 檢查 TaskBuilder 是否可用
        if not self._task_builder:
            logger.warning("[QueueManager] TaskBuilder 未初始化，嘗試初始化")
            self._init_task_builder()
            if not self._task_builder:
                logger.error("[QueueManager] TaskBuilder 初始化失敗，跳過輪詢")
                return 0

        # 計算可用槽位（使用線程安全方法）
        active_count = self._executor.get_active_count()
        available_slots = self.max_workers - active_count

        if available_slots <= 0:
            logger.debug(
                f"[QueueManager] 無可用槽位 ({active_count}/{self.max_workers})"
            )
            return 0

        # 獲取 pending 任務
        pending_videos = self.get_pending_tasks(limit=available_slots)

        if not pending_videos:
            logger.debug("[QueueManager] 無待處理任務")
            return 0

        logger.info(
            f"[QueueManager] 發現 {len(pending_videos)} 個待處理任務，可用槽位: {available_slots}"
        )

        # 逐一處理任務（帶延遲，防止突發流量）
        processed = 0
        for i, video_info in enumerate(pending_videos):
            if self._process_and_submit_task(video_info):
                processed += 1

                # 如果還有更多任務要提交，添加隨機延遲
                if i < len(pending_videos) - 1:
                    delay = random.uniform(
                        self.task_submit_delay_min, self.task_submit_delay_max
                    )
                    logger.debug(
                        f"[QueueManager] 等待 {delay:.1f}s 後提交下一個任務..."
                    )
                    time.sleep(delay)

        return processed

    def _process_and_submit_task(self, video_info: Dict[str, Any]) -> bool:
        """
        處理單個任務：使用 TaskBuilder 生成配置並提交

        Args:
            video_info: 從資料庫獲取的影片資訊

        Returns:
            是否成功提交
        """
        video_id = video_info.get("video_id")

        try:
            # 檢查是否已在 download_archive 中（避免重複下載）
            if self._is_in_download_archive(video_id):
                logger.info(f"[QueueManager] 跳過已下載: {video_id}")
                self._mark_task_completed(video_id)
                return False

            # 補充 channel_name（TaskBuilder 需要）
            if not video_info.get("channel_name"):
                channel_info = self._get_channel_name(video_info.get("channel_id"))
                video_info["channel_name"] = channel_info

            # 補充 Shorts 判斷（如果 duration = 0，無法用時長判斷）
            # 安全取值：處理 None 值
            duration = video_info.get("duration")
            duration = int(duration) if duration is not None else 0
            if duration == 0:
                video_info["is_shorts"] = self._check_is_shorts(video_id)

            # 使用 TaskBuilder 生成完整任務配置
            task = self._task_builder.build_download_task(video_info)

            # 添加來源和優先級資訊
            task["source"] = video_info.get("source", "auto")
            task["priority"] = video_info.get("priority", 50)
            task["queue_id"] = video_info.get("queue_id")

            # 提交給執行器
            future = self._executor.submit_download(task)

            if future:
                logger.info(
                    f"[QueueManager] ✓ 任務已提交: {video_id} (preset={task.get('preset_name')})"
                )
                return True
            else:
                logger.warning(f"[QueueManager] 任務提交失敗: {video_id}")
                return False

        except Exception as e:
            logger.error(f"[QueueManager] 處理任務失敗 {video_id}: {e}", exc_info=True)
            return False

    def _get_channel_name(self, channel_id: str) -> str:
        """從資料庫或配置獲取頻道名稱"""
        if not channel_id:
            return "unknown"

        # 先從 channels 表查詢（使用 DAO）
        try:
            name = self._channel_repo.get_name(channel_id)
            if name:
                return name
        except Exception:
            pass

        # 從 ConfigLoader 查詢
        channel_info = self._config_loader.get_channel_info(channel_id)
        if channel_info:
            return channel_info.get("channel", {}).get("name", channel_id)

        return channel_id

    def _check_is_shorts(self, video_id: str) -> bool:
        """
        使用 HTTP HEAD 檢查影片是否為 Shorts

        原理：YouTube Shorts 的 URL 格式為 youtube.com/shorts/{video_id}
        如果該 URL 返回 200，則為 Shorts；否則為普通影片

        Args:
            video_id: YouTube 影片 ID

        Returns:
            True 如果是 Shorts，False 如果不是或檢查失敗
        """
        import requests

        shorts_url = f"https://www.youtube.com/shorts/{video_id}"

        try:
            # 使用 HEAD 請求（不下載內容，只檢查狀態碼）
            response = requests.head(
                shorts_url,
                timeout=10,
                allow_redirects=False,
                headers={
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
                },
            )

            is_shorts = response.status_code == 200
            logger.debug(f"[QueueManager] Shorts 檢查: {video_id} -> {is_shorts}")
            return is_shorts

        except requests.exceptions.RequestException as e:
            logger.warning(f"[QueueManager] Shorts 檢查失敗 {video_id}: {e}")
            return False

    def get_pending_tasks(self, limit: int = None) -> List[Dict[str, Any]]:
        """
        獲取待處理任務（動態 priority 排序）

        每次取任務時重新讀取 config，按最新的頻道 priority 排序
        多層級排序：priority DESC > sort_date DESC > added_at ASC

        優化：當 upload_date 為空時，使用 added_at 作為排序依據
        這解決了手動添加影片（upload_date=NULL）排序靠後的問題

        Args:
            limit: 返回數量限制

        Returns:
            任務列表
        """
        # 1. 從 DB 獲取所有 pending 任務（不排序）
        query = """
            SELECT 
                q.id as queue_id,
                q.video_id,
                q.priority as db_priority,
                q.source,
                q.added_at,
                v.title,
                v.channel_id,
                c.name as channel_name,
                v.duration,
                v.upload_date,
                v.live_status
            FROM download_queue q
            JOIN videos v ON q.video_id = v.video_id
            LEFT JOIN channels c ON v.channel_id = c.channel_id
            WHERE q.status = 'pending'
        """

        tasks = self.db.fetchall(query)
        if not tasks:
            return []

        # 2. 重新讀取最新 config 的頻道 priority
        channel_priorities = self._get_channel_priorities_from_config()

        # 3. 為每個任務計算動態 priority（改進：處理 None 值）
        for task in tasks:
            channel_id = task.get("channel_id")
            config_priority = channel_priorities.get(channel_id)
            db_priority = task.get("db_priority")

            # 三層回退：config → db → 預設值 50
            if config_priority is not None:
                task["priority"] = config_priority
            elif db_priority is not None:
                task["priority"] = db_priority
            else:
                task["priority"] = 50

        # 3.5. 數據清洗：確保所有用於排序的欄位不為 None
        for task in tasks:
            # 雙重保險：確保 priority 不為 None
            if task.get("priority") is None:
                task["priority"] = 50

            # 確保 upload_date 不為 None
            if task.get("upload_date") is None:
                task["upload_date"] = ""

            # 確保 added_at 不為 None
            if task.get("added_at") is None:
                task["added_at"] = ""

        # 4. 按動態 priority 排序（優化版：智能日期排序）
        def parse_upload_date(date_str: str) -> int:
            """
            將各種日期格式轉為可排序的整數（8位數 YYYYMMDD）

            Args:
                date_str: 日期字串（如 '20251207' 或 '2025-12-07'）

            Returns:
                8位數整數，失敗返回 0
            """
            if not date_str:
                return 0
            try:
                # 移除所有非數字字符，只保留前8位 (YYYYMMDD)
                digits = "".join(c for c in date_str if c.isdigit())
                return int(digits[:8]) if len(digits) >= 8 else 0
            except (ValueError, TypeError):
                return 0

        def get_sort_date(task: Dict[str, Any]) -> int:
            """
            智能獲取排序日期（統一返回 12 位數）

            邏輯：
            1. 優先使用 upload_date（真實上傳日期）
               - 原始格式：YYYYMMDD（8位數）
               - 補齊為：YYYYMMDD0000（12位數，時分為 00:00）

            2. 如果 upload_date 為空，使用 added_at（添加時間）
               - 原始格式：'YYYY-MM-DD HH:MM:SS'
               - 轉換為：YYYYMMDDHHMM（12位數，保留時分）

            設計原因：
            - 統一為 12 位數，確保排序一致性
            - upload_date 補 0000 表示當天 00:00，會排在同天手動影片之前
            - 同一天內，手動影片按添加時間（時分）排序

            Args:
                task: 任務字典

            Returns:
                12位數整數（YYYYMMDDHHMM），失敗返回 0
            """
            upload_date = task.get("upload_date", "")
            if upload_date:
                parsed = parse_upload_date(upload_date)
                if parsed > 0:
                    # 補齊到 12 位數：YYYYMMDD → YYYYMMDD0000
                    # 例如：20251207 → 202512070000
                    return parsed * 10000

            # Fallback: 使用 added_at（保留到分鐘）
            added_at = task.get("added_at", "")
            if added_at:
                try:
                    # added_at 格式: '2025-12-07 10:30:45'
                    # 提取數字: '20251207103045'
                    # 取前 12 位: '202512071030'
                    digits = "".join(c for c in added_at if c.isdigit())
                    return int(digits[:12]) if len(digits) >= 12 else 0
                except (ValueError, TypeError):
                    pass

            return 0

        sorted_tasks = sorted(
            tasks,
            key=lambda x: (
                -x["priority"],  # priority DESC（數字越大越優先）
                -get_sort_date(x),  # 智能日期排序 DESC（日期越新越優先）
                x["added_at"],  # added_at ASC（同日期內，先加入的先處理）
            ),
        )

        # 5. 限制返回數量
        if limit:
            sorted_tasks = sorted_tasks[:limit]

        logger.debug(
            f"[QueueManager] Dynamic priority applied, {len(sorted_tasks)} tasks sorted"
        )
        return sorted_tasks

    def _get_channel_priorities_from_config(self) -> Dict[str, int]:
        """
        從最新 config 讀取所有頻道的 priority（帶快取機制）

        Returns:
            {channel_id: priority} 字典
        """
        # 檢查快取是否有效（每 60 秒重新讀取一次）
        import time

        current_time = time.time()
        cache_ttl = 60  # 快取有效期 60 秒

        if hasattr(self, "_priority_cache") and hasattr(self, "_priority_cache_time"):
            if current_time - self._priority_cache_time < cache_ttl:
                return self._priority_cache

        priorities = {}

        try:
            # 重新讀取 config
            channels_config = self._config_loader.load_channels_config(
                force_reload=True
            )
            categories = channels_config.get("categories", [])

            for category in categories:
                for channel in category.get("channels", []):
                    channel_id = channel.get("channel_id")
                    priority = channel.get("priority", 50)
                    if channel_id:
                        priorities[channel_id] = priority

            # 更新快取
            self._priority_cache = priorities
            self._priority_cache_time = current_time

            logger.debug(
                f"[QueueManager] Loaded {len(priorities)} channel priorities from config"
            )

        except Exception as e:
            logger.warning(f"[QueueManager] Failed to load channel priorities: {e}")

        return priorities

    def reload_config(self) -> None:
        """重新載入配置（熱重載支援）"""
        logger.info("[QueueManager] 重新載入配置...")
        self._config_loader.reload_all()
        self._init_task_builder()
        logger.info("[QueueManager] ✓ 配置已重新載入")

    def get_queue_mode(self) -> str:
        """
        獲取queuemode

        Returns:
            queuemode：sequential, limited, concurrent
        """
        mode = self.config.get("system", {}).get("queue_mode", "limited")
        return mode

    def _is_in_download_archive(self, video_id: str) -> bool:
        """
        檢查影片是否已在 download_archive 中

        Args:
            video_id: 影片 ID

        Returns:
            是否已下載
        """
        archive_file = self.config.get("download", {}).get(
            "archive_file", "./data/download_archive.txt"
        )

        try:
            from pathlib import Path

            archive_path = Path(archive_file)

            if not archive_path.exists():
                return False

            with open(archive_path, "r", encoding="utf-8") as f:
                for line in f:
                    if video_id in line:
                        return True

            return False

        except Exception as e:
            logger.debug(f"[QueueManager] 檢查 archive 失敗: {e}")
            return False

    def _mark_task_completed(self, video_id: str) -> None:
        """
        標記任務為已完成（跳過）

        Args:
            video_id: 影片 ID
        """
        try:
            self._queue_repo.update_status(video_id, "completed")
        except Exception as e:
            logger.debug(f"[QueueManager] 標記完成失敗: {e}")

    def get_queue_stats(self) -> Dict[str, int]:
        """
        獲取queuestats

        Returns:
            stats字典
        """
        # 使用 DAO 獲取統計
        return self._queue_repo.get_stats()

        return stats

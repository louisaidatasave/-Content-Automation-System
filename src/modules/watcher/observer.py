"""
[3] Watch Folder Observer - 檔案監控
監控 .watch 目錄的檔案變更

優化歷史:
- 2026-01-24: W1 修復 video_archive → videos 表名
- 2026-01-24: W2 添加錯誤重試機制 (max_retries)
- 2026-01-24: W3 移除硬編碼等待時間，改用配置
- 2026-01-24: W4 完善 Playlist/Channel 不支持的警告訊息
- 2026-01-24: W5 文件操作添加重試機制
- 2026-01-24: W6 備援掃描添加處理中鎖定，防止重複觸發
- 2026-01-24: W7 添加配置驗證
"""

import logging
import time
import threading
from pathlib import Path
from typing import Dict, Any, Callable, Optional, Set
from datetime import datetime
import shutil

from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler, FileSystemEvent

from .parser import LinkParser
from core.event_bus import event_bus, EventType

logger = logging.getLogger(__name__)


# 支援的監控檔案及其優先級
WATCH_FILES = {
    "vip.txt": {"priority": 100, "source": "vip"},
    "normal.txt": {"priority": 50, "source": "manual"},
    "playlist.txt": {"priority": 50, "source": "manual"},
}

# 預設配置常量
DEFAULT_FILE_WAIT_TIME = 0.5  # 檔案寫入等待時間（秒）
DEFAULT_BACKUP_SCAN_INTERVAL = 60  # 備援掃描間隔（秒）
DEFAULT_MAX_RETRIES = 3  # 操作最大重試次數
DEFAULT_RETRY_DELAY = 1.0  # 重試延遲（秒）


class WatchFolderHandler(FileSystemEventHandler):
    """檔案系統事件處理器"""

    def __init__(
        self,
        callback: Callable[[str], None],
        file_wait_time: float = DEFAULT_FILE_WAIT_TIME,
    ):
        """
        初始化事件處理器

        Args:
            callback: 檔案變更回調函數
            file_wait_time: 等待檔案寫入完成的時間（秒）
        """
        super().__init__()
        self.callback = callback
        self.file_wait_time = file_wait_time
        self._processing: Set[str] = set()
        self._lock = threading.Lock()

    def on_created(self, event: FileSystemEvent) -> None:
        """檔案創建事件"""
        if not event.is_directory and self._should_process(event.src_path):
            self._process_file(event.src_path)

    def on_modified(self, event: FileSystemEvent) -> None:
        """檔案修改事件"""
        if not event.is_directory and self._should_process(event.src_path):
            self._process_file(event.src_path)

    def _should_process(self, file_path: str) -> bool:
        """
        判斷是否應該處理該檔案

        Args:
            file_path: 檔案路徑

        Returns:
            是否處理
        """
        path = Path(file_path)

        # 只處理 .txt 檔案
        if path.suffix != ".txt":
            return False

        # 只處理支援的檔案
        if path.name not in WATCH_FILES:
            return False

        # 避免重複處理
        with self._lock:
            if file_path in self._processing:
                return False

        return True

    def _process_file(self, file_path: str) -> None:
        """
        處理檔案

        Args:
            file_path: 檔案路徑
        """
        with self._lock:
            self._processing.add(file_path)

        try:
            # W3: 使用可配置的等待時間
            time.sleep(self.file_wait_time)

            # 調用回調函數
            self.callback(file_path)

        finally:
            with self._lock:
                self._processing.discard(file_path)


class WatchFolderObserver:
    """Watch Folder 監控器"""

    def __init__(self, config: Dict[str, Any], database):
        """
        初始化監控器

        Args:
            config: 配置字典
            database: 資料庫實例
        """
        self.config = config
        self.db = database

        # W7: 驗證並讀取配置
        watch_config = self._validate_config(config)

        # 從配置讀取路徑，預設為 .watch
        self.watch_dir = Path(watch_config.get("path", ".watch"))
        self.processed_dir = self.watch_dir / "processed"
        self.error_dir = self.watch_dir / "error"

        # W3: 從配置讀取等待時間
        self._file_wait_time = watch_config.get(
            "file_wait_time", DEFAULT_FILE_WAIT_TIME
        )

        # W2: 從配置讀取重試參數
        self._max_retries = watch_config.get("max_retries", DEFAULT_MAX_RETRIES)
        self._retry_delay = watch_config.get("retry_delay", DEFAULT_RETRY_DELAY)

        # 創建目錄
        self._ensure_directories()

        # 初始化元件
        self.parser = LinkParser()
        self.observer = Observer()
        self._running = False

        # 備援掃描計時器
        self._backup_timer: Optional[threading.Timer] = None
        self._backup_interval = watch_config.get(
            "backup_scan_interval", DEFAULT_BACKUP_SCAN_INTERVAL
        )

        # W6: 備援掃描處理鎖（防止重複觸發）
        self._scan_lock = threading.Lock()
        self._files_being_processed: Set[str] = set()

    def _validate_config(self, config: Dict[str, Any]) -> Dict[str, Any]:
        """
        W7: 驗證配置並返回 watch_folder 配置區塊

        Args:
            config: 完整配置字典

        Returns:
            watch_folder 配置區塊
        """
        watch_config = config.get("watch_folder", {})

        # 驗證路徑
        path = watch_config.get("path", ".watch")
        if not isinstance(path, str) or not path:
            logger.warning(
                "[WatchFolder] Invalid path in config, using default '.watch'"
            )
            watch_config["path"] = ".watch"

        # 驗證數值配置
        numeric_configs = [
            ("file_wait_time", DEFAULT_FILE_WAIT_TIME, 0.1, 10.0),
            ("backup_scan_interval", DEFAULT_BACKUP_SCAN_INTERVAL, 10, 3600),
            ("max_retries", DEFAULT_MAX_RETRIES, 1, 10),
            ("retry_delay", DEFAULT_RETRY_DELAY, 0.1, 30.0),
        ]

        for key, default, min_val, max_val in numeric_configs:
            value = watch_config.get(key, default)
            if (
                not isinstance(value, (int, float))
                or value < min_val
                or value > max_val
            ):
                logger.warning(
                    f"[WatchFolder] Invalid {key}={value}, using default {default} "
                    f"(valid range: {min_val}-{max_val})"
                )
                watch_config[key] = default

        return watch_config

    def _ensure_directories(self) -> None:
        """確保所有必要目錄存在"""
        self.watch_dir.mkdir(exist_ok=True)
        self.processed_dir.mkdir(exist_ok=True)
        self.error_dir.mkdir(exist_ok=True)

        # 確保監控檔案存在
        for filename in WATCH_FILES:
            file_path = self.watch_dir / filename
            if not file_path.exists():
                file_path.touch()

    def start(self) -> None:
        """啟動監控"""
        if self._running:
            logger.warning("[WatchFolder] Observer already running")
            return

        logger.info(f"[WatchFolder] Starting observer | path={self.watch_dir}")

        # 設置事件處理器（W3: 傳入可配置的等待時間）
        event_handler = WatchFolderHandler(self._process_file, self._file_wait_time)
        self.observer.schedule(event_handler, str(self.watch_dir), recursive=False)

        # 啟動 watchdog 監控
        self.observer.start()
        self._running = True

        # 啟動備援掃描
        self._start_backup_scan()

        logger.info("[WatchFolder] ✓ Observer started")

    def stop(self) -> None:
        """停止監控"""
        if not self._running:
            return

        logger.info("[WatchFolder] Stopping observer...")

        # 停止備援掃描
        self._stop_backup_scan()

        # 停止 watchdog
        self.observer.stop()
        self.observer.join(timeout=5)
        self._running = False

        logger.info("[WatchFolder] ✓ Observer stopped")

    def _start_backup_scan(self) -> None:
        """啟動備援定時掃描"""

        def scan_loop():
            if self._running:
                self._scan_all_files()
                self._backup_timer = threading.Timer(self._backup_interval, scan_loop)
                self._backup_timer.daemon = True
                self._backup_timer.start()

        # 首次掃描延遲啟動
        self._backup_timer = threading.Timer(self._backup_interval, scan_loop)
        self._backup_timer.daemon = True
        self._backup_timer.start()
        logger.debug(
            f"[WatchFolder] Backup scan started | interval={self._backup_interval}s"
        )

    def _stop_backup_scan(self) -> None:
        """停止備援定時掃描"""
        if self._backup_timer:
            self._backup_timer.cancel()
            self._backup_timer = None

    def _scan_all_files(self) -> None:
        """掃描所有監控檔案（備援機制）"""
        for filename in WATCH_FILES:
            file_path = self.watch_dir / filename
            file_path_str = str(file_path)

            # W6: 檢查檔案是否正在處理中
            with self._scan_lock:
                if file_path_str in self._files_being_processed:
                    logger.debug(
                        f"[WatchFolder] Skipping {filename} (already processing)"
                    )
                    continue

            if file_path.exists() and file_path.stat().st_size > 0:
                logger.debug(f"[WatchFolder] Backup scan detected: {filename}")
                self._process_file(file_path_str)

    def _process_file(self, file_path: str) -> None:
        """
        處理檔案

        Args:
            file_path: 檔案路徑
        """
        path = Path(file_path)
        file_path_str = str(path)

        # W6: 標記檔案正在處理
        with self._scan_lock:
            if file_path_str in self._files_being_processed:
                logger.debug(f"[WatchFolder] File already being processed: {path.name}")
                return
            self._files_being_processed.add(file_path_str)

        try:
            self._process_file_internal(path)
        finally:
            # W6: 處理完成，移除標記
            with self._scan_lock:
                self._files_being_processed.discard(file_path_str)

    def _process_file_internal(self, path: Path) -> None:
        """
        內部檔案處理邏輯

        Args:
            path: 檔案路徑
        """
        # 檢查檔案是否存在且有內容
        if not path.exists() or path.stat().st_size == 0:
            return

        logger.info(f"[WatchFolder] Processing file: {path.name}")

        # 取得檔案配置
        file_config = WATCH_FILES.get(path.name, {"priority": 50, "source": "manual"})
        priority = file_config["priority"]
        source = file_config["source"]

        # 解析連結
        links = self.parser.parse_file(str(path))

        if not links:
            logger.warning(f"[WatchFolder] No valid links in file: {path.name}")
            self._move_to_error_with_retry(path)
            return

        # 加入資料庫佇列
        added_count = 0
        skipped_playlist = 0
        skipped_channel = 0

        for link in links:
            if link["type"] in ("video", "shorts"):
                if self._add_to_queue_with_retry(link["id"], priority, source):
                    added_count += 1
            elif link["type"] == "playlist":
                # W4: 更明確的不支援訊息
                skipped_playlist += 1
            elif link["type"] == "channel":
                # W4: 更明確的不支援訊息
                skipped_channel += 1

        # W4: 彙總顯示不支援的連結類型
        if skipped_playlist > 0:
            logger.warning(
                f"[WatchFolder] Skipped {skipped_playlist} playlist(s) - "
                "playlist expansion not yet implemented. Please add individual video URLs."
            )
        if skipped_channel > 0:
            logger.warning(
                f"[WatchFolder] Skipped {skipped_channel} channel(s) - "
                "channel indexing not yet implemented. Please add individual video URLs."
            )

        logger.info(f"[WatchFolder] ✓ Added {added_count}/{len(links)} tasks to queue")

        # 移動到已處理目錄
        self._move_to_processed_with_retry(path, priority, added_count)

        # 重新建立空檔案
        path.touch()

        # 發送事件
        event_bus.publish(
            EventType.WATCH_FOLDER_PROCESSED,
            {
                "count": added_count,
                "file": path.name,
                "source": source,
                "priority": priority,
            },
        )

    def _add_to_queue_with_retry(
        self, video_id: str, priority: int, source: str
    ) -> bool:
        """
        W2: 添加到下載佇列（帶重試）

        Args:
            video_id: 影片 ID
            priority: 優先級
            source: 來源 ('vip' 或 'manual')

        Returns:
            是否添加成功
        """
        for attempt in range(self._max_retries):
            try:
                return self._add_to_queue(video_id, priority, source)
            except Exception as e:
                if attempt < self._max_retries - 1:
                    logger.warning(
                        f"[WatchFolder] Retry {attempt + 1}/{self._max_retries} "
                        f"for adding {video_id}: {e}"
                    )
                    time.sleep(self._retry_delay)
                else:
                    logger.error(
                        f"[WatchFolder] Failed to add {video_id} after "
                        f"{self._max_retries} attempts: {e}"
                    )
        return False

    def _add_to_queue(self, video_id: str, priority: int, source: str) -> bool:
        """
        添加到下載佇列

        Args:
            video_id: 影片 ID
            priority: 優先級
            source: 來源 ('vip' 或 'manual')

        Returns:
            是否添加成功
        """
        # 使用 transaction 保護
        with self.db.transaction():
            # W1: 檢查是否已存在於 videos 表
            existing = self.db.fetchone(
                "SELECT video_id FROM videos WHERE video_id = ?", (video_id,)
            )

            if existing:
                logger.debug(f"[WatchFolder] Video already exists: {video_id}")
                return False

            # W1: 插入影片記錄到 videos 表
            self.db.execute(
                """INSERT INTO videos (video_id, channel_id, title, source, priority, status)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (
                    video_id,
                    "manual",
                    f"Manual: {video_id}",
                    source,
                    priority,
                    "pending",
                ),
            )

            # 插入下載佇列記錄
            self.db.execute(
                """INSERT INTO download_queue (video_id, priority, status, source)
                   VALUES (?, ?, ?, ?)""",
                (video_id, priority, "pending", source),
            )

        logger.info(
            f"[WatchFolder] ✓ Added to queue: {video_id} | source={source} priority={priority}"
        )

        # 發送任務添加事件
        event_bus.publish(
            EventType.QUEUE_TASK_ADDED,
            {"video_id": video_id, "priority": priority, "source": source},
        )

        return True

    def _move_to_processed_with_retry(
        self, file_path: Path, priority: int, video_count: int
    ) -> None:
        """
        W5: 移動到已處理目錄（帶重試）

        Args:
            file_path: 檔案路徑
            priority: 優先級
            video_count: 處理的影片數量
        """
        for attempt in range(self._max_retries):
            try:
                self._move_to_processed(file_path, priority, video_count)
                return
            except Exception as e:
                if attempt < self._max_retries - 1:
                    logger.warning(
                        f"[WatchFolder] Retry {attempt + 1}/{self._max_retries} "
                        f"for moving to processed: {e}"
                    )
                    time.sleep(self._retry_delay)
                else:
                    logger.error(
                        f"[WatchFolder] Failed to move to processed after "
                        f"{self._max_retries} attempts: {e}"
                    )

    def _move_to_processed(
        self, file_path: Path, priority: int, video_count: int
    ) -> None:
        """
        移動到已處理目錄

        Args:
            file_path: 檔案路徑
            priority: 優先級
            video_count: 處理的影片數量
        """
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        prefix = "vip" if priority == 100 else "normal"
        new_name = f"{prefix}_{timestamp}.txt"
        new_path = self.processed_dir / new_name

        shutil.copy2(str(file_path), str(new_path))
        logger.info(f"[WatchFolder] Copied to processed: {new_path.name}")

        # 記錄到資料庫
        self._record_history(file_path.name, video_count, priority, "processed")

    def _move_to_error_with_retry(self, file_path: Path) -> None:
        """
        W5: 移動到錯誤目錄（帶重試）

        Args:
            file_path: 檔案路徑
        """
        for attempt in range(self._max_retries):
            try:
                self._move_to_error(file_path)
                return
            except Exception as e:
                if attempt < self._max_retries - 1:
                    logger.warning(
                        f"[WatchFolder] Retry {attempt + 1}/{self._max_retries} "
                        f"for moving to error: {e}"
                    )
                    time.sleep(self._retry_delay)
                else:
                    logger.error(
                        f"[WatchFolder] Failed to move to error after "
                        f"{self._max_retries} attempts: {e}"
                    )

    def _move_to_error(self, file_path: Path) -> None:
        """
        移動到錯誤目錄

        Args:
            file_path: 檔案路徑
        """
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        new_name = f"error_{timestamp}.txt"
        new_path = self.error_dir / new_name

        shutil.copy2(str(file_path), str(new_path))
        # 清空原檔案
        file_path.write_text("")
        logger.info(f"[WatchFolder] Copied to error: {new_path.name}")

        # 記錄到資料庫
        self._record_history(file_path.name, 0, 0, "error")

    def _record_history(
        self, file_name: str, video_count: int, priority: int, status: str
    ) -> None:
        """
        記錄處理歷史到資料庫

        Args:
            file_name: 檔案名稱
            video_count: 處理的影片數量
            priority: 優先級
            status: 狀態 ('processed' 或 'error')
        """
        try:
            self.db.execute(
                """INSERT INTO watch_history (file_name, video_count, priority, status)
                   VALUES (?, ?, ?, ?)""",
                (file_name, video_count, priority, status),
            )
            self.db.commit()
        except Exception as e:
            logger.error(f"[WatchFolder] Failed to record history: {e}")

    @property
    def is_running(self) -> bool:
        """是否正在運行"""
        return self._running

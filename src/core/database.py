"""
[SPEC 03] Database - 資料庫連接與管理
提供 SQLite 資料庫的初始化、連接和操作
"""

import sqlite3
import logging
import threading
from pathlib import Path
from typing import Optional, List, Dict, Any
from contextlib import contextmanager

logger = logging.getLogger(__name__)


class Database:
    """SQLite 資料庫管理器（線程安全）"""

    def __init__(self, db_path: str = "data/ytauto.db"):
        """
        初始化資料庫管理器

        Args:
            db_path: 資料庫文件路徑
        """
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._local = threading.local()  # 線程本地存儲
        self._lock = threading.Lock()  # 用於初始化操作

    def connect(self) -> sqlite3.Connection:
        """
        建立資料庫連接（每個線程獨立連接，WAL 模式）

        Returns:
            資料庫連接對象
        """
        # 檢查當前線程是否已有連接
        if not hasattr(self._local, "connection") or self._local.connection is None:
            self._local.connection = sqlite3.connect(
                self.db_path,
                timeout=30.0,  # 增加超時時間
            )
            self._local.connection.row_factory = sqlite3.Row

            # 啟用 WAL 模式（提升並發性能）
            self._local.connection.execute("PRAGMA journal_mode=WAL")
            self._local.connection.execute(
                "PRAGMA synchronous=FULL"
            )  # FULL 模式防止索引損壞
            self._local.connection.execute("PRAGMA cache_size=-64000")  # 64MB cache
            self._local.connection.execute("PRAGMA busy_timeout=30000")  # 30秒等待

            thread_id = threading.current_thread().name
            logger.debug(
                f"[Database] ✓ Connected | thread={thread_id} path={self.db_path}"
            )

        return self._local.connection

    def close(self) -> None:
        """關閉當前線程的資料庫連接"""
        if hasattr(self._local, "connection") and self._local.connection:
            self._local.connection.close()
            self._local.connection = None
            thread_id = threading.current_thread().name
            logger.debug(f"[Database] Connection closed | thread={thread_id}")

    def safe_shutdown(self) -> None:
        """安全關閉資料庫（執行 checkpoint 確保 WAL 寫入主檔案）"""
        try:
            conn = sqlite3.connect(self.db_path, timeout=10.0)
            conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            conn.close()
            logger.info("[Database] ✓ WAL checkpoint completed")
        except Exception as e:
            logger.warning(f"[Database] WAL checkpoint failed: {e}")

        # 關閉當前線程連接
        self.close()

    @contextmanager
    def transaction(self):
        """
        事務上下文管理器

        Usage:
            with db.transaction():
                db.execute("INSERT ...")
        """
        conn = self.connect()
        try:
            yield conn
            conn.commit()
            logger.debug("[Database] Transaction committed")
        except Exception as e:
            conn.rollback()
            logger.error(f"[Database] Transaction rollback | error={e}")
            raise

    def initialize_schema(self) -> None:
        """初始化資料庫結構"""
        logger.info("[Database] Initializing database schema...")

        conn = self.connect()
        cursor = conn.cursor()

        # 頻道表
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS channels (
                channel_id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                category TEXT,
                priority INTEGER DEFAULT 50,
                enabled INTEGER DEFAULT 1,
                last_indexed TIMESTAMP,
                total_videos INTEGER DEFAULT 0,
                total_size INTEGER DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # 影片表
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS videos (
                video_id TEXT PRIMARY KEY,
                channel_id TEXT NOT NULL,
                title TEXT NOT NULL,
                description TEXT,
                duration INTEGER,
                upload_date TEXT,
                view_count INTEGER,
                like_count INTEGER,
                thumbnail_url TEXT,
                live_status TEXT,
                source TEXT DEFAULT 'auto',
                priority INTEGER DEFAULT 50,
                status TEXT DEFAULT 'pending',
                file_path TEXT,
                file_size INTEGER,
                download_speed REAL,
                error_message TEXT,
                retry_count INTEGER DEFAULT 0,
                final_path TEXT,
                post_processed INTEGER DEFAULT 0,
                post_process_warnings TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (channel_id) REFERENCES channels(channel_id)
            )
        """)

        # 下載佇列表
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS download_queue (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                video_id TEXT NOT NULL,
                priority INTEGER DEFAULT 50,
                status TEXT DEFAULT 'pending',
                source TEXT DEFAULT 'auto',
                added_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                started_at TIMESTAMP,
                completed_at TIMESTAMP,
                FOREIGN KEY (video_id) REFERENCES videos(video_id)
            )
        """)

        # 統計表
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS stats (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                date TEXT NOT NULL,
                downloads INTEGER DEFAULT 0,
                total_size INTEGER DEFAULT 0,
                avg_speed REAL DEFAULT 0,
                errors INTEGER DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # Watch Folder 記錄表
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS watch_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                file_name TEXT NOT NULL,
                video_count INTEGER DEFAULT 0,
                priority INTEGER,
                status TEXT DEFAULT 'processed',
                error_msg TEXT,
                processed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # 建立索引
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_videos_status ON videos(status)")
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_videos_channel ON videos(channel_id)"
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_queue_priority ON download_queue(priority DESC, added_at)"
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_queue_status ON download_queue(status)"
        )

        # 資料庫遷移：為現有資料庫添加新欄位（如果不存在）
        self._migrate_schema(cursor)

        conn.commit()
        logger.info("[Database] ✓ Database schema initialized")

    def _migrate_schema(self, cursor: sqlite3.Cursor) -> None:
        """
        資料庫遷移：為現有資料庫添加新欄位

        Args:
            cursor: 資料庫游標
        """
        # ========== videos 表遷移 ==========
        cursor.execute("PRAGMA table_info(videos)")
        existing_video_columns = {row[1] for row in cursor.fetchall()}

        video_new_columns = [
            ("final_path", "TEXT"),
            ("post_processed", "INTEGER DEFAULT 0"),
            ("post_process_warnings", "TEXT"),
            ("download_speed", "REAL"),
            ("error_message", "TEXT"),
            ("retry_count", "INTEGER DEFAULT 0"),
            ("recovery_count", "INTEGER DEFAULT 0"),  # 定期重試計數（與內部重試分離）
            ("live_status", "TEXT"),  # 直播狀態
        ]

        for column_name, column_type in video_new_columns:
            if column_name not in existing_video_columns:
                try:
                    cursor.execute(
                        f"ALTER TABLE videos ADD COLUMN {column_name} {column_type}"
                    )
                    logger.info(f"[Database] Added column: videos.{column_name}")
                except sqlite3.OperationalError as e:
                    logger.debug(
                        f"[Database] Column may already exist: {column_name} - {e}"
                    )

        # ========== channels 表遷移 (純 DB 模式支援) ==========
        cursor.execute("PRAGMA table_info(channels)")
        existing_channel_columns = {row[1] for row in cursor.fetchall()}

        channel_new_columns = [
            ("preset", "TEXT"),  # 頻道級 preset 覆蓋
            ("max_videos", "INTEGER DEFAULT 50"),  # 索引時最大影片數
            ("category_confidence", "REAL"),  # 自動分類信心度
            ("category_method", "TEXT"),  # 分類方法
            ("description", "TEXT"),  # 頻道描述
        ]

        for column_name, column_type in channel_new_columns:
            if column_name not in existing_channel_columns:
                try:
                    cursor.execute(
                        f"ALTER TABLE channels ADD COLUMN {column_name} {column_type}"
                    )
                    logger.info(f"[Database] Added column: channels.{column_name}")
                except sqlite3.OperationalError as e:
                    logger.debug(
                        f"[Database] Column may already exist: {column_name} - {e}"
                    )

    def execute(self, query: str, params: tuple = ()) -> sqlite3.Cursor:
        """
        執行 SQL 查詢

        Args:
            query: SQL 查詢語句
            params: 查詢參數

        Returns:
            游標對象
        """
        try:
            conn = self.connect()
            return conn.execute(query, params)
        except sqlite3.Error as e:
            # 截取查詢前 100 字元用於日誌
            query_preview = query[:100] + "..." if len(query) > 100 else query
            logger.error(f"[Database] Execute failed | query={query_preview} error={e}")
            raise

    def commit(self) -> None:
        """提交當前線程的事務"""
        if hasattr(self._local, "connection") and self._local.connection:
            self._local.connection.commit()

    def fetchone(self, query: str, params: tuple = ()) -> Optional[Dict[str, Any]]:
        """
        查詢單條記錄

        Args:
            query: SQL 查詢語句
            params: 查詢參數

        Returns:
            記錄字典或 None
        """
        cursor = self.execute(query, params)
        row = cursor.fetchone()
        return dict(row) if row else None

    def fetchall(self, query: str, params: tuple = ()) -> List[Dict[str, Any]]:
        """
        查詢多條記錄

        Args:
            query: SQL 查詢語句
            params: 查詢參數

        Returns:
            記錄字典列表
        """
        cursor = self.execute(query, params)
        rows = cursor.fetchall()
        return [dict(row) for row in rows]

    def vacuum(self) -> None:
        """執行 VACUUM 優化資料庫"""
        logger.info("[Database] Running VACUUM optimization...")
        conn = self.connect()
        conn.execute("VACUUM")
        logger.info("[Database] ✓ VACUUM completed")

    def analyze(self) -> None:
        """執行 ANALYZE 更新統計信息"""
        logger.info("[Database] Running ANALYZE...")
        conn = self.connect()
        conn.execute("ANALYZE")
        logger.info("[Database] ✓ ANALYZE completed")

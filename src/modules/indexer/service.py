"""
[4+5] IndexingService - 索引服務守護進程
整合影片索引和佇列管理

繼承 BaseService，與其他服務保持一致的架構模式

運行模式：持續運行（while True）
- 設計理念：持續監控新影片
- 三階段策略：RSS → API → yt-dlp
- 配額管理：API 配額檢查
- 批量處理：記憶體緩衝 + 批量寫入

主要功能：
- 持續索引所有頻道的新影片
- 過濾和優先級計算
- 批量寫入下載佇列
"""

import logging
import time
import threading
from typing import Dict, Any, Optional
from datetime import datetime
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from core.base_service import BaseService
from core.event_bus import event_bus, EventType
from .manager import IndexManager

logger = logging.getLogger(__name__)

# 持續運行模式的間隔（秒）
CONTINUOUS_MODE_INTERVAL = 300  # 每輪索引完成後等待 5 分鐘


class IndexingService(BaseService):
    """
    [4+5] 索引服務守護進程
    整合 IndexManager + 佇列寫入
    支援兩種模式：持續運行 / 定時排程
    """
    
    def __init__(self, config: Dict[str, Any], database, youtube_api=None):
        """
        初始化索引服務
        
        Args:
            config: 配置字典
            database: 資料庫實例
            youtube_api: YouTube API 客戶端（可選，用於三階段策略）
        """
        super().__init__(config, name="IndexingService")
        self.db = database
        self.youtube_api = youtube_api
        self._index_manager: Optional[IndexManager] = None
        
        # 索引配置
        index_config = config.get('indexer', {})
        self._index_cron = index_config.get('cron', '0 */6 * * *')  # 預設每 6 小時
        self._startup_index = index_config.get('index_on_startup', True)
        self._continuous_mode = index_config.get('continuous_mode', False)  # 持續運行模式
        self._continuous_interval = index_config.get('continuous_interval', CONTINUOUS_MODE_INTERVAL)
        
        # 持續運行控制
        self._continuous_thread: Optional[threading.Thread] = None
        self._stop_continuous = threading.Event()
        
        # 統計
        self._last_index_time: Optional[str] = None
        self._total_indexed = 0
        self._round_count = 0  # 索引輪數
    
    def _startup_check(self):
        """
        啟動時檢查（實現 BaseService 抽象方法）
        
        初始化 IndexManager，可選執行首次索引或啟動持續運行
        """
        logger.info("[IndexingService] Startup check...")
        
        # 初始化 IndexManager（傳入 YouTube API 客戶端）
        self._index_manager = IndexManager(self.config, self.db, self.youtube_api)
        self._index_manager.load_channels_from_config()
        
        channel_count = len(self._index_manager.channels)
        logger.info(f"[IndexingService] Loaded {channel_count} channels")
        
        # 檢查 API 配額狀態
        if self.youtube_api:
            quota_status = self.youtube_api.get_quota_status()
            logger.info(f"[IndexingService] API quota status: {quota_status}")
        
        # 持續運行模式
        if self._continuous_mode:
            logger.info("[IndexingService] Starting continuous mode...")
            self._start_continuous_indexing()
        # 啟動時索引（可選）- 使用獨立線程，不阻塞主流程
        elif self._startup_index and channel_count > 0:
            logger.info("[IndexingService] Starting async startup indexing...")
            import threading
            self._startup_index_thread = threading.Thread(
                target=self._run_indexing,
                name="StartupIndexing",
                daemon=True
            )
            self._startup_index_thread.start()
        else:
            logger.info("[IndexingService] Skipping startup indexing")
    
    def _setup_schedules(self):
        """
        設置排程任務（實現 BaseService 抽象方法）
        
        設置定期索引任務
        """
        # 解析 cron 表達式
        try:
            # 簡單解析：假設格式為 "分 時 日 月 週"
            parts = self._index_cron.split()
            if len(parts) == 5:
                minute, hour, day, month, day_of_week = parts
                
                self.scheduler.add_job(
                    self._run_indexing,
                    CronTrigger(
                        minute=minute,
                        hour=hour,
                        day=day if day != '*' else None,
                        month=month if month != '*' else None,
                        day_of_week=day_of_week if day_of_week != '*' else None
                    ),
                    id='scheduled_indexing',
                    name='Scheduled Video Indexing'
                )
                logger.info(f"[IndexingService] Scheduled indexing: {self._index_cron}")
            else:
                # 備用：每 6 小時
                self.scheduler.add_job(
                    self._run_indexing,
                    IntervalTrigger(hours=6),
                    id='scheduled_indexing',
                    name='Scheduled Video Indexing (every 6h)'
                )
                logger.info("[IndexingService] Scheduled indexing: every 6 hours")
                
        except Exception as e:
            logger.warning(f"[IndexingService] Failed to parse cron, using interval: {e}")
            self.scheduler.add_job(
                self._run_indexing,
                IntervalTrigger(hours=6),
                id='scheduled_indexing',
                name='Scheduled Video Indexing (every 6h)'
            )
        
        self._log_next_run_times()
    
    def _run_indexing(self):
        """
        執行索引（核心邏輯）
        """
        try:
            self._round_count += 1
            logger.info(f"[IndexingService] Starting indexing round #{self._round_count}...")
            start_time = datetime.now()
            
            # 檢查 API 配額
            if self.youtube_api:
                if not self.youtube_api.has_quota_available():
                    logger.warning("[IndexingService] API quota exhausted, will use RSS/yt-dlp only")
            
            # 執行順序索引（記憶體緩衝 + 批量寫入）
            stats = self._index_manager.start_sequential_indexing()
            
            # 更新統計
            self._last_index_time = start_time.isoformat()
            self._total_indexed += stats.get('new_videos', 0)
            
            duration = (datetime.now() - start_time).total_seconds()
            source_stats = stats.get('source_stats', {})
            
            logger.info(
                f"[IndexingService] ✓ Round #{self._round_count} completed | "
                f"new={stats.get('new_videos', 0)} "
                f"filtered={stats.get('filtered_videos', 0)} "
                f"sources=(rss:{source_stats.get('rss', 0)}, api:{source_stats.get('api', 0)}, ytdlp:{source_stats.get('ytdlp', 0)}) "
                f"duration={duration:.1f}s"
            )
            
        except Exception as e:
            logger.error(f"[IndexingService] ✗ Indexing failed: {e}")
    
    def _start_continuous_indexing(self):
        """
        啟動持續運行模式（while True 循環）
        """
        if self._continuous_thread and self._continuous_thread.is_alive():
            logger.warning("[IndexingService] Continuous indexing already running")
            return
        
        self._stop_continuous.clear()
        self._continuous_thread = threading.Thread(
            target=self._continuous_indexing_loop,
            name="ContinuousIndexing",
            daemon=True
        )
        self._continuous_thread.start()
        logger.info("[IndexingService] Continuous indexing thread started")
    
    def _continuous_indexing_loop(self):
        """
        持續索引循環（在獨立線程中運行）
        """
        logger.info("[IndexingService] Entering continuous indexing loop...")
        
        while not self._stop_continuous.is_set():
            try:
                # 執行一輪索引
                self._run_indexing()
                
                # 等待下一輪（可被中斷）
                logger.info(f"[IndexingService] Waiting {self._continuous_interval}s before next round...")
                if self._stop_continuous.wait(timeout=self._continuous_interval):
                    break  # 收到停止信號
                    
            except Exception as e:
                logger.error(f"[IndexingService] Continuous indexing error: {e}")
                # 出錯後等待一段時間再重試
                if self._stop_continuous.wait(timeout=60):
                    break
        
        logger.info("[IndexingService] Continuous indexing loop stopped")
    
    def stop_continuous_indexing(self):
        """
        停止持續運行模式
        """
        if self._continuous_thread and self._continuous_thread.is_alive():
            logger.info("[IndexingService] Stopping continuous indexing...")
            self._stop_continuous.set()
            self._continuous_thread.join(timeout=10)
            logger.info("[IndexingService] Continuous indexing stopped")
    
    def force_index(self) -> Dict[str, Any]:
        """
        強制執行索引（手動觸發）
        
        Returns:
            索引統計
        """
        logger.info("[IndexingService] Force indexing...")
        self._run_indexing()
        return self._index_manager.stats if self._index_manager else {}
    
    def get_stats(self) -> Dict[str, Any]:
        """
        獲取服務統計
        
        Returns:
            統計資訊
        """
        stats = {
            'last_index_time': self._last_index_time,
            'total_indexed': self._total_indexed,
            'round_count': self._round_count,
            'continuous_mode': self._continuous_mode,
            'continuous_running': self._continuous_thread.is_alive() if self._continuous_thread else False,
        }
        
        if self._index_manager:
            stats['manager'] = self._index_manager.stats
        
        if self.youtube_api:
            stats['api_quota'] = self.youtube_api.get_quota_status()
        
        return stats
    
    def set_continuous_mode(self, enabled: bool):
        """
        設置持續運行模式
        
        Args:
            enabled: 是否啟用
        """
        self._continuous_mode = enabled
        
        if enabled:
            self._start_continuous_indexing()
        else:
            self.stop_continuous_indexing()
        
        logger.info(f"[IndexingService] Continuous mode: {'enabled' if enabled else 'disabled'}")

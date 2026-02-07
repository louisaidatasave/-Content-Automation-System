"""
[SPEC 06] Index Manager - 順序索引管理器
管理多個頻道的順序索引（即時寫入模式）
（純 DB 模式：channels 從資料庫讀取）
"""

import logging
from pathlib import Path
from typing import Dict, Any, List, Optional, TYPE_CHECKING
from datetime import datetime

from .worker import IndexWorker
from core.event_bus import event_bus, EventType

if TYPE_CHECKING:
    from ..subscription.youtube_api import YouTubeAPIClient

logger = logging.getLogger(__name__)


class IndexManager:
    """順序索引管理器（即時寫入模式）"""
    
    def __init__(self, config: Dict[str, Any], database, youtube_api: Optional['YouTubeAPIClient'] = None):
        """
        初始化索引管理器
        
        Args:
            config: 配置字典
            database: 資料庫實例
            youtube_api: YouTube API 客戶端（可選，用於三階段策略）
        """
        self.config = config
        self.db = database
        self.youtube_api = youtube_api
        
        # 配置目錄路徑
        self._config_dir = Path(config.get('paths', {}).get('config_dir', './config'))
        
        self.channels: List[Dict[str, Any]] = []
        
        # 共享 Worker 實例（保持延遲狀態）
        self._worker: Optional[IndexWorker] = None
        
        self.stats = {
            'total_channels': 0,
            'indexed_channels': 0,
            'total_videos': 0,
            'new_videos': 0,
            'filtered_videos': 0,
            'source_stats': {'rss': 0, 'api': 0, 'ytdlp': 0},
        }
    
    def load_channels_from_config(self) -> None:
        """從資料庫載入頻道列表（純 DB 模式）"""
        logger.info("[IndexManager] Loading channels from database...")
        
        self.channels = []
        
        if not self.db:
            logger.warning("[IndexManager] No database connection")
            return
        
        try:
            rows = self.db.fetchall("""
                SELECT channel_id, name, category, priority, max_videos
                FROM channels
                WHERE enabled = 1
                ORDER BY priority DESC
            """)
            
            for row in rows:
                self.channels.append({
                    'channel_id': row['channel_id'],
                    'name': row['name'],
                    'category': row['category'] or '未分類',
                    'priority': row['priority'] or 50,
                    'max_videos': row.get('max_videos') or 50,
                })
            
            self.stats['total_channels'] = len(self.channels)
            logger.info(f"[IndexManager] ✓ Loaded {len(self.channels)} channels from database")
            
        except Exception as e:
            logger.error(f"[IndexManager] Failed to load channels from DB: {e}")
    
    def start_sequential_indexing(self) -> Dict[str, Any]:
        """
        啟動順序索引（即時寫入模式）
        
        流程：
        1. 順序處理每個頻道（帶延遲控制）
        2. 每個頻道完成後即時寫入 DB
        3. 更新統計
        
        Returns:
            索引統計結果
        """
        if not self.channels:
            self.load_channels_from_config()
        
        if not self.channels:
            logger.warning("[IndexManager] No channels to index")
            return self.stats
        
        logger.info(f"[IndexManager] Starting sequential indexing for {len(self.channels)} channels...")
        event_bus.publish(EventType.INDEX_STARTED, {'total_channels': len(self.channels)})
        
        # 重置統計
        self.stats['indexed_channels'] = 0
        self.stats['total_videos'] = 0
        self.stats['new_videos'] = 0
        self.stats['filtered_videos'] = 0
        self.stats['source_stats'] = {'rss': 0, 'api': 0, 'ytdlp': 0}
        
        # 按優先順序排序
        sorted_channels = sorted(
            self.channels,
            key=lambda x: x['priority'],
            reverse=True
        )
        
        # 順序處理每個頻道（Worker 內部會即時寫入 DB）
        for channel in sorted_channels:
            try:
                # Worker.index_channel() 現在會即時寫入 DB
                worker = self._get_worker()
                result = worker.index_channel(channel)
                
                # 更新統計
                self.stats['indexed_channels'] += 1
                self.stats['total_videos'] += result.get('total_videos', 0)
                self.stats['new_videos'] += result.get('new_videos', 0)
                self.stats['filtered_videos'] += result.get('filtered_videos', 0)
                
                # 統計來源
                source = result.get('source')
                if source and source in self.stats['source_stats']:
                    self.stats['source_stats'][source] += 1
                
                logger.info(
                    f"[IndexManager] {channel['name']}: "
                    f"indexed {result.get('new_videos', 0)} new videos (source: {source})"
                )
                
                # 更新頻道資訊
                self._update_channel_in_db(channel, result)
                
                event_bus.publish(EventType.INDEX_CHANNEL_COMPLETED, {
                    'channel_id': channel['channel_id'],
                    'channel_name': channel['name'],
                    'new_videos': result.get('new_videos', 0)
                })
                
            except Exception as e:
                logger.error(f"[IndexManager] Index failed {channel['name']}: {e}")
        
        self.log_indexing_stats()
        event_bus.publish(EventType.INDEX_COMPLETED, self.stats)
        
        return self.stats
    
    # 保留舊方法名稱作為別名（向後兼容）
    def start_parallel_indexing(self) -> Dict[str, Any]:
        """向後兼容：調用順序索引"""
        return self.start_sequential_indexing()
    
    def _get_worker(self) -> IndexWorker:
        """
        獲取共享的 Worker 實例（保持延遲狀態）
        
        Returns:
            IndexWorker 實例
        """
        if self._worker is None:
            self._worker = IndexWorker(self.config, self.db, self.youtube_api)
        return self._worker
    
    def index_channel(self, channel: Dict[str, Any]) -> Dict[str, Any]:
        """
        索引單一頻道（向後兼容方法）
        
        Args:
            channel: 頻道配置
            
        Returns:
            索引結果
        """
        worker = self._get_worker()
        result = worker.index_channel(channel)
        self._update_channel_in_db(channel, result)
        return result
    
    def _update_channel_in_db(self, channel: Dict[str, Any], result: Dict[str, Any]) -> None:
        """
        更新資料庫中的頻道信息（使用事務確保原子性）
        
        Args:
            channel: 頻道配置
            result: 索引結果
        """
        try:
            with self.db.transaction():
                # 檢查頻道是否存在
                existing = self.db.fetchone(
                    "SELECT channel_id FROM channels WHERE channel_id = ?",
                    (channel['channel_id'],)
                )
                
                if existing:
                    # 更新
                    self.db.execute(
                        """UPDATE channels 
                           SET name = ?, category = ?, priority = ?, 
                               last_indexed = ?, updated_at = CURRENT_TIMESTAMP
                           WHERE channel_id = ?""",
                        (channel['name'], channel['category'], channel['priority'],
                         datetime.now().isoformat(), channel['channel_id'])
                    )
                else:
                    # 插入
                    self.db.execute(
                        """INSERT INTO channels 
                           (channel_id, name, category, priority, last_indexed)
                           VALUES (?, ?, ?, ?, ?)""",
                        (channel['channel_id'], channel['name'], channel['category'],
                         channel['priority'], datetime.now().isoformat())
                    )
            
        except Exception as e:
            logger.error(f"[IndexManager] Failed to update channel info: {e}")
    
    def log_indexing_stats(self) -> None:
        """輸出索引統計"""
        logger.info("=" * 60)
        logger.info("[IndexManager] Stats")
        logger.info(f"  Total channels: {self.stats['total_channels']}")
        logger.info(f"  Indexed: {self.stats['indexed_channels']}")
        logger.info(f"  New videos: {self.stats['new_videos']}")
        logger.info(f"  Filtered videos: {self.stats['filtered_videos']}")
        logger.info("=" * 60)

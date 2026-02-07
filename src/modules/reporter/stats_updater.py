"""
[SPEC 10] Stats Updater - statsdatabaseupdating器
updatingstatsdatabase
"""

import logging
from typing import Dict, Any
from datetime import datetime

logger = logging.getLogger(__name__)


class StatsUpdater:
    """statsupdating器"""
    
    def __init__(self, config: Dict[str, Any], database):
        """
        Initializingstatsupdating器
        
        Args:
            config: config字典
            database: database實例
        """
        self.config = config
        self.db = database
    
    def update_all_stats(self) -> None:
        """updating所有stats"""
        logger.info("[Stats] Updating stats...")
        
        self.update_daily_stats()
        self.update_channel_stats()
        
        logger.info("[Stats] ✓ statsUpdated")
    
    def update_daily_stats(self) -> None:
        """updating每日stats"""
        today = datetime.now().strftime('%Y-%m-%d')
        
        # stats今日download
        stats = self.db.fetchone(
            """SELECT 
                COUNT(*) as downloads,
                COALESCE(SUM(file_size), 0) as total_size,
                COALESCE(AVG(download_speed), 0) as avg_speed
               FROM download_queue
               WHERE DATE(completed_at) = ?
               AND status = 'completed'""",
            (today,)
        )
        
        if stats:
            # 插入或updating
            with self.db.transaction():
                self.db.execute(
                    """INSERT OR REPLACE INTO stats 
                       (date, downloads, total_size, avg_speed)
                       VALUES (?, ?, ?, ?)""",
                    (today, stats['downloads'], stats['total_size'], stats['avg_speed'])
                )
            
            logger.debug(f"[Stats] Daily stats updated: {stats['downloads']} downloads")
    
    def update_channel_stats(self) -> None:
        """updatingchannelstats"""
        channels = self.db.fetchall(
            """SELECT va.channel_id,
                      COUNT(*) as total_videos,
                      COALESCE(SUM(dq.file_size), 0) as total_size,
                      MAX(dq.completed_at) as last_download
               FROM download_queue dq
               JOIN video_archive va ON dq.video_id = va.video_id
               WHERE dq.status = 'completed'
               GROUP BY va.channel_id"""
        )
        
        with self.db.transaction():
            for channel in channels:
                self.db.execute(
                    """UPDATE channels
                       SET total_videos = ?,
                           total_size = ?,
                           updated_at = CURRENT_TIMESTAMP
                       WHERE channel_id = ?""",
                    (channel['total_videos'], channel['total_size'], channel['channel_id'])
                )
        
        logger.debug(f"[Stats] Channel stats updated: {len(channels)} channels")

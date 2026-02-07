"""
[SPEC 06] Priority Calculator - 優先順序計算器
計算影片的下載優先順序
"""

import logging
from typing import Dict, Any
from datetime import datetime

logger = logging.getLogger(__name__)


class PriorityCalculator:
    """優先順序計算器"""
    
    def __init__(self, config: Dict[str, Any]):
        """
        初始化優先順序計算器
        
        Args:
            config: 配置字典
        """
        self.config = config
    
    def calculate(self, video: Dict[str, Any], channel: Dict[str, Any]) -> int:
        """
        計算優先順序
        
        公式：基礎優先順序 + 時間加成 + 熱度加成 + 類型調整
        
        Args:
            video: 影片信息
            channel: 頻道配置
            
        Returns:
            優先順序（0-100）
        """
        # 基礎優先順序（來自頻道配置）
        base_priority = channel.get('priority', 50)
        
        # 時間加成（越新越高）
        time_bonus = self._calculate_time_bonus(video)
        
        # 熱度加成（觀看數）
        popularity_bonus = self._calculate_popularity_bonus(video)
        
        # 類型調整
        type_adjustment = self._calculate_type_adjustment(video)
        
        # 計算最終優先順序
        priority = base_priority + time_bonus + popularity_bonus + type_adjustment
        
        # 限制在 0-100 範圍內
        priority = max(0, min(100, priority))
        
        logger.debug(
            f"[Priority] {video.get('title', '')[:30]}: "
            f"base={base_priority}, time={time_bonus}, "
            f"popularity={popularity_bonus}, type={type_adjustment}, "
            f"final={priority}"
        )
        
        return int(priority)
    
    def _calculate_time_bonus(self, video: Dict[str, Any]) -> int:
        """
        計算時間加成
        
        Args:
            video: 影片信息
            
        Returns:
            時間加成（0-10）
        """
        upload_date = video.get('upload_date')
        if not upload_date:
            return 0
        
        try:
            # 解析日期
            if isinstance(upload_date, str):
                upload_dt = datetime.strptime(upload_date, '%Y%m%d')
            else:
                upload_dt = upload_date
            
            # 計算天數差
            days_old = (datetime.now() - upload_dt).days
            
            # 越新加成越高
            if days_old <= 1:
                return 10
            elif days_old <= 3:
                return 7
            elif days_old <= 7:
                return 5
            elif days_old <= 14:
                return 3
            elif days_old <= 30:
                return 1
            else:
                return 0
                
        except Exception as e:
            logger.debug(f"[Priority] Failed to parse date: {e}")
            return 0
    
    def _calculate_popularity_bonus(self, video: Dict[str, Any]) -> int:
        """
        計算熱度加成
        
        Args:
            video: 影片信息
            
        Returns:
            熱度加成（0-5）
        """
        # 安全取值：處理 None 和非數字類型
        view_count = video.get('view_count')
        view_count = int(view_count) if view_count is not None else 0
        
        if view_count >= 1000000:  # 100萬+
            return 5
        elif view_count >= 500000:  # 50萬+
            return 4
        elif view_count >= 100000:  # 10萬+
            return 3
        elif view_count >= 50000:   # 5萬+
            return 2
        elif view_count >= 10000:   # 1萬+
            return 1
        else:
            return 0
    
    def _calculate_type_adjustment(self, video: Dict[str, Any]) -> int:
        """
        計算類型調整
        
        Args:
            video: 影片信息
            
        Returns:
            類型調整（-5 到 +5）
        """
        live_status = video.get('live_status')
        
        # 正在直播/即將直播：大幅降低優先順序（通常會被過濾掉）
        if live_status in ['is_live', 'is_upcoming', 'post_live']:
            return -10
        
        # 直播存檔：稍微降低優先順序（通常較長）
        if live_status == 'was_live':
            return -2
        
        # Shorts 降低優先順序
        # 安全取值：處理 None 和非數字類型
        duration = video.get('duration')
        duration = int(duration) if duration is not None else 0
        if 0 < duration < 60:
            return -3
        
        return 0

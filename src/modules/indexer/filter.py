"""
[SPEC 06] Filter Engine - 過濾規則引擎
多層級過濾規則（全域→分類→頻道）
"""

import logging
import re
from typing import Dict, Any, Optional
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)


class FilterEngine:
    """過濾規則引擎"""
    
    def __init__(self, config: Dict[str, Any]):
        """
        初始化過濾引擎
        
        Args:
            config: 配置字典
        """
        self.config = config
        self.filters = config.get('filters', {})
    
    def check_video(self, video: Dict[str, Any], channel: Dict[str, Any]) -> bool:
        """
        檢查影片是否通過過濾
        
        Args:
            video: 影片信息
            channel: 頻道配置
            
        Returns:
            是否通過
        """
        # 合併多層級規則
        rules = self._merge_rules(channel)
        
        # 1. 時長過濾
        if not self._check_duration(video, rules):
            logger.debug(f"[Filter] Duration mismatch: {video.get('title', '')}")
            return False
        
        # 2. 觀看數過濾
        if not self._check_views(video, rules):
            logger.debug(f"[Filter] View count mismatch: {video.get('title', '')}")
            return False
        
        # 3. 標題過濾
        if not self._check_title(video, rules):
            logger.debug(f"[Filter] Title mismatch: {video.get('title', '')}")
            return False
        
        # 4. Shorts 過濾
        if not self._check_shorts(video, rules):
            logger.debug(f"[Filter] Shorts: {video.get('title', '')}")
            return False
        
        # 5. 直播過濾
        if not self._check_live(video, rules):
            logger.debug(f"[Filter] Live: {video.get('title', '')}")
            return False
        
        # 6. 發布時間過濾
        if not self._check_age(video, rules):
            logger.debug(f"[Filter] Age mismatch: {video.get('title', '')}")
            return False
        
        return True
    
    def _merge_rules(self, channel: Dict[str, Any]) -> Dict[str, Any]:
        """
        合併多層級規則
        優先級：頻道 > 分類 > 全域
        
        Args:
            channel: 頻道配置
            
        Returns:
            合併後的規則
        """
        # 從全域規則開始
        rules = self.filters.get('global', {}).copy()
        
        # 應用分類規則
        category_name = channel.get('category')
        if category_name:
            category_rules = self.filters.get('categories', {}).get(category_name, {})
            rules.update(category_rules)
        
        # 應用頻道規則
        channel_id = channel.get('channel_id')
        if channel_id:
            channel_rules = self.filters.get('channels', {}).get(channel_id, {})
            rules.update(channel_rules)
        
        return rules
    
    def _check_duration(self, video: Dict[str, Any], rules: Dict[str, Any]) -> bool:
        """檢查時長"""
        # 安全取值：處理 None 和非數字類型
        duration = video.get('duration')
        duration = int(duration) if duration is not None else 0
        
        min_duration = rules.get('min_duration')
        min_duration = int(min_duration) if min_duration is not None else 0
        
        max_duration = rules.get('max_duration')
        max_duration = int(max_duration) if max_duration is not None else 0
        
        # 如果 min_duration 和 max_duration 都是 0，表示不限制
        if min_duration == 0 and max_duration == 0:
            return True
        
        # 如果 duration 未知（0），通過檢查
        if duration == 0:
            return True
        
        # 如果只設定 min_duration
        if max_duration == 0:
            return duration >= min_duration
        
        return min_duration <= duration <= max_duration
    
    def _check_views(self, video: Dict[str, Any], rules: Dict[str, Any]) -> bool:
        """檢查觀看數"""
        # 安全取值：處理 None 和非數字類型
        view_count = video.get('view_count')
        view_count = int(view_count) if view_count is not None else 0
        
        min_views = rules.get('min_views')
        min_views = int(min_views) if min_views is not None else 0
        
        return view_count >= min_views
    
    def _check_title(self, video: Dict[str, Any], rules: Dict[str, Any]) -> bool:
        """檢查標題"""
        title = video.get('title', '').lower()
        
        # 排除關鍵字
        exclude = rules.get('title_exclude', [])
        for keyword in exclude:
            if keyword.lower() in title:
                return False
        
        # 包含關鍵字
        include = rules.get('title_include', [])
        if include:
            for keyword in include:
                if keyword.lower() in title:
                    return True
            return False
        
        return True
    
    def _check_shorts(self, video: Dict[str, Any], rules: Dict[str, Any]) -> bool:
        """檢查是否為 Shorts"""
        exclude_shorts = rules.get('exclude_shorts', False)
        
        if not exclude_shorts:
            return True
        
        # 判斷是否為 Shorts（時長 < 60 秒）
        # 安全取值：處理 None 和非數字類型
        duration = video.get('duration')
        duration = int(duration) if duration is not None else 0
        is_shorts = duration > 0 and duration < 60
        
        return not is_shorts
    
    def _check_live(self, video: Dict[str, Any], rules: Dict[str, Any]) -> bool:
        """
        檢查直播狀態是否可下載
        
        YouTube live_status 值：
        - is_live: 正在直播中 → 不可下載
        - is_upcoming: 預定直播 → 不可下載
        - post_live: 直播剛結束，處理中 → 不可下載
        - was_live: 已結束的直播存檔 → 可下載
        - not_live: 普通影片 → 可下載
        - None: 未知 → 可下載
        """
        live_status = video.get('live_status')
        
        # 不可下載的狀態（正在直播、即將直播、處理中）
        if live_status in ['is_live', 'is_upcoming', 'post_live']:
            logger.debug(f"[Filter] Skipping live/upcoming: {video.get('title', '')} (status: {live_status})")
            return False
        
        # 可下載的狀態：was_live（直播存檔）、not_live（普通影片）、None（未知）
        return True
    
    def _check_age(self, video: Dict[str, Any], rules: Dict[str, Any]) -> bool:
        """檢查發布時間"""
        max_age_days = rules.get('max_age_days')
        
        if not max_age_days:
            return True
        
        upload_date = video.get('upload_date')
        if not upload_date:
            return True
        
        try:
            # 解析日期
            if isinstance(upload_date, str):
                upload_dt = datetime.fromisoformat(upload_date.replace('Z', '+00:00'))
            else:
                upload_dt = upload_date
            
            # 計算天數差
            age = (datetime.now() - upload_dt).days
            
            return age <= max_age_days
            
        except Exception as e:
            logger.debug(f"[Filter] Failed to parse date: {e}")
            return True

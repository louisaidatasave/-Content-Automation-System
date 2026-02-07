"""
[SPEC 06] Metadata Parser - 影片元數據解析器
解析 yt-dlp 輸出的影片元數據
"""

import logging
from typing import Dict, Any, Optional

logger = logging.getLogger(__name__)


class MetadataParser:
    """元數據解析器"""
    
    def parse_ytdlp_output(self, data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        解析 yt-dlp 輸出
        
        Args:
            data: yt-dlp JSON 輸出
            
        Returns:
            標準化的影片信息
        """
        try:
            # 安全取值：處理 None 值
            duration = data.get('duration')
            duration = int(duration) if duration is not None else 0
            view_count = data.get('view_count')
            view_count = int(view_count) if view_count is not None else 0
            like_count = data.get('like_count')
            like_count = int(like_count) if like_count is not None else 0
            
            video = {
                'video_id': data.get('id', '') or '',
                'channel_id': data.get('channel_id', '') or '',
                'title': data.get('title', '') or '',
                'description': data.get('description', '') or '',
                'duration': duration,
                'upload_date': data.get('upload_date', '') or '',
                'view_count': view_count,
                'like_count': like_count,
                'thumbnail_url': data.get('thumbnail', '') or '',
                'is_live': data.get('is_live', False) or False,
                'live_status': data.get('live_status'),  # 完整直播狀態：is_live/was_live/is_upcoming/post_live/not_live
            }
            
            return video
            
        except Exception as e:
            logger.error(f"[Metadata] Parse failed: {e}")
            return None

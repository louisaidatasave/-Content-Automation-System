"""
[3] Watch Folder - Link Parser
解析和驗證 YouTube 連結
"""

import logging
import re
from typing import Optional, List, Dict, Any
from urllib.parse import urlparse, parse_qs

logger = logging.getLogger(__name__)


class LinkParser:
    """YouTube 連結解析器"""
    
    # YouTube 影片 URL 正則表達式
    VIDEO_PATTERNS = [
        # 標準 watch URL: youtube.com/watch?v=xxx
        r'(?:https?://)?(?:www\.)?youtube\.com/watch\?v=([a-zA-Z0-9_-]{11})',
        # 短網址: youtu.be/xxx
        r'(?:https?://)?(?:www\.)?youtu\.be/([a-zA-Z0-9_-]{11})',
        # 嵌入式: youtube.com/embed/xxx
        r'(?:https?://)?(?:www\.)?youtube\.com/embed/([a-zA-Z0-9_-]{11})',
        # 舊版: youtube.com/v/xxx
        r'(?:https?://)?(?:www\.)?youtube\.com/v/([a-zA-Z0-9_-]{11})',
    ]
    
    # YouTube Shorts URL 正則表達式
    SHORTS_PATTERNS = [
        # Shorts: youtube.com/shorts/xxx
        r'(?:https?://)?(?:www\.)?youtube\.com/shorts/([a-zA-Z0-9_-]{11})',
    ]
    
    # YouTube 播放清單 URL 正則表達式
    PLAYLIST_PATTERNS = [
        # 播放清單: youtube.com/playlist?list=xxx
        r'(?:https?://)?(?:www\.)?youtube\.com/playlist\?list=([a-zA-Z0-9_-]+)',
    ]
    
    # YouTube 頻道 URL 正則表達式（4 種格式）
    CHANNEL_PATTERNS = [
        # Handle URL: youtube.com/@handle
        r'(?:https?://)?(?:www\.)?youtube\.com/@([a-zA-Z0-9_-]+)',
        # Custom URL: youtube.com/c/channelname
        r'(?:https?://)?(?:www\.)?youtube\.com/c/([a-zA-Z0-9_-]+)',
        # Channel ID: youtube.com/channel/UCxxxxxx
        r'(?:https?://)?(?:www\.)?youtube\.com/channel/([a-zA-Z0-9_-]+)',
        # User URL: youtube.com/user/username
        r'(?:https?://)?(?:www\.)?youtube\.com/user/([a-zA-Z0-9_-]+)',
    ]
    
    def __init__(self):
        """初始化連結解析器"""
        self.video_regex = [re.compile(pattern) for pattern in self.VIDEO_PATTERNS]
        self.shorts_regex = [re.compile(pattern) for pattern in self.SHORTS_PATTERNS]
        self.playlist_regex = [re.compile(pattern) for pattern in self.PLAYLIST_PATTERNS]
        self.channel_regex = [re.compile(pattern) for pattern in self.CHANNEL_PATTERNS]
    
    def parse_youtube_url(self, url: str) -> Optional[Dict[str, str]]:
        """
        解析 YouTube URL
        
        Args:
            url: YouTube URL
            
        Returns:
            解析結果字典 {'type': 'video'|'shorts'|'playlist'|'channel', 'id': '...'}
            解析失敗返回 None
        """
        url = url.strip()
        
        # 1. 嘗試解析影片連結
        video_id = self.extract_video_id(url)
        if video_id:
            return {'type': 'video', 'id': video_id}
        
        # 2. 嘗試解析 Shorts 連結
        shorts_id = self.extract_shorts_id(url)
        if shorts_id:
            return {'type': 'shorts', 'id': shorts_id}
        
        # 3. 嘗試解析播放清單連結
        playlist_id = self.extract_playlist_id(url)
        if playlist_id:
            return {'type': 'playlist', 'id': playlist_id}
        
        # 4. 嘗試解析頻道連結
        channel_id = self.extract_channel_id(url)
        if channel_id:
            return {'type': 'channel', 'id': channel_id}
        
        return None
    
    def extract_video_id(self, url: str) -> Optional[str]:
        """
        提取影片 ID
        
        Args:
            url: YouTube URL
            
        Returns:
            影片 ID 或 None
        """
        for regex in self.video_regex:
            match = regex.search(url)
            if match:
                video_id = match.group(1)
                logger.debug(f"[LinkParser] Extracted video ID: {video_id}")
                return video_id
        return None
    
    def extract_shorts_id(self, url: str) -> Optional[str]:
        """
        提取 Shorts ID
        
        Args:
            url: YouTube URL
            
        Returns:
            Shorts ID 或 None
        """
        for regex in self.shorts_regex:
            match = regex.search(url)
            if match:
                shorts_id = match.group(1)
                logger.debug(f"[LinkParser] Extracted shorts ID: {shorts_id}")
                return shorts_id
        return None
    
    def extract_playlist_id(self, url: str) -> Optional[str]:
        """
        提取播放清單 ID
        
        Args:
            url: YouTube URL
            
        Returns:
            播放清單 ID 或 None
        """
        for regex in self.playlist_regex:
            match = regex.search(url)
            if match:
                playlist_id = match.group(1)
                logger.debug(f"[LinkParser] Extracted playlist ID: {playlist_id}")
                return playlist_id
        return None
    
    def extract_channel_id(self, url: str) -> Optional[str]:
        """
        提取頻道 ID
        
        Args:
            url: YouTube URL
            
        Returns:
            頻道 ID 或 None
        """
        for regex in self.channel_regex:
            match = regex.search(url)
            if match:
                channel_id = match.group(1)
                logger.debug(f"[LinkParser] Extracted channel ID: {channel_id}")
                return channel_id
        return None
    
    def validate_url(self, url: str) -> bool:
        """
        驗證 URL 是否為有效的 YouTube 連結
        
        Args:
            url: URL 字串
            
        Returns:
            是否有效
        """
        result = self.parse_youtube_url(url)
        return result is not None
    
    def parse_file(self, file_path: str) -> List[Dict[str, Any]]:
        """
        解析檔案中的所有連結
        
        Args:
            file_path: 檔案路徑
            
        Returns:
            解析結果列表
        """
        results = []
        seen_ids = set()  # 用於去重
        
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                for line_num, line in enumerate(f, 1):
                    line = line.strip()
                    
                    # 跳過空行和註釋
                    if not line or line.startswith('#'):
                        continue
                    
                    # 解析連結
                    parsed = self.parse_youtube_url(line)
                    if parsed:
                        # 去重檢查
                        if parsed['id'] in seen_ids:
                            logger.debug(f"[LinkParser] Duplicate link skipped (line {line_num}): {parsed['id']}")
                            continue
                        
                        seen_ids.add(parsed['id'])
                        results.append({
                            'line': line_num,
                            'url': line,
                            'type': parsed['type'],
                            'id': parsed['id']
                        })
                    else:
                        logger.warning(f"[LinkParser] Invalid link (line {line_num}): {line}")
            
            logger.info(f"[LinkParser] Parsed {len(results)} valid links from file")
            return results
            
        except Exception as e:
            logger.error(f"[LinkParser] Failed to parse file {file_path}: {e}")
            return []

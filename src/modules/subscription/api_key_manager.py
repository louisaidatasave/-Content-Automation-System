"""
[SPEC 04] API Key Manager - API Key 輪替管理器
管理多個 YouTube Data API Keys，避免配額限制
"""

import logging
import json
from pathlib import Path
from typing import List, Optional

logger = logging.getLogger(__name__)


class APIKeyManager:
    """API Key 輪替管理器"""
    
    def __init__(self, config_file: str = "config/youtube_api_keys.json"):
        """
        初始化 API Key 管理器
        
        Args:
            config_file: API Keys 配置文件路徑
        """
        self.config_file = Path(config_file)
        self.api_keys: List[str] = []
        self.current_index: int = 0
        self.rotation_enabled: bool = True
        self.quota_limit: int = 10000
        
        self._load_config()
    
    def _load_config(self) -> None:
        """載入 API Keys 配置"""
        if not self.config_file.exists():
            logger.warning(f"[APIKey] Config file not found | path={self.config_file}")
            logger.warning("[APIKey] Will use OAuth authentication")
            return
        
        try:
            with open(self.config_file, 'r', encoding='utf-8') as f:
                config = json.load(f)
            
            self.api_keys = config.get('api_keys', [])
            self.current_index = config.get('current_index', 0)
            self.rotation_enabled = config.get('rotation_enabled', True)
            self.quota_limit = config.get('quota_limit_per_key', 10000)
            
            logger.info(f"[APIKey] ✓ Loaded {len(self.api_keys)} API keys")
            
        except Exception as e:
            logger.error(f"[APIKey] ✗ Load config failed | error={e}")
    
    def _save_config(self) -> None:
        """保存當前配置"""
        try:
            config = {
                'api_keys': self.api_keys,
                'current_index': self.current_index,
                'rotation_enabled': self.rotation_enabled,
                'quota_limit_per_key': self.quota_limit
            }
            
            with open(self.config_file, 'w', encoding='utf-8') as f:
                json.dump(config, f, indent=2)
            
        except Exception as e:
            logger.error(f"[APIKey] ✗ Save config failed | error={e}")
    
    def get_current_key(self) -> Optional[str]:
        """
        獲取當前 API Key
        
        Returns:
            當前 API Key，如果沒有則返回 None
        """
        if not self.api_keys:
            return None
        
        if self.current_index >= len(self.api_keys):
            self.current_index = 0
        
        return self.api_keys[self.current_index]
    
    def rotate_key(self) -> Optional[str]:
        """
        輪替到下一個 API Key
        
        Returns:
            下一個 API Key
        """
        if not self.api_keys or not self.rotation_enabled:
            return self.get_current_key()
        
        self.current_index = (self.current_index + 1) % len(self.api_keys)
        self._save_config()
        
        new_key = self.get_current_key()
        logger.info(f"[APIKey] Rotated to key #{self.current_index + 1}")
        
        return new_key
    
    def mark_key_exhausted(self) -> Optional[str]:
        """
        標記當前 Key 配額耗盡，自動輪替
        
        Returns:
            下一個可用的 API Key
        """
        logger.warning(f"[APIKey] Key #{self.current_index + 1} quota exhausted, rotating")
        return self.rotate_key()
    
    def has_keys(self) -> bool:
        """
        檢查是否有可用的 API Keys
        
        Returns:
            是否有 API Keys
        """
        return len(self.api_keys) > 0
    
    def get_key_count(self) -> int:
        """
        獲取 API Keys 數量
        
        Returns:
            API Keys 數量
        """
        return len(self.api_keys)
    
    def get_status(self) -> dict:
        """
        獲取管理器狀態
        
        Returns:
            狀態字典
        """
        return {
            'total_keys': len(self.api_keys),
            'current_index': self.current_index,
            'rotation_enabled': self.rotation_enabled,
            'quota_limit': self.quota_limit,
            'has_keys': self.has_keys()
        }

"""
[SPEC 07] Config Loader - 配置載入器
載入並整合 channels 和 presets 配置供 TaskBuilder 使用
（純 DB 模式：channels 從資料庫讀取）
"""

import logging
from pathlib import Path
from typing import Dict, Any, Optional, TYPE_CHECKING
import yaml

if TYPE_CHECKING:
    from core.database import Database

logger = logging.getLogger(__name__)


class ConfigLoader:
    """配置載入器"""
    
    def __init__(self, config_dir: str = './config', db: 'Database' = None):
        self.config_dir = Path(config_dir)
        self.db = db
        self._channels_config: Optional[Dict[str, Any]] = None
        self._presets_config: Optional[Dict[str, Any]] = None
        self._config_cache: Dict[str, Any] = {}
    
    def load_channels_config(self, force_reload: bool = False) -> Dict[str, Any]:
        """從資料庫載入 channels 配置"""
        if self._channels_config and not force_reload:
            return self._channels_config
        
        if not self.db:
            logger.warning("[ConfigLoader] No database connection for channels config")
            return {}
        
        try:
            channels = self.db.fetchall("""
                SELECT channel_id, name, category, priority, enabled,
                       preset, max_videos
                FROM channels
                ORDER BY category, priority DESC
            """)
            
            if not channels:
                logger.warning("[ConfigLoader] No channels found in database")
                return {}
            
            # 轉換為 categories 格式
            categories_map: Dict[str, Dict] = {}
            for ch in channels:
                cat_name = ch['category'] or '未分類'
                if cat_name not in categories_map:
                    categories_map[cat_name] = {
                        'name': cat_name,
                        'enabled': True,
                        'channels': []
                    }
                
                categories_map[cat_name]['channels'].append({
                    'channel_id': ch['channel_id'],
                    'name': ch['name'],
                    'priority': ch['priority'] or 50,
                    'enabled': bool(ch['enabled']),
                    'preset': ch.get('preset'),
                    'max_videos': ch.get('max_videos') or 50,
                })
            
            self._channels_config = {'categories': list(categories_map.values())}
            logger.info(f"[ConfigLoader] ✓ Loaded {len(channels)} channels from database")
            return self._channels_config
            
        except Exception as e:
            logger.error(f"[ConfigLoader] Failed to load channels from DB: {e}")
            return {}
    
    def load_presets_config(self, force_reload: bool = False) -> Dict[str, Any]:
        """載入 presets 配置"""
        if self._presets_config and not force_reload:
            return self._presets_config
        
        presets_file = self.config_dir / 'presets.yaml'
        if not presets_file.exists():
            logger.warning(f"[ConfigLoader] Presets file not found: {presets_file}")
            return {}
        
        logger.info(f"[ConfigLoader] Loading presets config: {presets_file}")
        
        try:
            with open(presets_file, 'r', encoding='utf-8') as f:
                self._presets_config = yaml.safe_load(f) or {}
            return self._presets_config
        except Exception as e:
            logger.error(f"[ConfigLoader] Failed to load presets config: {e}")
            return {}
    
    def get_channel_info(self, channel_id: str) -> Optional[Dict[str, Any]]:
        """取得頻道資訊"""
        channels_config = self.load_channels_config()
        categories = channels_config.get('categories', [])
        
        for category in categories:
            for channel in category.get('channels', []):
                if channel.get('channel_id') == channel_id:
                    return {
                        'channel': channel,
                        'category': category,
                        'category_name': category.get('name', '未分類')
                    }
        return None
    
    def get_preset(self, preset_name: str) -> Dict[str, Any]:
        """取得 preset 配置"""
        presets_config = self.load_presets_config()
        presets = presets_config.get('presets', {})
        return presets.get(preset_name, {})
    
    def get_category_preset(self, category_name: str) -> str:
        """取得分類對應的 preset 名稱"""
        presets_config = self.load_presets_config()
        category_presets = presets_config.get('category_presets', {})
        return category_presets.get(category_name, 'tv_show')
    
    def reload_all(self) -> None:
        """重新載入所有配置"""
        self._channels_config = None
        self._presets_config = None
        self.load_channels_config(force_reload=True)
        self.load_presets_config(force_reload=True)
        logger.info("[ConfigLoader] All configs reloaded")

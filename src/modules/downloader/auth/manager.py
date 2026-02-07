"""
Auth Manager - 統一管理 Cookies 和 PO Token

功能：
- 從瀏覽器讀取 cookies（--cookies-from-browser）
- 載入 PO Token 插件（--plugin-dirs）
- 設定 Node.js 環境變數
- 判斷是否應該用 auth 重試
"""

import os
import logging
from typing import Dict, Any, List
from pathlib import Path

logger = logging.getLogger(__name__)


class AuthManager:
    """Auth 策略管理器"""
    
    # 觸發 auth 重試的錯誤關鍵字
    AUTH_ERROR_KEYWORDS = [
        "sign in to confirm you're not a bot",
        "age-restricted",
        "login required",
        "cookies",
        "please sign in",
        "confirm your age",
    ]
    
    # 類變數：追蹤是否已輸出過初始化日誌（避免重複輸出）
    _init_logged = False
    
    def __init__(self, config: Dict[str, Any]):
        """
        初始化 Auth Manager
        
        Args:
            config: 全域配置字典
        """
        self.config = config
        self.cookies_config = config.get('cookies', {})
        self.enabled = self.cookies_config.get('enabled', True)
        
        # 設定 Node.js 環境變數（PO Token 插件需要）
        self._setup_node_path()
        
        # 首次初始化時輸出配置狀態（只輸出一次）
        if not AuthManager._init_logged and self.enabled:
            self._log_init_status()
            AuthManager._init_logged = True
    
    def _log_init_status(self) -> None:
        """輸出初始化狀態（只在首次初始化時呼叫）"""
        browser = self.cookies_config.get('browser')
        plugin_dir = self.cookies_config.get('plugin_dir', './tools/plugins')
        plugin_path = Path(plugin_dir).resolve()
        
        if browser:
            logger.info(f"[AuthManager] Cookies source: {browser}")
        else:
            logger.warning("[AuthManager] No browser configured for cookies")
        
        if plugin_path.exists() and any(plugin_path.iterdir()):
            logger.info(f"[AuthManager] PO Token plugins: {plugin_path}")
        else:
            logger.warning(f"[AuthManager] No plugins found: {plugin_path}")
    
    def _setup_node_path(self) -> None:
        """設定 Node.js 路徑到環境變數"""
        node_path = self.cookies_config.get('node_path', './tools/bin/node.exe')
        node_path = Path(node_path).resolve()
        
        if node_path.exists():
            # 將 node.exe 所在目錄加入 PATH
            node_dir = str(node_path.parent)
            current_path = os.environ.get('PATH', '')
            
            if node_dir not in current_path:
                os.environ['PATH'] = f"{node_dir};{current_path}"
                logger.debug(f"[AuthManager] Added to PATH: {node_dir}")
        else:
            logger.warning(f"[AuthManager] Node.js not found: {node_path}")
    
    def get_auth_params(self) -> List[str]:
        """
        獲取 yt-dlp auth 相關參數
        
        Returns:
            命令行參數列表
        """
        if not self.enabled:
            return []
        
        params = []
        
        # 1. Cookies from browser
        browser = self.cookies_config.get('browser')
        if browser:
            params.extend(['--cookies-from-browser', browser])
            logger.debug(f"[AuthManager] Using cookies from: {browser}")
        
        # 2. Plugin directory (PO Token)
        plugin_dir = self.cookies_config.get('plugin_dir', './tools/plugins')
        plugin_path = Path(plugin_dir).resolve()
        
        if plugin_path.exists() and any(plugin_path.iterdir()):
            params.extend(['--plugin-dirs', str(plugin_path)])
            logger.debug(f"[AuthManager] Using plugins from: {plugin_path}")
        
        return params
    
    def should_retry_with_auth(self, error_message: str) -> bool:
        """
        判斷是否應該用 auth 重試
        
        Args:
            error_message: 錯誤訊息
            
        Returns:
            是否應該重試
        """
        if not self.enabled:
            return False
        
        if not self.cookies_config.get('retry_on_auth_error', True):
            return False
        
        error_lower = error_message.lower()
        return any(kw in error_lower for kw in self.AUTH_ERROR_KEYWORDS)
    
    def get_max_auth_retries(self) -> int:
        """獲取最大 auth 重試次數"""
        return self.cookies_config.get('max_auth_retries', 2)

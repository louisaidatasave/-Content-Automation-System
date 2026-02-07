"""
[SPEC 02] Environment Injector - 環境變數注入器
將代理設置注入到環境變數

區塊結構：
    A. 初始化 - 配置載入與端口設置
    B. 核心操作 - 注入/清理環境變數
    C. 查詢與工具 - 取得代理環境變數、狀態檢查
"""

import logging
import os
from typing import Dict, Any

logger = logging.getLogger(__name__)


class EnvInjector:
    """環境變數注入器"""

    # ============================================================
    # 區塊 A：初始化
    # ============================================================
    
    def __init__(self, config: Dict[str, Any]):
        """
        Initialize environment injector
        
        Args:
            config: Configuration dictionary
        """
        self.config = config
        # FIX: clash config is at top level after merge, not under network
        self.clash_config = config.get('clash', {})
        
        self.http_port = self.clash_config.get('proxy', {}).get('http_port', 7890)
        self.socks_port = self.clash_config.get('proxy', {}).get('socks_port', 7891)
        
        self._original_env: Dict[str, str] = {}

    # ============================================================
    # 區塊 B：核心操作
    # ============================================================
    
    def inject(self) -> None:
        """注入環境變數"""
        logger.info("[EnvInjector] Injecting proxy environment variables...")
        
        # 保存原始環境變數
        for key in ['HTTP_PROXY', 'HTTPS_PROXY', 'ALL_PROXY']:
            if key in os.environ:
                self._original_env[key] = os.environ[key]
        
        # 設置代理環境變數
        proxy_url = f"http://127.0.0.1:{self.http_port}"
        os.environ['HTTP_PROXY'] = proxy_url
        os.environ['HTTPS_PROXY'] = proxy_url
        os.environ['ALL_PROXY'] = f"socks5://127.0.0.1:{self.socks_port}"
        
        logger.info(f"[EnvInjector] HTTP_PROXY = {proxy_url}")
        logger.info(f"[EnvInjector] HTTPS_PROXY = {proxy_url}")
    
    def cleanup(self) -> None:
        """清理環境變數"""
        logger.info("[EnvInjector] Cleaning up proxy environment variables...")
        
        # 恢復原始環境變數
        for key, value in self._original_env.items():
            os.environ[key] = value
        
        # 刪除新增的環境變數
        for key in ['HTTP_PROXY', 'HTTPS_PROXY', 'ALL_PROXY']:
            if key not in self._original_env and key in os.environ:
                del os.environ[key]
        
        logger.info("[EnvInjector] Environment variables cleaned up")

    # ============================================================
    # 區塊 C：查詢與工具
    # ============================================================
    
    def get_proxy_env(self) -> Dict[str, str]:
        """
        獲取代理環境變數字典
        
        Returns:
            環境變數字典
        """
        return {
            'HTTP_PROXY': f'http://127.0.0.1:{self.http_port}',
            'HTTPS_PROXY': f'http://127.0.0.1:{self.http_port}',
            'ALL_PROXY': f'socks5://127.0.0.1:{self.socks_port}',
            'NO_PROXY': 'localhost,127.0.0.1,192.168.*,10.*,172.16.*',
        }
    
    def get_subprocess_env(self) -> Dict[str, str]:
        """
        獲取用於 subprocess 的環境變數（包含當前環境）
        
        Returns:
            完整的環境變數字典
        """
        env = os.environ.copy()
        env.update(self.get_proxy_env())
        return env
    
    def is_injected(self) -> bool:
        """
        檢查代理環境變數是否已注入
        
        Returns:
            是否已注入
        """
        expected_proxy = f'http://127.0.0.1:{self.http_port}'
        return os.environ.get('HTTP_PROXY') == expected_proxy

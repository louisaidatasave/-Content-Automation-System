"""
[3] WatchFolderService - Watch Folder 守護進程
監控 .watch 目錄，處理手動添加的 YouTube 連結

繼承 BaseService，與其他服務保持一致的架構模式

運行模式：獨立守護進程
- 設計理念：輸入層獨立運行
- 監控方式：watchdog + 備援掃描
- 故障隔離：監控失敗不影響其他服務
"""

import logging
from typing import Dict, Any, Optional

from core.base_service import BaseService
from .observer import WatchFolderObserver

logger = logging.getLogger(__name__)


class WatchFolderService(BaseService):
    """
    [3] Watch Folder 守護進程
    監控 .watch 目錄的檔案變更
    """
    
    def __init__(self, config: Dict[str, Any], database):
        """
        初始化 Watch Folder 服務
        
        Args:
            config: 配置字典
            database: 資料庫實例
        """
        super().__init__(config, name="WatchFolder")
        self.db = database
        self._observer: Optional[WatchFolderObserver] = None
    
    def _startup_check(self):
        """
        啟動時檢查（實現 BaseService 抽象方法）
        
        初始化 WatchFolderObserver 並執行首次掃描
        """
        logger.info("[WatchFolder] Startup check...")
        
        # 初始化 Observer
        self._observer = WatchFolderObserver(self.config, self.db)
        
        # 啟動監控
        self._observer.start()
        
        logger.info("[WatchFolder] ✓ Observer initialized and started")
    
    def _setup_schedules(self):
        """
        設置排程任務（實現 BaseService 抽象方法）
        
        WatchFolder 使用 watchdog 事件驅動，不需要額外排程
        備援掃描已在 Observer 內部處理
        """
        # WatchFolder 主要靠 watchdog 事件驅動
        # 備援掃描已在 WatchFolderObserver 內部實現
        logger.info("[WatchFolder] Using watchdog event-driven mode (no additional schedules)")
    
    def stop(self):
        """
        停止服務（覆寫 BaseService）
        """
        logger.info("[WatchFolder] Stopping...")
        
        # 停止 Observer
        if self._observer:
            self._observer.stop()
        
        # 調用父類 stop
        super().stop()
    
    @property
    def is_watching(self) -> bool:
        """是否正在監控"""
        return self._observer.is_running if self._observer else False

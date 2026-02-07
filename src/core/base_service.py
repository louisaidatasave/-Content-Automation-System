"""
BaseService - 基礎設施層服務基類
所有獨立守護進程都繼承此類

設計目的：
- 統一 start/stop 介面，實現模塊化
- main.py 依序啟動，各自獨立運作
- 故障隔離：各服務獨立運行，互不影響

繼承此基類的服務：
- [0.5] NetworkService - 網路服務層
- [1] SystemInitService - 系統初始化
- [2] SubscriptionSyncService - 訂閱同步
"""

from abc import ABC, abstractmethod
from apscheduler.schedulers.background import BackgroundScheduler
import threading
import logging

logger = logging.getLogger(__name__)


class BaseService(ABC):
    """
    基礎設施層服務基類
    所有獨立守護進程都繼承此類
    """
    
    def __init__(self, config: dict, name: str):
        """
        初始化服務
        
        Args:
            config: 配置字典
            name: 服務名稱（用於日誌顯示）
        """
        self.config = config
        self.name = name
        self.scheduler = BackgroundScheduler()
        self.shutdown_event = threading.Event()
        self._running = False
    
    @abstractmethod
    def _setup_schedules(self):
        """
        子類實現：設置排程任務
        
        在此方法中使用 self.scheduler.add_job() 添加定時任務
        """
        pass
    
    @abstractmethod
    def _startup_check(self):
        """
        子類實現：啟動時檢查
        
        在服務啟動時立即執行一次的檢查或同步操作
        """
        pass
    
    def start(self):
        """
        啟動服務
        
        執行順序：
        1. 啟動時檢查 (_startup_check)
        2. 設置排程任務 (_setup_schedules)
        3. 啟動排程器
        """
        if self._running:
            logger.warning(f"[{self.name}] Service already running")
            return
        
        logger.info(f"[{self.name}] Starting...")
        
        try:
            # 1. 啟動時檢查
            self._startup_check()
            
            # 2. 設置排程任務
            self._setup_schedules()
            
            # 3. 啟動排程器
            self.scheduler.start()
            self._running = True
            
            logger.info(f"[✓] [{self.name}] Started")
            
        except Exception as e:
            logger.error(f"[✗] [{self.name}] Start failed | error={e}")
            # 確保清理已啟動的資源，避免狀態不一致
            try:
                if self.scheduler.running:
                    self.scheduler.shutdown(wait=False)
            except Exception:
                pass  # 忽略清理時的錯誤
            raise
    
    def stop(self):
        """
        停止服務
        
        優雅關閉：
        1. 設置關閉事件
        2. 等待排程器完成當前任務
        3. 關閉排程器
        """
        if not self._running:
            return
        
        logger.info(f"[{self.name}] Stopping...")
        
        try:
            self.shutdown_event.set()
            self.scheduler.shutdown(wait=True)
            self._running = False
            logger.info(f"[✓] [{self.name}] Stopped")
            
        except Exception as e:
            logger.error(f"[✗] [{self.name}] Stop failed | error={e}")
    
    @property
    def is_running(self) -> bool:
        """服務是否正在運行"""
        return self._running
    
    def _log_next_run_times(self):
        """記錄所有排程任務的下次執行時間"""
        for job in self.scheduler.get_jobs():
            # APScheduler 4.x compatibility: use getattr for next_run_time
            next_run = getattr(job, 'next_run_time', None)
            if next_run is None:
                # Try alternative attribute names for different APScheduler versions
                next_run = getattr(job, 'next_fire_time', None)
            if next_run:
                logger.info(f"[Schedule] {job.name}: Next run at {next_run.strftime('%Y-%m-%d %H:%M:%S')}")
            else:
                logger.info(f"[Schedule] {job.name}: Scheduled")

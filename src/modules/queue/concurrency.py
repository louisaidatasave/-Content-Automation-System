"""
[SPEC 07] Concurrency Controller - 並發控制器
控制downloadtask的並發數量
"""

import logging
import threading
from typing import Dict, Any, Optional

logger = logging.getLogger(__name__)


class ConcurrencyController:
    """並發控制器"""
    
    def __init__(self, config: Dict[str, Any]):
        """
        Initializing並發控制器
        
        Args:
            config: config字典
        """
        self.config = config
        self.max_workers = config.get('download', {}).get('max_concurrent', 3)
        
        # 全域 Semaphore
        self.semaphore = threading.Semaphore(self.max_workers)
        
        # channel鎖（每channel最多 1 並linesdownload）
        self.channel_locks: Dict[str, threading.Lock] = {}
        self.channel_locks_lock = threading.Lock()
        
        # 活躍 worker 計數
        self.active_workers = 0
        self.active_workers_lock = threading.Lock()
    
    def acquire(self, channel_id: Optional[str] = None) -> bool:
        """
        獲取執lines權限
        
        Args:
            channel_id: channel ID（可選）
            
        Returns:
            是否獲取success
        """
        # 獲取全域 Semaphore
        self.semaphore.acquire()
        
        # channel鎖（每channel最多 1 並linesdownload）
        if channel_id:
            with self.channel_locks_lock:
                if channel_id not in self.channel_locks:
                    self.channel_locks[channel_id] = threading.Lock()
            
            self.channel_locks[channel_id].acquire()
        
        # 增加活躍 worker 計數
        with self.active_workers_lock:
            self.active_workers += 1
            logger.debug(
                f"[Concurrency] Acquired execution permission "
                f"(active: {self.active_workers}/{self.max_workers})"
            )
        
        return True
    
    def release(self, channel_id: Optional[str] = None) -> None:
        """
        釋放執lines權限
        
        Args:
            channel_id: channel ID（可選）
        """
        # 釋放channel鎖
        if channel_id and channel_id in self.channel_locks:
            self.channel_locks[channel_id].release()
        
        # 釋放全域 Semaphore
        self.semaphore.release()
        
        # 減少活躍 worker 計數
        with self.active_workers_lock:
            self.active_workers -= 1
            logger.debug(
                f"[Concurrency] Released execution permission "
                f"(active: {self.active_workers}/{self.max_workers})"
            )
    
    def adjust_workers(self, new_max: int) -> None:
        """
        動態adjustingconcurrency
        
        Args:
            new_max: new的最大concurrency
        """
        if new_max == self.max_workers:
            return
        
        logger.info(f"[Concurrency] adjustingconcurrency: {self.max_workers} -> {new_max}")
        
        # 創建new的 Semaphore
        old_semaphore = self.semaphore
        self.semaphore = threading.Semaphore(new_max)
        self.max_workers = new_max
        
        logger.info(f"[Concurrency] Concurrency adjusted to {new_max}")
    
    def get_active_count(self) -> int:
        """
        獲取活躍 worker 數量
        
        Returns:
            活躍數量
        """
        with self.active_workers_lock:
            return self.active_workers
    
    def get_available_slots(self) -> int:
        """
        獲取可用槽位數量
        
        Returns:
            可用槽位
        """
        return self.max_workers - self.get_active_count()

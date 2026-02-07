"""
[SPEC 11] Health Checker - healthychecking循環
定期checkingsystemhealthy狀態
"""

import logging
import threading
import time
from typing import Dict, Any

logger = logging.getLogger(__name__)


class HealthChecker:
    """healthychecking器"""
    
    def __init__(self, config: Dict[str, Any], resource_monitor):
        """
        Initializinghealthychecking器
        
        Args:
            config: config字典
            resource_monitor: 資源monitor實例
        """
        self.config = config
        self.resource_monitor = resource_monitor
        
        self.interval = config.get('scheduler', {}).get('health_check_interval', 30)
        
        self._running = False
        self._thread = None
    
    def start(self) -> None:
        """Startinghealthychecking"""
        if self._running:
            return
        
        self._running = True
        self._thread = threading.Thread(target=self._check_loop, daemon=True)
        self._thread.start()
        
        logger.info(f"[SchedulerHealth] ✓ Started (interval: {self.interval}s)")
    
    def stop(self) -> None:
        """Stoppinghealthychecking"""
        self._running = False
        if self._thread:
            self._thread.join(timeout=5)
        
        logger.info("[SchedulerHealth] ✓ Stopped")
    
    def _check_loop(self) -> None:
        """checking循環"""
        while self._running:
            try:
                self.check_health()
                time.sleep(self.interval)
            except Exception as e:
                logger.error(f"[SchedulerHealth] checkingfailed: {e}")
                time.sleep(60)
    
    def check_health(self) -> Dict[str, Any]:
        """
        執lineshealthychecking
        
        Returns:
            checking結果
        """
        results = self.resource_monitor.check_all()
        
        # records結果
        healthy = all(r.get('status') == 'ok' for r in results.values())
        
        if healthy:
            logger.debug("[SchedulerHealth] ✓ systemhealthy")
        else:
            logger.warning("[SchedulerHealth] ⚠️ systemerror")
        
        return results

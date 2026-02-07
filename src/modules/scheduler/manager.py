"""
[SPEC 11] Scheduler Manager - 排程manager
使用 APScheduler 管理定時task
"""

import logging
from typing import Dict, Any
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

logger = logging.getLogger(__name__)


class SchedulerManager:
    """排程manager"""
    
    def __init__(self, config: Dict[str, Any]):
        """
        Initializing排程manager
        
        Args:
            config: config字典
        """
        self.config = config
        self.scheduler_config = config.get('scheduler', {})
        
        self.scheduler = BackgroundScheduler()
        self._running = False
    
    def start_scheduler(self) -> None:
        """Startingscheduler"""
        if self._running:
            logger.warning("[Scheduler] scheduleralready running")
            return
        
        logger.info("[Scheduler] Startingscheduler...")
        
        # adding索引排程（每天凌晨 2:00）
        index_cron = self.scheduler_config.get('index_cron', '0 2 * * *')
        self.scheduler.add_job(
            self._index_job,
            CronTrigger.from_crontab(index_cron),
            id='index_job',
            name='video索引'
        )
        
        # adding VIP checking排程（每 5 s）
        vip_interval = self.scheduler_config.get('vip_check_interval', 5)
        self.scheduler.add_job(
            self._vip_check_job,
            IntervalTrigger(seconds=vip_interval),
            id='vip_check_job',
            name='VIP checking'
        )
        
        # Starting
        self.scheduler.start()
        self._running = True
        
        logger.info("[Scheduler] ✓ schedulerStarted")
    
    def stop_scheduler(self) -> None:
        """Stoppingscheduler"""
        if not self._running:
            return
        
        logger.info("[Scheduler] Stoppingscheduler...")
        self.scheduler.shutdown(wait=True)
        self._running = False
        
        logger.info("[Scheduler] ✓ schedulerStopped")
    
    def _index_job(self) -> None:
        """索引task"""
        logger.info("[Scheduler] Executing index task...")
        # TODO: 調用 IndexManager
    
    def _vip_check_job(self) -> None:
        """VIP checkingtask"""
        logger.debug("[Scheduler] checking VIP queue...")
        # TODO: 調用 VIPHandler

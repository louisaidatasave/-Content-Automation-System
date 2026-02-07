"""
[SPEC 10] Notifier - notificationsystem
使用 Apprise sending多channelsnotification
"""

import logging
from typing import Dict, Any, List

logger = logging.getLogger(__name__)


class Notifier:
    """notification器"""
    
    def __init__(self, config: Dict[str, Any]):
        """
        Initializingnotification器
        
        Args:
            config: config字典
        """
        self.config = config
        self.notification_config = config.get('notification', {})
        self.enabled = self.notification_config.get('enabled', False)
        
        self.apprise = None
        if self.enabled:
            try:
                import apprise
                self.apprise = apprise.Apprise()
                self._load_channels()
            except ImportError:
                logger.warning("[Notifier] Apprise not installed, notification feature disabled")
                self.enabled = False
    
    def _load_channels(self) -> None:
        """loadingnotificationchannels"""
        urls = self.notification_config.get('apprise_urls', [])
        
        for url in urls:
            self.apprise.add(url)
        
        logger.info(f"[Notifier] loaded {len(urls)} notificationchannels")
    
    def should_notify(self, trigger: str) -> bool:
        """
        判斷是否應該sendingnotification
        
        Args:
            trigger: 觸發器名稱
            
        Returns:
            是否sending
        """
        if not self.enabled:
            return False
        
        triggers = self.notification_config.get('triggers', {})
        return triggers.get(trigger, False)
    
    def notify_execution_completed(self, stats: Dict[str, Any]) -> None:
        """
        執linescompletednotification
        
        Args:
            stats: stats數據
        """
        if not self.should_notify('execution_completed'):
            return
        
        message = f"""
YTAUTO V2 執linescompleted

總task: {stats.get('total', 0)}
已completed: {stats.get('completed', 0)}
failed: {stats.get('failed', 0)}
        """.strip()
        
        self._send('執linescompleted', message)
    
    def notify_error(self, error: str) -> None:
        """
        錯誤notification
        
        Args:
            error: 錯誤消息
        """
        if not self.should_notify('error'):
            return
        
        self._send('錯誤', f"發生錯誤: {error}")
    
    def _send(self, title: str, message: str) -> None:
        """
        sendingnotification
        
        Args:
            title: 標題
            message: 消息
        """
        if not self.apprise:
            return
        
        try:
            self.apprise.notify(
                title=title,
                body=message
            )
            logger.info(f"[Notifier] ✓ sent: {title}")
        except Exception as e:
            logger.error(f"[Notifier] Send failed: {e}")

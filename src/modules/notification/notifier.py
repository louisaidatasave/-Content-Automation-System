"""
[SPEC 08.4] 通知模組
使用 Apprise 整合多平台通知：Discord、Telegram、Email 等

觸發條件：
- 下載完成
- 下載失敗
- VIP 任務完成
- 系統錯誤
"""

import logging
from typing import Dict, Any, List, Optional
from enum import Enum

logger = logging.getLogger(__name__)


class NotificationType(Enum):
    """通知類型"""
    DOWNLOAD_COMPLETE = "download_complete"
    DOWNLOAD_FAILED = "download_failed"
    VIP_COMPLETE = "vip_complete"
    BATCH_COMPLETE = "batch_complete"
    SYSTEM_ERROR = "system_error"


class Notifier:
    """通知管理器 - 整合 Apprise"""
    
    def __init__(self, config: Dict[str, Any]):
        """
        初始化通知器
        
        Args:
            config: 配置字典
        """
        self.config = config
        self.notify_config = config.get('notifications', {})
        self.enabled = self.notify_config.get('enabled', False)
        
        # Apprise 實例（延遲載入）
        self._apprise = None
        self._initialized = False
        
        # 通知設定
        self.notify_on = self.notify_config.get('notify_on', {
            'download_complete': False,
            'download_failed': True,
            'vip_complete': True,
            'batch_complete': True,
            'system_error': True
        })
        
        if self.enabled:
            self._init_apprise()
        
        logger.info(f"[Notifier] Initialized (enabled={self.enabled})")
    
    def _init_apprise(self) -> None:
        """初始化 Apprise"""
        try:
            import apprise
            self._apprise = apprise.Apprise()
            
            # 添加通知服務
            services = self.notify_config.get('services', [])
            for service_url in services:
                self._apprise.add(service_url)
                logger.debug(f"[Notifier] Added service: {service_url[:30]}...")
            
            self._initialized = True
            logger.info(f"[Notifier] Apprise initialized with {len(services)} services")
            
        except ImportError:
            logger.warning("[Notifier] Apprise not installed. Run: pip install apprise")
            self.enabled = False
        except Exception as e:
            logger.error(f"[Notifier] Failed to initialize Apprise: {e}")
            self.enabled = False
    
    def notify(
        self, 
        notification_type: NotificationType, 
        data: Dict[str, Any]
    ) -> bool:
        """
        發送通知
        
        Args:
            notification_type: 通知類型
            data: 通知資料
            
        Returns:
            是否成功
        """
        if not self.enabled or not self._initialized:
            return False
        
        # 檢查是否應該發送此類型通知
        if not self.notify_on.get(notification_type.value, False):
            logger.debug(f"[Notifier] Notification type disabled: {notification_type.value}")
            return False
        
        try:
            # 構建通知內容
            title, body = self._build_message(notification_type, data)
            
            # 發送通知
            result = self._apprise.notify(
                title=title,
                body=body,
                notify_type=self._get_apprise_type(notification_type)
            )
            
            if result:
                logger.info(f"[Notifier] ✓ Notification sent: {notification_type.value}")
            else:
                logger.warning(f"[Notifier] Failed to send notification: {notification_type.value}")
            
            return result
            
        except Exception as e:
            logger.error(f"[Notifier] Error sending notification: {e}")
            return False
    
    def _build_message(
        self, 
        notification_type: NotificationType, 
        data: Dict[str, Any]
    ) -> tuple:
        """
        構建通知訊息
        
        Args:
            notification_type: 通知類型
            data: 通知資料
            
        Returns:
            (標題, 內容)
        """
        if notification_type == NotificationType.DOWNLOAD_COMPLETE:
            title = "✅ 下載完成"
            body = f"影片: {data.get('title', 'Unknown')}\n"
            body += f"頻道: {data.get('channel_name', 'Unknown')}\n"
            body += f"檔案: {data.get('file_path', '')}"
            
        elif notification_type == NotificationType.DOWNLOAD_FAILED:
            title = "❌ 下載失敗"
            body = f"影片: {data.get('title', 'Unknown')}\n"
            body += f"錯誤: {data.get('error', 'Unknown error')}"
            
        elif notification_type == NotificationType.VIP_COMPLETE:
            title = "⭐ VIP 任務完成"
            body = f"影片: {data.get('title', 'Unknown')}\n"
            body += f"頻道: {data.get('channel_name', 'Unknown')}\n"
            body += f"檔案: {data.get('file_path', '')}"
            
        elif notification_type == NotificationType.BATCH_COMPLETE:
            title = "📦 批次下載完成"
            stats = data.get('stats', {})
            body = f"總計: {stats.get('total', 0)} 個任務\n"
            body += f"成功: {stats.get('completed', 0)}\n"
            body += f"失敗: {stats.get('failed', 0)}"
            
        elif notification_type == NotificationType.SYSTEM_ERROR:
            title = "🚨 系統錯誤"
            body = f"錯誤: {data.get('error', 'Unknown error')}\n"
            body += f"模組: {data.get('module', 'Unknown')}"
            
        else:
            title = "YTAUTO 通知"
            body = str(data)
        
        return title, body
    
    def _get_apprise_type(self, notification_type: NotificationType) -> str:
        """
        獲取 Apprise 通知類型
        
        Args:
            notification_type: 通知類型
            
        Returns:
            Apprise 通知類型字串
        """
        try:
            import apprise
            
            if notification_type in [NotificationType.DOWNLOAD_FAILED, NotificationType.SYSTEM_ERROR]:
                return apprise.NotifyType.FAILURE
            elif notification_type == NotificationType.VIP_COMPLETE:
                return apprise.NotifyType.SUCCESS
            else:
                return apprise.NotifyType.INFO
                
        except ImportError:
            return 'info'
    
    def notify_download_complete(self, video_id: str, title: str, channel: str, file_path: str) -> bool:
        """便捷方法：下載完成通知"""
        return self.notify(NotificationType.DOWNLOAD_COMPLETE, {
            'video_id': video_id,
            'title': title,
            'channel_name': channel,
            'file_path': file_path
        })
    
    def notify_download_failed(self, video_id: str, title: str, error: str) -> bool:
        """便捷方法：下載失敗通知"""
        return self.notify(NotificationType.DOWNLOAD_FAILED, {
            'video_id': video_id,
            'title': title,
            'error': error
        })
    
    def notify_vip_complete(self, video_id: str, title: str, channel: str, file_path: str) -> bool:
        """便捷方法：VIP 任務完成通知"""
        return self.notify(NotificationType.VIP_COMPLETE, {
            'video_id': video_id,
            'title': title,
            'channel_name': channel,
            'file_path': file_path
        })
    
    def notify_batch_complete(self, stats: Dict[str, int]) -> bool:
        """便捷方法：批次完成通知"""
        return self.notify(NotificationType.BATCH_COMPLETE, {'stats': stats})
    
    def notify_system_error(self, error: str, module: str = 'Unknown') -> bool:
        """便捷方法：系統錯誤通知"""
        return self.notify(NotificationType.SYSTEM_ERROR, {
            'error': error,
            'module': module
        })

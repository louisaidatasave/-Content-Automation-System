"""
事件路由器 - 將 EventBus 事件分發到對應的 UI 區塊
"""

import logging
from typing import TYPE_CHECKING, Optional
from core.event_bus import EventType, event_bus, Event

if TYPE_CHECKING:
    from .terminal_app import YTAUTOApp

logger = logging.getLogger(__name__)


class EventRouter:
    """事件路由器"""
    
    def __init__(self, app: 'YTAUTOApp'):
        """
        初始化事件路由器
        
        Args:
            app: Textual App 實例
        """
        self.app = app
        self._subscribed = False
    
    def start(self) -> None:
        """開始訂閱事件"""
        if self._subscribed:
            return
        
        # 區塊 A：系統狀態
        event_bus.subscribe(EventType.SYSTEM_STARTED, self._route_to_system)
        event_bus.subscribe(EventType.SYSTEM_STOPPING, self._route_to_system)
        event_bus.subscribe(EventType.CONFIG_LOADED, self._route_to_system)
        event_bus.subscribe(EventType.CONFIG_RELOADED, self._route_to_system)
        event_bus.subscribe(EventType.NODE_SWITCHED, self._route_to_system)
        
        # 區塊 B：下載進度
        event_bus.subscribe(EventType.DOWNLOAD_STARTED, self._route_to_download)
        event_bus.subscribe(EventType.DOWNLOAD_PROGRESS, self._route_to_download)
        event_bus.subscribe(EventType.DOWNLOAD_COMPLETED, self._route_to_download)
        event_bus.subscribe(EventType.DOWNLOAD_FAILED, self._route_to_download)
        
        # 區塊 C：資料處理
        event_bus.subscribe(EventType.SUBSCRIPTION_SYNC_STARTED, self._route_to_process)
        event_bus.subscribe(EventType.SUBSCRIPTION_SYNC_COMPLETED, self._route_to_process)
        event_bus.subscribe(EventType.SUBSCRIPTION_SYNC_FAILED, self._route_to_process)
        event_bus.subscribe(EventType.INDEX_STARTED, self._route_to_process)
        event_bus.subscribe(EventType.INDEX_CHANNEL_COMPLETED, self._route_to_process)
        event_bus.subscribe(EventType.INDEX_COMPLETED, self._route_to_process)
        event_bus.subscribe(EventType.WATCH_FOLDER_PROCESSED, self._route_to_process)
        event_bus.subscribe(EventType.QUEUE_TASK_ADDED, self._route_to_process)
        event_bus.subscribe(EventType.QUEUE_VIP_DETECTED, self._route_to_process)
        event_bus.subscribe(EventType.PROCESS_STARTED, self._route_to_process)
        event_bus.subscribe(EventType.PROCESS_COMPLETED, self._route_to_process)
        event_bus.subscribe(EventType.PROCESS_FAILED, self._route_to_process)
        
        # 區塊 D：統計監控（下載事件也需要更新統計）
        event_bus.subscribe(EventType.DOWNLOAD_STARTED, self._route_to_stats)
        event_bus.subscribe(EventType.DOWNLOAD_COMPLETED, self._route_to_stats)
        event_bus.subscribe(EventType.DOWNLOAD_FAILED, self._route_to_stats)
        
        self._subscribed = True
        logger.debug("[EventRouter] Event subscriptions registered")
    
    def _route_to_system(self, event: Event) -> None:
        """路由到系統狀態區塊"""
        try:
            block = self.app.block_a
            if block is None:
                return
            
            # 使用 call_from_thread 確保線程安全
            self.app.call_from_thread(self._handle_system_event, event)
        except Exception as e:
            logger.debug(f"[EventRouter] System event routing failed: {e}")
    
    def _handle_system_event(self, event: Event) -> None:
        """處理系統事件（在主線程中執行）"""
        block = self.app.block_a
        if block is None:
            return
        
        if event.type == EventType.SYSTEM_STARTED:
            block.on_system_started(event.data)
        elif event.type == EventType.SYSTEM_STOPPING:
            block.on_system_stopping(event.data)
        elif event.type in (EventType.CONFIG_LOADED, EventType.CONFIG_RELOADED):
            block.on_config_loaded(event.data)
        elif event.type == EventType.NODE_SWITCHED:
            block.on_node_switched(event.data)
    
    def _route_to_download(self, event: Event) -> None:
        """路由到下載進度區塊"""
        try:
            self.app.call_from_thread(self._handle_download_event, event)
        except Exception as e:
            logger.debug(f"[EventRouter] Download event routing failed: {e}")
    
    def _handle_download_event(self, event: Event) -> None:
        """處理下載事件（在主線程中執行）"""
        block = self.app.block_b
        if block is None:
            return
        
        data = event.data
        video_id = data.get('video_id', '')
        
        if event.type == EventType.DOWNLOAD_STARTED:
            title = data.get('title', video_id)
            block.add_download(video_id, title)
        elif event.type == EventType.DOWNLOAD_PROGRESS:
            percent = data.get('percent', 0)
            block.update_progress(video_id, percent)
        elif event.type == EventType.DOWNLOAD_COMPLETED:
            block.complete_download(video_id, success=True)
        elif event.type == EventType.DOWNLOAD_FAILED:
            block.complete_download(video_id, success=False)
    
    def _route_to_process(self, event: Event) -> None:
        """路由到資料處理區塊"""
        try:
            self.app.call_from_thread(self._handle_process_event, event)
        except Exception as e:
            logger.debug(f"[EventRouter] Process event routing failed: {e}")
    
    def _handle_process_event(self, event: Event) -> None:
        """處理資料處理事件（在主線程中執行）"""
        block = self.app.block_c
        if block is None:
            return
        
        # 根據事件類型調用對應方法
        handler_map = {
            EventType.SUBSCRIPTION_SYNC_STARTED: block.on_subscription_sync_started,
            EventType.SUBSCRIPTION_SYNC_COMPLETED: block.on_subscription_sync_completed,
            EventType.SUBSCRIPTION_SYNC_FAILED: block.on_subscription_sync_failed,
            EventType.INDEX_STARTED: block.on_index_started,
            EventType.INDEX_CHANNEL_COMPLETED: block.on_index_channel_completed,
            EventType.INDEX_COMPLETED: block.on_index_completed,
            EventType.WATCH_FOLDER_PROCESSED: block.on_watch_folder_processed,
            EventType.QUEUE_TASK_ADDED: block.on_queue_task_added,
            EventType.QUEUE_VIP_DETECTED: block.on_queue_vip_detected,
            EventType.PROCESS_STARTED: block.on_process_started,
            EventType.PROCESS_COMPLETED: block.on_process_completed,
            EventType.PROCESS_FAILED: block.on_process_failed,
        }
        
        handler = handler_map.get(event.type)
        if handler:
            handler(event.data)
    
    def _route_to_stats(self, event: Event) -> None:
        """路由到統計監控區塊"""
        try:
            self.app.call_from_thread(self._handle_stats_event, event)
        except Exception as e:
            logger.debug(f"[EventRouter] Stats event routing failed: {e}")
    
    def _handle_stats_event(self, event: Event) -> None:
        """處理統計事件（在主線程中執行）"""
        block = self.app.block_d
        if block is None:
            return
        
        if event.type == EventType.DOWNLOAD_STARTED:
            block.on_download_started(event.data)
        elif event.type == EventType.DOWNLOAD_COMPLETED:
            block.on_download_completed(event.data)
        elif event.type == EventType.DOWNLOAD_FAILED:
            block.on_download_failed(event.data)

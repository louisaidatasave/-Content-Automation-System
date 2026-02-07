"""
[SPEC 01] Event Bus - 事件匯流排
區塊間通信核心，實現模組解耦
"""

import logging
import threading
from typing import Dict, List, Callable, Any
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from enum import Enum

logger = logging.getLogger(__name__)


class EventType(Enum):
    """事件類型枚舉"""

    # 系統事件
    SYSTEM_STARTED = "system.started"
    SYSTEM_STOPPING = "system.stopping"
    SYSTEM_ERROR = "system.error"

    # 配置事件
    CONFIG_LOADED = "config.loaded"
    CONFIG_RELOADED = "config.reloaded"

    # 訂閱同步事件
    SUBSCRIPTION_SYNC_STARTED = "subscription.sync.started"
    SUBSCRIPTION_SYNC_COMPLETED = "subscription.sync.completed"
    SUBSCRIPTION_SYNC_FAILED = "subscription.sync.failed"

    # 索引事件
    INDEX_STARTED = "index.started"
    INDEX_CHANNEL_COMPLETED = "index.channel.completed"
    INDEX_COMPLETED = "index.completed"
    INDEX_VIDEO_ADDED = "index.video.added"

    # Watch Folder 事件
    WATCH_FOLDER_PROCESSED = "watch_folder.processed"

    # 佇列事件
    QUEUE_TASK_ADDED = "queue.task.added"
    QUEUE_VIP_DETECTED = "queue.vip.detected"

    # 下載事件
    DOWNLOAD_STARTED = "download.started"
    DOWNLOAD_PROGRESS = "download.progress"
    DOWNLOAD_COMPLETED = "download.completed"
    DOWNLOAD_FAILED = "download.failed"

    # 後處理事件
    PROCESS_STARTED = "process.started"
    PROCESS_COMPLETED = "process.completed"
    PROCESS_FAILED = "process.failed"
    POST_PROCESS_COMPLETE = "post_process.complete"

    # 報告事件
    REPORT_GENERATED = "report.generated"
    CLEANUP_COMPLETED = "cleanup.completed"

    # 網路事件
    NETWORK_READY = "network.ready"
    NETWORK_DOWN = "network.down"
    PROXY_CHANGED = "proxy.changed"
    NODE_SWITCHED = "node.switched"


@dataclass
class Event:
    """事件數據類"""

    type: EventType
    data: Dict[str, Any]
    timestamp: datetime = None

    def __post_init__(self):
        if self.timestamp is None:
            self.timestamp = datetime.now()


class EventBus:
    """
    事件匯流排 - 單例模式（線程安全）
    提供發布/訂閱機制，實現模組間解耦通信
    """

    _instance = None
    _lock = threading.Lock()  # 線程安全的單例初始化

    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                # Double-check locking pattern
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._initialized = False
        return cls._instance

    def __init__(self):
        if self._initialized:
            return

        self._subscribers: Dict[EventType, List[Callable]] = defaultdict(list)
        self._event_history: List[Event] = []
        self._max_history = 1000
        self._data_lock = threading.RLock()  # 資料操作鎖（RLock 允許同線程重入）
        self._initialized = True

        logger.info("[EventBus] ✓ Event bus initialized")

    def subscribe(
        self, event_type: EventType, callback: Callable[[Event], None]
    ) -> None:
        """
        訂閱事件

        Args:
            event_type: 事件類型
            callback: 回調函數，接收 Event 對象
        """
        with self._data_lock:
            self._subscribers[event_type].append(callback)
        logger.debug(f"[EventBus] Subscribed | event={event_type.value}")

    def unsubscribe(self, event_type: EventType, callback: Callable) -> None:
        """
        取消訂閱事件

        Args:
            event_type: 事件類型
            callback: 回調函數
        """
        with self._data_lock:
            if callback in self._subscribers[event_type]:
                self._subscribers[event_type].remove(callback)
                logger.debug(f"[EventBus] Unsubscribed | event={event_type.value}")

    def publish(self, event_type: EventType, data: Dict[str, Any] = None) -> None:
        """
        發布事件

        Args:
            event_type: 事件類型
            data: 事件數據
        """
        event = Event(type=event_type, data=data or {})

        with self._data_lock:
            # 記錄事件歷史
            self._event_history.append(event)
            if len(self._event_history) > self._max_history:
                self._event_history.pop(0)

            # 複製訂閱者列表（避免迭代時被修改）
            subscribers = list(self._subscribers.get(event_type, []))

        # 鎖外執行回調（避免死鎖）
        logger.debug(
            f"[EventBus] Published | event={event_type.value} subscribers={len(subscribers)}"
        )

        for callback in subscribers:
            try:
                callback(event)
            except Exception as e:
                logger.error(
                    f"[EventBus] ✗ Event handler failed | event={event_type.value} error={e}",
                    exc_info=True,
                )

    def get_history(
        self, event_type: EventType = None, limit: int = 100
    ) -> List[Event]:
        """
        獲取事件歷史

        Args:
            event_type: 事件類型過濾（可選）
            limit: 返回數量限制

        Returns:
            事件列表
        """
        with self._data_lock:
            if event_type:
                events = [e for e in self._event_history if e.type == event_type]
            else:
                events = list(self._event_history)  # 返回副本

        return events[-limit:]

    def clear_history(self) -> None:
        """清空事件歷史"""
        with self._data_lock:
            self._event_history.clear()
        logger.info("[EventBus] Event history cleared")

    def get_subscriber_count(self, event_type: EventType) -> int:
        """
        獲取事件訂閱者數量

        Args:
            event_type: 事件類型

        Returns:
            訂閱者數量
        """
        with self._data_lock:
            return len(self._subscribers.get(event_type, []))

    # [V2.1] 新增測試用 reset 方法
    @classmethod
    def _reset_for_testing(cls) -> None:
        """
        Reset singleton instance for testing.
        WARNING: Only use in test fixtures!

        Usage in conftest.py:
            @pytest.fixture(autouse=True)
            def reset_event_bus():
                yield
                EventBus._reset_for_testing()
        """
        if cls._instance:
            with cls._instance._data_lock:
                cls._instance._subscribers.clear()
                cls._instance._event_history.clear()
            cls._instance = None


# 全域單例
event_bus = EventBus()

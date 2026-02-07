"""
[6+7+8] DownloadService - 下載服務守護進程
整合下載執行、後處理、輸出管理

繼承 BaseService，與其他服務保持一致的架構模式

運行模式：獨立守護進程
- 設計理念：業務處理層獨立運行
- 排程器：自己的 APScheduler 實例
- 故障隔離：下載失敗不影響其他服務

主要功能：
- 從佇列取得待下載任務
- 執行下載（整合 ErrorHandler、ProgressTracker）
- 後處理（NFO、檔案整理）
- 通知和報告
"""

import logging
import threading
import time
from typing import Dict, Any, Optional
from apscheduler.triggers.interval import IntervalTrigger

from core.base_service import BaseService
from core.event_bus import event_bus, EventType
from .executor import DownloadExecutor
from ..queue.manager import QueueManager
from ..queue.task_builder import TaskBuilder
from ..queue.config_loader import ConfigLoader
from ..notification.notifier import Notifier
from ..reporting.report_generator import ReportGenerator

logger = logging.getLogger(__name__)


class DownloadService(BaseService):
    """
    [6+7+8] 下載服務守護進程
    整合 QueueManager + DownloadExecutor + PostProcessor
    """
    
    def __init__(self, config: Dict[str, Any], database, network_service=None):
        """
        初始化下載服務
        
        Args:
            config: 配置字典
            database: 資料庫實例
            network_service: 網路服務實例（V2 優化：用於節點切換回調）
        """
        super().__init__(config, name="DownloadService")
        self.db = database
        self.network_service = network_service  # V2: 網路服務引用
        
        # 核心元件（延遲初始化）
        self._executor: Optional[DownloadExecutor] = None
        self._queue_manager: Optional[QueueManager] = None
        self._task_builder: Optional[TaskBuilder] = None
        self._notifier: Optional[Notifier] = None
        self._report_generator: Optional[ReportGenerator] = None
        
        # 輪詢控制
        self._poll_interval = config.get('download', {}).get('poll_interval', 5)
        self._poll_thread: Optional[threading.Thread] = None
        self._stop_polling = threading.Event()
        
        # 統計
        self._session_stats = {
            'start_time': None,
            'total': 0,
            'completed': 0,
            'failed': 0,
            'skipped': 0
        }

    def _startup_check(self):
        """
        啟動時檢查（實現 BaseService 抽象方法）
        
        初始化所有元件並檢查佇列狀態
        """
        logger.info("[DownloadService] Startup check...")
        
        # 恢復卡住的任務（處理程式異常關閉的情況）
        self._recover_stuck_tasks()
        
        # 初始化元件
        self._init_components()
        
        # 檢查佇列狀態
        stats = self._queue_manager.get_queue_stats()
        pending = stats.get('pending', 0)
        
        if pending > 0:
            logger.info(f"[DownloadService] Found {pending} pending tasks in queue")
        else:
            logger.info("[DownloadService] Queue is empty, waiting for new tasks")
        
        # 記錄啟動時間
        from datetime import datetime
        self._session_stats['start_time'] = datetime.now().isoformat()
    
    def _recover_stuck_tasks(self):
        """
        恢復卡住的任務
        
        程式異常關閉時，processing 狀態的任務會卡住
        重啟時需要重置為 pending
        """
        try:
            from modules.scheduler.recovery import RecoveryManager
            recovery = RecoveryManager(self.config, self.db)
            recovered = recovery.recover_stuck_tasks()
            
            if recovered > 0:
                logger.info(f"[DownloadService] Recovered {recovered} stuck tasks from previous session")
        except Exception as e:
            logger.warning(f"[DownloadService] Failed to recover stuck tasks: {e}")
    
    def _setup_schedules(self):
        """
        設置排程任務（實現 BaseService 抽象方法）
        
        啟動佇列輪詢執行緒
        """
        # 啟動輪詢執行緒（而非使用 APScheduler，因為需要更精細的控制）
        self._poll_thread = threading.Thread(
            target=self._poll_loop,
            daemon=True,
            name="DownloadService-Poll"
        )
        self._poll_thread.start()
        
        # 定期報告（每小時）
        self.scheduler.add_job(
            self._generate_hourly_report,
            IntervalTrigger(hours=1),
            id='hourly_download_report',
            name='Hourly Download Report'
        )
        
        self._log_next_run_times()
        logger.info(f"[DownloadService] Poll thread started (interval={self._poll_interval}s)")
    
    def _init_components(self):
        """初始化所有元件"""
        try:
            # 載入配置（統一使用 paths.config_dir，傳入 DB 實例）
            config_dir = self.config.get('paths', {}).get('config_dir', './config')
            config_loader = ConfigLoader(config_dir, db=self.db)
            channels_config = config_loader.load_channels_config()
            presets_config = config_loader.load_presets_config()
            
            # 初始化 TaskBuilder
            self._task_builder = TaskBuilder(
                self.config,
                channels_config,
                presets_config
            )
            
            # 初始化 QueueManager
            self._queue_manager = QueueManager(self.config, self.db)
            self._queue_manager.set_task_builder(self._task_builder)
            
            # 初始化 DownloadExecutor（V2: 傳入 network_service）
            self._executor = DownloadExecutor(self.config, self.db, self.network_service)
            self._queue_manager.set_executor(self._executor)
            
            # 初始化通知器
            self._notifier = Notifier(self.config)
            
            # 初始化報告生成器
            self._report_generator = ReportGenerator(self.config, self.db)
            
            # 註冊事件監聽
            self._register_event_handlers()
            
            logger.info("[DownloadService] All components initialized")
            
        except Exception as e:
            logger.error(f"[DownloadService] Failed to initialize components: {e}")
            raise
    
    def _register_event_handlers(self):
        """註冊事件處理器"""
        # 下載完成事件
        event_bus.subscribe(EventType.DOWNLOAD_COMPLETED, self._on_download_completed)
        
        # 下載失敗事件
        event_bus.subscribe(EventType.DOWNLOAD_FAILED, self._on_download_failed)
    
    def _poll_loop(self):
        """
        佇列輪詢循環
        
        持續從佇列取得任務並提交下載
        
        優化：
        1. 減少重複錯誤日誌
        2. 連續錯誤時增加等待時間
        3. 恢復後記錄
        """
        logger.info("[DownloadService] Poll loop started")
        
        consecutive_errors = 0
        max_consecutive_errors = 5
        
        while not self._stop_polling.is_set():
            try:
                # 輪詢佇列（VPN 沒準備好時用本地網路，準備好後自動切換）
                processed = self._queue_manager.poll_queue()
                
                if processed > 0:
                    self._session_stats['total'] += processed
                    logger.debug(f"[DownloadService] Submitted {processed} tasks")
                
                # 成功後重置錯誤計數並記錄恢復
                if consecutive_errors > 0:
                    logger.info(f"[DownloadService] ✓ Recovered after {consecutive_errors} consecutive errors")
                consecutive_errors = 0
                
            except Exception as e:
                consecutive_errors += 1
                
                # 只在首次或每 10 次記錄錯誤（避免日誌污染）
                if consecutive_errors == 1 or consecutive_errors % 10 == 0:
                    logger.error(f"[DownloadService] Poll error ({consecutive_errors}x): {e}")
                
                # 連續錯誤過多時增加等待時間（指數退避）
                if consecutive_errors >= max_consecutive_errors:
                    extra_wait = min(consecutive_errors * 5, 60)  # 最多額外等待 60 秒
                    logger.warning(f"[DownloadService] Too many errors, waiting extra {extra_wait}s")
                    self._stop_polling.wait(timeout=extra_wait)
            
            # 等待下一次輪詢
            self._stop_polling.wait(timeout=self._poll_interval)
        
        logger.info("[DownloadService] Poll loop stopped")
    
    def _on_download_completed(self, event):
        """下載完成事件處理"""
        self._session_stats['completed'] += 1
        
        # 安全獲取 event data
        data = getattr(event, 'data', {})
        if not isinstance(data, dict):
            data = {}
        
        video_id = data.get('video_id', 'unknown')
        file_path = data.get('file_path', '')
        
        logger.info(f"[DownloadService] ✓ Download completed: {video_id}")
        
        # 發送通知（如果是 VIP 任務且有有效 video_id）
        if data.get('source') == 'vip' and video_id != 'unknown':
            self._notifier.notify_vip_complete(
                video_id=video_id,
                title=data.get('title', ''),
                channel=data.get('channel_name', ''),
                file_path=file_path
            )
    
    def _on_download_failed(self, event):
        """下載失敗事件處理"""
        self._session_stats['failed'] += 1
        
        # 安全獲取 event data
        data = getattr(event, 'data', {})
        if not isinstance(data, dict):
            data = {}
        
        video_id = data.get('video_id', 'unknown')
        error = data.get('error', 'Unknown error')
        
        logger.error(f"[DownloadService] ✗ Download failed: {video_id} - {error}")
        
        # 發送失敗通知（只有在有有效數據時）
        if video_id != 'unknown':
            self._notifier.notify_download_failed(
                video_id=video_id,
                title=data.get('title', ''),
                error=error
            )
    
    def _generate_hourly_report(self):
        """生成每小時報告"""
        try:
            if self._executor:
                stats = self._executor.get_stats()
                logger.info(f"[DownloadService] Hourly stats: {stats}")
        except Exception as e:
            logger.debug(f"[DownloadService] Report generation failed: {e}")
    
    def stop(self):
        """
        停止服務（覆寫 BaseService）
        
        優雅關閉：
        1. 停止輪詢
        2. 等待下載完成
        3. 生成最終報告
        4. 關閉排程器
        """
        logger.info("[DownloadService] Stopping...")
        
        # 停止輪詢
        self._stop_polling.set()
        
        if self._poll_thread and self._poll_thread.is_alive():
            self._poll_thread.join(timeout=5)
        
        # 關閉執行器（Fix Bug #5：改為 wait=False，不等待，避免掛起）
        if self._executor:
            self._executor.shutdown(wait=False)
            self._executor.display_summary()
        
        # 生成最終報告
        if self._report_generator:
            self._report_generator.generate_session_report(self._session_stats)
            self._report_generator.print_summary(self._session_stats)
        
        # 發送批次完成通知
        if self._notifier:
            self._notifier.notify_batch_complete(self._session_stats)
        
        # 調用父類 stop
        super().stop()
    
    def get_stats(self) -> Dict[str, Any]:
        """
        獲取服務統計
        
        Returns:
            統計資訊
        """
        stats = {**self._session_stats}
        
        if self._executor:
            stats['executor'] = self._executor.get_stats()
        
        if self._queue_manager:
            stats['queue'] = self._queue_manager.get_queue_stats()
        
        return stats
    
    def add_vip_task(self, url: str) -> bool:
        """
        添加 VIP 任務（手動觸發）
        
        Args:
            url: YouTube URL
            
        Returns:
            是否成功
        """
        try:
            if self._queue_manager:
                return self._queue_manager.add_vip_task(url)
            return False
        except Exception as e:
            logger.error(f"[DownloadService] Failed to add VIP task: {e}")
            return False

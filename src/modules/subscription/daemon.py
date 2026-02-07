"""
[2] SubscriptionSyncService - 訂閱同步獨立守護進程
繼承 BaseService，與 [0.5] NetworkService、[1] SystemInitService 保持一致的架構模式

運行模式：獨立守護進程
- 設計理念：基礎設施層獨立運行，不由 [9] 排程管理
- 排程器：自己的 APScheduler 實例
- 故障隔離：同步失敗不影響已有影片下載
- 獨立週期：與業務流程 [4]~[8] 解耦

觸發時機（雙重觸發）：
1. 啟動時檢查（Startup Check）：main.py 啟動時立即執行一次
2. 定時檢查（Scheduled Check）：每 24 小時執行一次（凌晨 2 點）

條件式更新策略：
- 有變更才更新 YAML，無變更不寫入
- 版本號只在真正有變更時才遞增
- 符合冪等性原則
"""

import logging
from typing import Dict, Any, Optional
from apscheduler.triggers.cron import CronTrigger

from core.base_service import BaseService
from .syncer import SubscriptionSyncer

logger = logging.getLogger(__name__)


class SubscriptionSyncService(BaseService):
    """
    [2] 訂閱同步獨立守護進程
    繼承 BaseService，與 [0.5] NetworkService、[1] SystemInitService 保持一致的架構模式
    """
    
    def __init__(self, config: Dict[str, Any], db=None):
        """
        初始化訂閱同步服務
        
        Args:
            config: 配置字典
            db: 資料庫實例（可選）
        """
        super().__init__(config, name="SubscriptionSync")
        self.db = db
        self.syncer: Optional[SubscriptionSyncer] = None
    
    def _startup_check(self):
        """
        啟動時檢查（實現 BaseService 抽象方法）
        
        main.py 啟動時立即執行一次同步檢查
        目的：確保即時同步，避免等待定時任務
        場景：系統關機數天後重啟、用戶新訂閱頻道後重啟
        """
        logger.info("[SubscriptionSync] Startup sync check...")
        self._sync_with_condition()
    
    def _setup_schedules(self):
        """
        設置排程任務（實現 BaseService 抽象方法）
        
        每 24 小時執行一次（凌晨 2 點）
        """
        # 每日凌晨 2 點執行
        self.scheduler.add_job(
            self._sync_with_condition,
            CronTrigger(hour=2, minute=0),
            id='daily_subscription_sync',
            name='Daily Subscription Sync'
        )
        
        self._log_next_run_times()
    
    def _get_syncer(self) -> SubscriptionSyncer:
        """
        延遲初始化 Syncer
        
        Returns:
            SubscriptionSyncer 實例
        """
        if self.syncer is None:
            self.syncer = SubscriptionSyncer(self.config, self.db)
        return self.syncer
    
    def _sync_with_condition(self):
        """
        條件式同步（核心邏輯）
        
        設計原則：有變更才更新 YAML，無變更不寫入
        
        流程：
        1. 從 YouTube API 取得訂閱頻道列表
        2. 與本地 channels_vX.yaml 比對
        3. 計算差異：新增、移除、更名
        4. 有變更 → 更新 YAML（版本號 +1）
        5. 無變更 → 不寫入，保持原狀
        
        優化：check_for_changes 返回的 API 數據會傳遞給 sync_subscriptions，避免重複調用
        """
        try:
            syncer = self._get_syncer()
            
            # 檢查是否有變更（同時獲取 API 數據）
            has_changes, diff_info, cached_subscriptions = syncer.check_for_changes()
            
            if has_changes:
                # 有變更 → 執行完整同步（重用已獲取的數據）
                logger.info(f"[SubscriptionSync] Changes detected | added={diff_info.get('added', 0)} removed={diff_info.get('removed', 0)} renamed={diff_info.get('renamed', 0)}")
                
                # 傳入緩存數據，避免重複 API 調用
                success = syncer.sync_subscriptions(cached_subscriptions=cached_subscriptions)
                
                if success:
                    logger.info("[SubscriptionSync] ✓ Config updated")
                else:
                    logger.error("[SubscriptionSync] ✗ Sync failed")
            else:
                # 無變更 → 不做任何事
                logger.info("[SubscriptionSync] ✓ Sync completed: no changes")
                
        except Exception as e:
            logger.error(f"[SubscriptionSync] ✗ Sync failed | error={e}")
            # 故障隔離：不影響其他服務
    
    def force_sync(self) -> bool:
        """
        強制同步（忽略條件式更新）
        
        用於手動觸發或測試
        
        Returns:
            是否同步成功
        """
        logger.info("[SubscriptionSync] Force sync...")
        syncer = self._get_syncer()
        return syncer.sync_subscriptions()

#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
測試腳本 - 區塊2 真實執行
Test Script - Block 2 Real Execution

完全模擬 main.py 的區塊2運作：
1. 載入配置
2. 初始化資料庫
3. OAuth 連接 YouTube API
4. 獲取真實訂閱列表
5. 執行 SubscriptionSyncer.sync_subscriptions()
6. 產生新的 channels_vX.yaml

這是真正的執行，會產生實際的配置檔案！
"""

import sys
import logging
import os
from pathlib import Path

# 切換到腳本所在目錄
script_dir = Path(__file__).parent
os.chdir(script_dir)

# 自動使用虛擬環境的 Python（如果存在）
venv_python = script_dir / '.venv' / 'Scripts' / 'python.exe'
if venv_python.exists() and sys.executable != str(venv_python):
    print(f"使用虛擬環境: {venv_python}")
    os.execv(str(venv_python), [str(venv_python)] + sys.argv)

# 添加 src 到路徑
sys.path.insert(0, str(script_dir / 'src'))

from core import ConfigLoader, Database, setup_logger
from modules.subscription.syncer import SubscriptionSyncer


def main():
    """
    執行區塊2 - 與 main.py 完全一致
    """
    # 設置日誌
    logger = setup_logger(level='INFO')
    
    logger.info("=" * 60)
    logger.info("區塊2 真實執行測試")
    logger.info("完全模擬 main.py 的訂閱同步流程")
    logger.info("=" * 60)
    
    try:
        # ========================================
        # [BLOCK 0-1] 初始化（與 main.py 一致）
        # ========================================
        logger.info("\n[初始化] 載入配置...")
        config_loader = ConfigLoader("config")
        config = config_loader.load_all()
        
        if not config_loader.validate():
            logger.error("[初始化] 配置驗證失敗")
            return 1
        
        logger.info("[初始化] ✓ 配置載入完成")
        
        # 初始化資料庫
        logger.info("[初始化] 初始化資料庫...")
        db_path = config.get('database', {}).get('path', 'data/ytauto.db')
        db = Database(db_path)
        db.initialize_schema()
        logger.info("[初始化] ✓ 資料庫初始化完成")
        
        # ========================================
        # [BLOCK 2] 訂閱同步（與 main.py 完全一致）
        # ========================================
        sync_enabled = config.get('subscription', {}).get('enabled', True)
        
        if not sync_enabled:
            logger.info("[Block 2] 訂閱同步已停用")
            return 0
        
        logger.info("\n" + "=" * 60)
        logger.info("[Block 2] 開始執行訂閱同步")
        logger.info("=" * 60)
        
        # 創建 syncer 實例（與 main.py 一致）
        logger.info("[Block 2] 初始化 SubscriptionSyncer...")
        syncer = SubscriptionSyncer(config, db)
        
        # 執行訂閱同步（與 main.py 一致）
        logger.info("[Block 2] 執行 sync_subscriptions()...")
        sync_success = syncer.sync_subscriptions()
        
        if sync_success:
            logger.info("\n" + "=" * 60)
            logger.info("[Block 2] ✓ 訂閱同步完成！")
            logger.info("=" * 60)
            
            # 顯示同步統計
            stats = syncer.sync_stats
            logger.info("\n同步統計:")
            logger.info(f"  - 新增頻道: {stats.get('new_channels', 0)}")
            logger.info(f"  - 移除頻道: {stats.get('removed_channels', 0)}")
            logger.info(f"  - 更新頻道: {stats.get('updated_channels', 0)}")
            logger.info(f"  - 名稱變更: {stats.get('name_changes', 0)}")
            
            # 提示查看新配置檔案
            logger.info("\n請檢查 config/channels/ 目錄下的新配置檔案")
            
        else:
            logger.error("\n" + "=" * 60)
            logger.error("[Block 2] ✗ 訂閱同步失敗")
            logger.error("=" * 60)
            return 1
        
        # 關閉資料庫
        db.close()
        
        return 0
        
    except Exception as e:
        logger.error(f"\n[錯誤] 執行失敗: {e}", exc_info=True)
        return 1


if __name__ == "__main__":
    sys.exit(main())

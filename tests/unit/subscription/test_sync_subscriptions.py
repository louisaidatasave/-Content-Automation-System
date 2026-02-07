#!/usr/bin/env python3
"""
測試訂閱同步流程
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / 'src'))

from core import ConfigLoader, Database
from modules.subscription import SubscriptionSyncer


def main():
    print("=" * 60)
    print("測試訂閱同步流程")
    print("=" * 60)
    
    # 1. 載入配置
    print("\n[1/4] 載入配置...")
    config_loader = ConfigLoader('config')
    config = config_loader.load_all()
    print("✓ 配置載入完成")
    
    # 2. 連接資料庫
    print("\n[2/4] 連接資料庫...")
    db = Database('data/ytauto.db')
    db.connect()
    print("✓ 資料庫已連接")
    
    # 3. 創建同步器
    print("\n[3/4] 創建訂閱同步器...")
    syncer = SubscriptionSyncer(config, db)
    print("✓ 同步器已創建")
    
    # 4. 執行同步
    print("\n[4/4] 執行訂閱同步...")
    print("-" * 60)
    success = syncer.sync_subscriptions()
    print("-" * 60)
    
    if success:
        print("\n✅ 同步成功！")
        
        # 檢查資料庫
        print("\n檢查資料庫...")
        cursor = db.execute("SELECT COUNT(*) FROM channels")
        count = cursor.fetchone()[0]
        print(f"  資料庫中的頻道數: {count}")
        
        # 檢查配置文件
        config_dir = Path('config')
        config_files = sorted(config_dir.glob('channels_v*.yaml'))
        if config_files:
            latest = config_files[-1]
            print(f"  最新配置文件: {latest.name}")
    else:
        print("\n❌ 同步失敗！")
    
    # 關閉資料庫
    db.close()
    
    print("\n" + "=" * 60)


if __name__ == '__main__':
    main()

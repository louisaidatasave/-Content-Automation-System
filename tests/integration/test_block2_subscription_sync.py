"""
測試腳本 - 區塊2 訂閱同步功能
Test Script - Block 2 Subscription Sync

測試項目：
1. 配置載入（包含 auto_categorize.yaml）
2. OAuth 認證
3. 獲取訂閱列表
4. 自動分類功能
5. 配置文件生成
"""

import sys
import logging
import os
from pathlib import Path

# 切換到腳本所在目錄
script_dir = Path(__file__).parent
os.chdir(script_dir)

# 添加 src 到路徑
sys.path.insert(0, str(script_dir / 'src'))

from core import ConfigLoader, Database, setup_logger
from modules.subscription.syncer import SubscriptionSyncer


def test_block2_subscription_sync():
    """測試區塊2訂閱同步功能"""
    
    # 設置日誌
    logger = setup_logger(level='INFO')
    logger.info("=" * 60)
    logger.info("測試區塊2 - 訂閱同步功能")
    logger.info("=" * 60)
    logger.info(f"工作目錄: {os.getcwd()}")
    
    try:
        # 1. 測試配置載入
        logger.info("\n[測試 1/5] 載入配置...")
        config_loader = ConfigLoader("config")
        config = config_loader.load_all()
        
        # 檢查 auto_categorize 是否被載入
        if 'auto_categorize' in config:
            logger.info("✓ auto_categorize.yaml 已載入")
            logger.info(f"  - 啟用狀態: {config['auto_categorize'].get('enabled', False)}")
            logger.info(f"  - 分類數量: {len(config['auto_categorize'].get('categories', {}))}")
        else:
            logger.error("✗ auto_categorize.yaml 未載入")
            return False
        
        # 2. 初始化資料庫
        logger.info("\n[測試 2/5] 初始化資料庫...")
        db_path = config.get('database', {}).get('path', 'data/ytauto.db')
        db = Database(db_path)
        db.initialize_schema()
        logger.info("✓ 資料庫初始化完成")
        
        # 3. 初始化訂閱同步器
        logger.info("\n[測試 3/5] 初始化訂閱同步器...")
        syncer = SubscriptionSyncer(config, db)
        
        # 檢查分類器是否正確初始化
        if hasattr(syncer, 'categorizer'):
            logger.info("✓ SemanticCategorizer 已初始化")
            logger.info(f"  - 啟用狀態: {syncer.categorizer.enabled}")
            logger.info(f"  - 分類數量: {len(syncer.categorizer.categories)}")
            logger.info(f"  - 權重配置: {syncer.categorizer.weights}")
        else:
            logger.error("✗ SemanticCategorizer 未初始化")
            return False
        
        # 4. 執行訂閱同步
        logger.info("\n[測試 4/5] 執行訂閱同步...")
        logger.info("注意：這將執行 OAuth 認證流程")
        
        # 詢問用戶是否繼續
        response = input("\n是否繼續執行訂閱同步？這將：\n"
                        "  1. 打開瀏覽器進行 OAuth 認證\n"
                        "  2. 獲取你的 YouTube 訂閱列表\n"
                        "  3. 對新頻道進行自動分類\n"
                        "  4. 生成新版本的配置文件\n"
                        "繼續？(y/n): ")
        
        if response.lower() != 'y':
            logger.info("用戶取消測試")
            return True
        
        # 執行同步
        success = syncer.sync_subscriptions()
        
        if success:
            logger.info("✓ 訂閱同步成功")
        else:
            logger.error("✗ 訂閱同步失敗")
            return False
        
        # 5. 檢查結果
        logger.info("\n[測試 5/5] 檢查同步結果...")
        
        # 檢查最新的配置文件
        channels_dir = Path("config/channels")
        if channels_dir.exists():
            config_files = sorted(channels_dir.glob('channels_v*.yaml'), reverse=True)
            if config_files:
                latest_config = config_files[0]
                logger.info(f"✓ 最新配置文件: {latest_config.name}")
                
                # 讀取並檢查是否有自動分類資訊
                import yaml
                with open(latest_config, 'r', encoding='utf-8') as f:
                    data = yaml.safe_load(f)
                
                # 檢查是否有新頻道帶有分類資訊
                has_auto_categorized = False
                for category in data.get('categories', []):
                    for channel in category.get('channels', []):
                        if 'category_confidence' in channel:
                            has_auto_categorized = True
                            logger.info(f"\n✓ 發現自動分類的頻道:")
                            logger.info(f"  - 頻道: {channel['name']}")
                            logger.info(f"  - 分類: {category['name']}")
                            logger.info(f"  - 信心度: {channel['category_confidence']:.2f}")
                            logger.info(f"  - 方法: {channel['category_method']}")
                            break
                    if has_auto_categorized:
                        break
                
                if not has_auto_categorized:
                    logger.warning("⚠ 未發現帶有自動分類資訊的頻道")
                    logger.info("  可能原因：")
                    logger.info("  1. 沒有新增的頻道")
                    logger.info("  2. 自動分類功能被禁用")
            else:
                logger.warning("⚠ 未找到配置文件")
        
        # 顯示統計資訊
        logger.info("\n" + "=" * 60)
        logger.info("同步統計:")
        logger.info(f"  - 新增頻道: {syncer.sync_stats['new_channels']}")
        logger.info(f"  - 移除頻道: {syncer.sync_stats['removed_channels']}")
        logger.info(f"  - 更新頻道: {syncer.sync_stats['updated_channels']}")
        logger.info(f"  - 名稱變更: {syncer.sync_stats['name_changes']}")
        logger.info("=" * 60)
        
        logger.info("\n✓ 所有測試完成！")
        return True
        
    except KeyboardInterrupt:
        logger.info("\n用戶中斷測試")
        return False
        
    except Exception as e:
        logger.error(f"\n✗ 測試失敗: {e}", exc_info=True)
        return False
    
    finally:
        # 關閉資料庫連接
        if 'db' in locals():
            db.close()


if __name__ == "__main__":
    success = test_block2_subscription_sync()
    sys.exit(0 if success else 1)

"""
一次性遷移腳本：channels_v*.yaml → DB
將現有 YAML 配置遷移到資料庫

使用方法：
    python tools/migrate_yaml_to_db.py
"""

import sys
from pathlib import Path

# 添加 src 到路徑
sys.path.insert(0, str(Path(__file__).parent.parent / 'src'))

import yaml
from core.database import Database


def migrate_yaml_to_db():
    """執行遷移"""
    print("=" * 60)
    print("YAML → DB 遷移工具")
    print("=" * 60)
    
    # 初始化資料庫
    db = Database("data/ytauto.db")
    db.connect()
    db.initialize_schema()  # 確保新欄位存在
    
    # 找到最新的 YAML
    channels_dir = Path("config/channels")
    if not channels_dir.exists():
        print(f"✗ 找不到 channels 目錄: {channels_dir}")
        return False
    
    yaml_files = sorted(channels_dir.glob('channels_v*.yaml'), reverse=True)
    
    if not yaml_files:
        print("✗ 找不到任何 channels_v*.yaml 文件")
        return False
    
    latest_yaml = yaml_files[0]
    print(f"\n來源文件: {latest_yaml}")
    
    # 讀取 YAML
    try:
        with open(latest_yaml, 'r', encoding='utf-8') as f:
            config = yaml.safe_load(f)
    except Exception as e:
        print(f"✗ 讀取 YAML 失敗: {e}")
        return False
    
    if not config or 'categories' not in config:
        print("✗ YAML 格式無效")
        return False
    
    # 統計
    total_channels = 0
    migrated = 0
    errors = 0
    
    # 遷移
    print("\n開始遷移...")
    
    try:
        with db.transaction():
            for category in config.get('categories', []):
                cat_name = category.get('name', '未分類')
                
                for channel in category.get('channels', []):
                    total_channels += 1
                    
                    try:
                        db.execute("""
                            INSERT OR REPLACE INTO channels (
                                channel_id, name, category, priority, enabled,
                                preset, max_videos, category_confidence, category_method,
                                updated_at
                            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                        """, (
                            channel['channel_id'],
                            channel['name'],
                            cat_name,
                            channel.get('priority', 50),
                            1 if channel.get('enabled', True) else 0,
                            channel.get('preset'),
                            channel.get('max_videos', 50),
                            channel.get('category_confidence'),
                            channel.get('category_method'),
                        ))
                        migrated += 1
                    except Exception as e:
                        print(f"  ✗ 遷移失敗: {channel.get('name', 'unknown')} - {e}")
                        errors += 1
        
        print(f"\n✓ 遷移完成")
        print(f"  - 總頻道數: {total_channels}")
        print(f"  - 成功遷移: {migrated}")
        print(f"  - 失敗: {errors}")
        
        # 驗證
        result = db.fetchone("SELECT COUNT(*) as count FROM channels")
        print(f"  - DB 中頻道數: {result['count']}")
        
        return errors == 0
        
    except Exception as e:
        print(f"✗ 遷移失敗: {e}")
        return False
    finally:
        db.close()


if __name__ == "__main__":
    success = migrate_yaml_to_db()
    sys.exit(0 if success else 1)

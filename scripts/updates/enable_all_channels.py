"""
批量啟用所有頻道（純 DB 版本）
直接操作資料庫中的 channels 表
"""

import sys
from pathlib import Path

# 添加 src 到路徑
sys.path.insert(0, str(Path(__file__).parent.parent / 'src'))

from core.database import Database


def enable_all_channels():
    """啟用所有頻道"""
    db = Database("data/ytauto.db")
    db.connect()
    
    try:
        # 統計當前狀態
        result = db.fetchone("SELECT COUNT(*) as total FROM channels WHERE enabled = 0")
        disabled_count = result['total'] if result else 0
        
        if disabled_count == 0:
            print("所有頻道已經是啟用狀態")
            return
        
        # 啟用所有頻道
        with db.transaction():
            db.execute("UPDATE channels SET enabled = 1, updated_at = CURRENT_TIMESTAMP")
        
        print(f"✓ 已啟用 {disabled_count} 個頻道")
        
    finally:
        db.close()


if __name__ == "__main__":
    enable_all_channels()

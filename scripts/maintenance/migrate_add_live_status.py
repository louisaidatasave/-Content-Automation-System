#!/usr/bin/env python3
"""
資料庫遷移腳本：新增 live_status 欄位

執行方式：
    python scripts/migrate_add_live_status.py
"""

import sqlite3
import os
import sys

# 確保可以找到專案模組
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

DB_PATH = 'data/ytauto.db'


def migrate():
    """新增 live_status 欄位到 videos 表"""
    
    if not os.path.exists(DB_PATH):
        print(f"❌ 資料庫不存在: {DB_PATH}")
        return False
    
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    try:
        # 檢查欄位是否已存在
        cursor.execute("PRAGMA table_info(videos)")
        columns = [row[1] for row in cursor.fetchall()]
        
        if 'live_status' in columns:
            print("✅ live_status 欄位已存在，無需遷移")
            return True
        
        # 新增欄位
        print("正在新增 live_status 欄位...")
        cursor.execute("ALTER TABLE videos ADD COLUMN live_status TEXT")
        conn.commit()
        
        print("✅ 遷移完成！live_status 欄位已新增")
        
        # 驗證
        cursor.execute("PRAGMA table_info(videos)")
        columns = [row[1] for row in cursor.fetchall()]
        print(f"目前欄位: {columns}")
        
        return True
        
    except Exception as e:
        print(f"❌ 遷移失敗: {e}")
        conn.rollback()
        return False
        
    finally:
        conn.close()


if __name__ == '__main__':
    migrate()

#!/usr/bin/env python3
"""
資料庫清理腳本：重設已刪除檔案的下載狀態

精準清理：
1. videos 表：status = 'completed'/'failed' → 'pending'
2. download_queue 表：對應記錄重設為 'pending'
3. download_archive.txt：備份後清空
"""

import sqlite3
import os
from datetime import datetime

DB_PATH = 'data/ytauto.db'
ARCHIVE_PATH = 'data/download_archive.txt'


def reset_download_status():
    """精準重設下載狀態"""
    
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    try:
        # === 1. 清理前統計 ===
        print('=== 清理前狀態 ===')
        cursor.execute("SELECT status, COUNT(*) FROM download_queue GROUP BY status")
        print('download_queue 表:')
        for row in cursor.fetchall():
            print(f'  {row[0]}: {row[1]}')
        
        # === 2. 重設 download_queue 表 ===
        print('
=== 執行清理 ===')
        cursor.execute("""
            UPDATE download_queue SET 
                status = 'pending',
                file_path = NULL,
                final_path = NULL,
                file_size = NULL,
                download_speed = NULL,
                error_message = NULL,
                retry_count = 0,
                started_at = NULL,
                completed_at = NULL
            WHERE status IN ('completed', 'failed')
        """)
        queue_updated = cursor.rowcount
        print(f'✅ download_queue 表重設: {queue_updated} 筆')
        
        # === 4. 備份並清空 download_archive.txt ===
        if os.path.exists(ARCHIVE_PATH):
            with open(ARCHIVE_PATH, 'r') as f:
                archive_count = len(f.readlines())
            
            backup_path = f"{ARCHIVE_PATH}.backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
            os.rename(ARCHIVE_PATH, backup_path)
            print(f'✅ download_archive.txt 已備份: {backup_path}')
            
            with open(ARCHIVE_PATH, 'w') as f:
                pass
            print(f'✅ download_archive.txt 已清空 (原 {archive_count} 筆)')
        
        # === 5. 提交 ===
        conn.commit()
        
        # === 6. 清理後驗證 ===
        print('
=== 清理後狀態 ===')
        cursor.execute("SELECT status, COUNT(*) FROM download_queue GROUP BY status")
        print('download_queue 表:')
        for row in cursor.fetchall():
            print(f'  {row[0]}: {row[1]}')
        
        print('\n🎉 清理完成！')
        return True
        
    except Exception as e:
        print(f'❌ 錯誤: {e}')
        conn.rollback()
        return False
    finally:
        conn.close()


if __name__ == '__main__':
    reset_download_status()

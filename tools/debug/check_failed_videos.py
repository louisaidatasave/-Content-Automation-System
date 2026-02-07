"""
檢查失敗影片的狀態統計
"""
import sqlite3
import sys
from pathlib import Path

# 添加專案根目錄到路徑
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

def check_failed_videos():
    """檢查失敗影片統計"""
    db_path = project_root / 'data' / 'ytauto.db'
    
    if not db_path.exists():
        print(f"❌ 資料庫不存在: {db_path}")
        return
    
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    print("=" * 80)
    print("📊 下載隊列狀態統計")
    print("=" * 80)
    
    # 1. 隊列狀態統計
    cursor.execute("""
        SELECT status, COUNT(*) as count 
        FROM download_queue 
        GROUP BY status
        ORDER BY count DESC
    """)
    
    print("\n【下載隊列狀態】")
    total = 0
    for row in cursor.fetchall():
        status, count = row
        total += count
        print(f"  {status:15s}: {count:6d} 個")
    print(f"  {'總計':15s}: {total:6d} 個")
    
    # 2. 失敗影片的錯誤類型統計
    cursor.execute("""
        SELECT dq.status, COUNT(*) as count
        FROM download_queue dq
        WHERE dq.status IN ('failed', 'unavailable')
        GROUP BY dq.status
        ORDER BY count DESC
    """)
    
    print("\n【失敗影片狀態】")
    for row in cursor.fetchall():
        status, count = row
        print(f"  {status:15s}: {count:6d} 個")
    
    # 3. 失敗影片的錯誤信息統計 (Top 10)
    cursor.execute("""
        SELECT 
            CASE 
                WHEN error_message LIKE '%fragment%' THEN 'fragment not found'
                WHEN error_message LIKE '%unavailable%' THEN 'video unavailable'
                WHEN error_message LIKE '%private%' THEN 'private video'
                WHEN error_message LIKE '%membership%' THEN 'membership required'
                WHEN error_message LIKE '%copyright%' THEN 'copyright'
                WHEN error_message LIKE '%format%' THEN 'format not available'
                WHEN error_message LIKE '%WinError%' THEN 'WinError'
                WHEN error_message LIKE '%timeout%' THEN 'timeout'
                WHEN error_message LIKE '%network%' THEN 'network error'
                ELSE 'other'
            END as error_type,
            COUNT(*) as count
        FROM download_queue
        WHERE error_message IS NOT NULL AND error_message != ''
        GROUP BY error_type
        ORDER BY count DESC
        LIMIT 10
    """)
    
    print("\n【失敗原因統計 (Top 10)】")
    for row in cursor.fetchall():
        error_type, count = row
        print(f"  {error_type:25s}: {count:6d} 個")
    
    # 4. 可能被誤判的影片 (臨時性錯誤但標記為 failed)
    cursor.execute("""
        SELECT COUNT(*) as count
        FROM download_queue dq
        WHERE dq.status = 'failed'
        AND (
            dq.error_message LIKE '%fragment%'
            OR dq.error_message LIKE '%timeout%'
            OR dq.error_message LIKE '%network%'
            OR dq.error_message LIKE '%format%'
            OR dq.error_message LIKE '%WinError%'
        )
    """)
    
    misclassified = cursor.fetchone()[0]
    
    print("\n【可能被誤判的影片】")
    print(f"  臨時性錯誤但標記為 failed: {misclassified:6d} 個")
    print(f"  (這些影片應該可以重試)")
    
    # 5. 真正不能下載的影片
    cursor.execute("""
        SELECT COUNT(*) as count
        FROM download_queue dq
        WHERE dq.status IN ('failed', 'unavailable')
        AND (
            dq.error_message LIKE '%unavailable%'
            OR dq.error_message LIKE '%private%'
            OR dq.error_message LIKE '%membership%'
            OR dq.error_message LIKE '%copyright%'
            OR dq.error_message LIKE '%deleted%'
        )
    """)
    
    permanent = cursor.fetchone()[0]
    
    print(f"  永久性錯誤 (真的不能下載): {permanent:6d} 個")
    
    # 6. 重試次數統計
    cursor.execute("""
        SELECT retry_count, COUNT(*) as count
        FROM download_queue
        WHERE retry_count > 0
        GROUP BY retry_count
        ORDER BY retry_count
    """)
    
    print("\n【重試次數統計】")
    for row in cursor.fetchall():
        retry_count, count = row
        print(f"  重試 {retry_count} 次: {count:6d} 個")
    
    conn.close()
    
    print("\n" + "=" * 80)
    print(f"✅ 分析完成")
    print("=" * 80)

if __name__ == '__main__':
    check_failed_videos()

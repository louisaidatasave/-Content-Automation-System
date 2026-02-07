"""重置已完成的影片為待下載狀態"""
import sqlite3
from pathlib import Path

project_root = Path(__file__).parent.parent.parent
db_path = project_root / 'data' / 'ytauto.db'

conn = sqlite3.connect(db_path)
cursor = conn.cursor()

# 查看目前狀態
print("=" * 50)
print("目前狀態統計：")
print("=" * 50)
cursor.execute("SELECT status, COUNT(*) FROM download_queue GROUP BY status")
for row in cursor.fetchall():
    print(f"  {row[0]}: {row[1]}")

# 確認要重置的數量
cursor.execute("SELECT COUNT(*) FROM download_queue WHERE status = 'completed'")
completed_count = cursor.fetchone()[0]
print(f"\n將重置 {completed_count} 個已完成的影片為 pending 狀態")

# 執行重置
cursor.execute("UPDATE download_queue SET status = 'pending', file_path = NULL, file_size = NULL, completed_at = NULL WHERE status = 'completed'")
queue_updated = cursor.rowcount

conn.commit()

print(f"
✓ 已重置 download_queue 表: {queue_updated} 筆")

# 驗證結果
print("\n" + "=" * 50)
print("重置後狀態統計：")
print("=" * 50)
cursor.execute("SELECT status, COUNT(*) FROM download_queue GROUP BY status")
for row in cursor.fetchall():
    print(f"  {row[0]}: {row[1]}")

conn.close()
print("\n完成！")

import sqlite3
from datetime import datetime

conn = sqlite3.connect('data/ytauto.db')
cursor = conn.cursor()

# 檢查佇列狀態
print("=== Queue Status ===")
result = cursor.execute("SELECT status, COUNT(*) FROM download_queue GROUP BY status").fetchall()
for status, count in result:
    print(f"  {status}: {count}")

# 檢查 processing 任務
print("\n=== Processing Tasks ===")
result = cursor.execute("""
    SELECT video_id, title, added_at, updated_at 
    FROM download_queue 
    WHERE status = 'processing'
    ORDER BY updated_at DESC
""").fetchall()

for video_id, title, added_at, updated_at in result:
    print(f"  {video_id}: {title[:50] if title else 'N/A'}")
    print(f"    Added: {added_at}, Updated: {updated_at}")

conn.close()

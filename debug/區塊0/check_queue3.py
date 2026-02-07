import sqlite3

conn = sqlite3.connect('data/ytauto.db')
cursor = conn.cursor()

# 檢查 processing 任務
print("=== Processing Tasks ===")
result = cursor.execute("""
    SELECT video_id, added_at, started_at, retry_count 
    FROM download_queue 
    WHERE status = 'processing'
""").fetchall()

print(f"Found {len(result)} processing tasks")
for row in result:
    print(f"  {row}")

# 檢查最近完成的任務
print("\n=== Recent Completed ===")
result = cursor.execute("""
    SELECT video_id, started_at, completed_at
    FROM download_queue 
    WHERE status = 'completed'
    ORDER BY completed_at DESC
    LIMIT 10
""").fetchall()

for row in result:
    print(f"  {row[0]}: {row[1]} -> {row[2]}")

conn.close()

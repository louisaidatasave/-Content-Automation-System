import sqlite3

conn = sqlite3.connect('data/ytauto.db')
cursor = conn.cursor()

# 檢查表結構
print("=== Table Structure ===")
result = cursor.execute("PRAGMA table_info(download_queue)").fetchall()
for col in result:
    print(f"  {col[1]} ({col[2]})")

# 檢查 processing 任務
print("\n=== Processing Tasks (if any) ===")
result = cursor.execute("""
    SELECT video_id, added_at, updated_at, attempt 
    FROM download_queue 
    WHERE status = 'processing'
""").fetchall()

print(f"Found {len(result)} processing tasks")
for row in result:
    print(f"  {row}")

conn.close()

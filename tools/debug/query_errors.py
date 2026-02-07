"""查詢錯誤訊息"""
import sqlite3
from pathlib import Path

project_root = Path(__file__).parent.parent.parent
db_path = project_root / 'data' / 'ytauto.db'

conn = sqlite3.connect(db_path)
cursor = conn.cursor()

# 查詢所有錯誤訊息
cursor.execute("""
    SELECT error_message, COUNT(*) as count
    FROM download_queue 
    WHERE error_message IS NOT NULL AND error_message != ''
    GROUP BY error_message 
    ORDER BY count DESC 
    LIMIT 50
""")

print("=" * 100)
print("錯誤訊息統計 (Top 50)")
print("=" * 100)

for row in cursor.fetchall():
    error_msg, count = row
    # 截斷過長的訊息
    display_msg = error_msg[:150] + "..." if len(error_msg) > 150 else error_msg
    print(f"{count:4d} | {display_msg}")

# 特別查詢 "write" 相關錯誤
print("\n" + "=" * 100)
print("包含 'write' 的錯誤")
print("=" * 100)

cursor.execute("""
    SELECT error_message, COUNT(*) as count
    FROM download_queue 
    WHERE error_message LIKE '%write%'
    GROUP BY error_message 
    ORDER BY count DESC
""")

for row in cursor.fetchall():
    print(f"{row[1]:4d} | {row[0]}")

# 查詢 WinError 相關
print("\n" + "=" * 100)
print("包含 'WinError' 的錯誤")
print("=" * 100)

cursor.execute("""
    SELECT error_message, COUNT(*) as count
    FROM download_queue 
    WHERE error_message LIKE '%WinError%'
    GROUP BY error_message 
    ORDER BY count DESC
""")

for row in cursor.fetchall():
    print(f"{row[1]:4d} | {row[0]}")

# 查詢 permission/access 相關
print("\n" + "=" * 100)
print("包含 'permission' 或 'access' 的錯誤")
print("=" * 100)

cursor.execute("""
    SELECT error_message, COUNT(*) as count
    FROM download_queue 
    WHERE error_message LIKE '%permission%' OR error_message LIKE '%access%'
    GROUP BY error_message 
    ORDER BY count DESC
""")

for row in cursor.fetchall():
    print(f"{row[1]:4d} | {row[0]}")

conn.close()

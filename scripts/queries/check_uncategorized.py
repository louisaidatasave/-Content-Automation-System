"""查詢未分類頻道"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent / 'src'))

from core.database import Database

db = Database('data/ytauto.db')
db.connect()

channels = db.fetchall("SELECT channel_id, name FROM channels WHERE category = '未分類'")

print("=== 未分類頻道 ===")
for ch in channels:
    print(f"  ID: {ch['channel_id']}")
    print(f"  名稱: {ch['name']}")
    print()

db.close()

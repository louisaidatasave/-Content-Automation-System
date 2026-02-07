"""合併相似分類"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent / 'src'))

from core.database import Database

db = Database('data/ytauto.db')
db.connect()

print("=== 合併分類 ===")

# 合併前統計
print("\n合併前:")
r1 = db.fetchone("SELECT COUNT(*) as c FROM channels WHERE category = '科技'")
r2 = db.fetchone("SELECT COUNT(*) as c FROM channels WHERE category = '科技與AI'")
r3 = db.fetchone("SELECT COUNT(*) as c FROM channels WHERE category = '音樂頻道'")
r4 = db.fetchone("SELECT COUNT(*) as c FROM channels WHERE category = '音樂'")
print(f"  科技: {r1['c']}, 科技與AI: {r2['c']}")
print(f"  音樂頻道: {r3['c']}, 音樂: {r4['c']}")

# 執行合併
with db.transaction():
    db.execute("UPDATE channels SET category = '科技' WHERE category = '科技與AI'")
    db.execute("UPDATE channels SET category = '音樂頻道' WHERE category = '音樂'")

# 合併後統計
print("\n合併後:")
r1 = db.fetchone("SELECT COUNT(*) as c FROM channels WHERE category = '科技'")
r2 = db.fetchone("SELECT COUNT(*) as c FROM channels WHERE category = '科技與AI'")
r3 = db.fetchone("SELECT COUNT(*) as c FROM channels WHERE category = '音樂頻道'")
r4 = db.fetchone("SELECT COUNT(*) as c FROM channels WHERE category = '音樂'")
print(f"  科技: {r1['c']}, 科技與AI: {r2['c']}")
print(f"  音樂頻道: {r3['c']}, 音樂: {r4['c']}")

# 確認分類數量
cats = db.fetchall('SELECT DISTINCT category FROM channels')
print(f"\n✓ 現在共有 {len(cats)} 個分類")

db.close()

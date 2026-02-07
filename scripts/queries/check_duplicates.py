"""檢查重複頻道"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent / 'src'))

from core.database import Database

db = Database('data/ytauto.db')
db.connect()

# 檢查是否有重複
print("=== 重複檢查 ===")
r = db.fetchone('SELECT COUNT(*) as total, COUNT(DISTINCT channel_id) as unique_ids FROM channels')
print(f"總記錄數: {r['total']}")
print(f"唯一ID數: {r['unique_ids']}")

if r['total'] != r['unique_ids']:
    print(f"\n⚠️ 發現 {r['total'] - r['unique_ids']} 個重複!")
    
    # 找出重複的
    dups = db.fetchall('''
        SELECT channel_id, name, COUNT(*) as cnt 
        FROM channels 
        GROUP BY channel_id 
        HAVING COUNT(*) > 1
    ''')
    for d in dups:
        print(f"  {d['channel_id']}: {d['name']} (出現 {d['cnt']} 次)")
else:
    print("\n✓ 沒有重複的頻道")

# 檢查分類混亂
print("\n=== 相似分類檢查 ===")
cats = db.fetchall('SELECT DISTINCT category FROM channels ORDER BY category')
for c in cats:
    print(f"  - {c['category']}")

db.close()

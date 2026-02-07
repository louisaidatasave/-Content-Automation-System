"""更新頻道分類"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent / 'src'))

from core.database import Database

db = Database('data/ytauto.db')
db.connect()

# 把「财经冷眼」從「未分類」改為「財經投資」
db.execute("UPDATE channels SET category = '財經投資' WHERE channel_id = 'UCn9_KbNANeyYREePe8YA2DA'")
db.commit()

# 驗證
r = db.fetchone("SELECT name, category FROM channels WHERE channel_id = 'UCn9_KbNANeyYREePe8YA2DA'")
print(f"✓ {r['name']} → {r['category']}")

# 確認沒有未分類了
uncategorized = db.fetchone("SELECT COUNT(*) as cnt FROM channels WHERE category = '未分類'")
print(f"剩餘未分類: {uncategorized['cnt']}")

db.close()

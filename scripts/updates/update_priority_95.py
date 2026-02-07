import sqlite3
conn = sqlite3.connect('data/ytauto.db')
cur = conn.cursor()

channels = ['小Lin说', '老周横眉', 'Evelyn趣消费', '曲博科技教室 Dr. J Class', '艾森 Essen']

for name in channels:
    cur.execute("UPDATE channels SET priority = 95 WHERE name = ?", (name,))
    print(f'{name}: {cur.rowcount} updated')

conn.commit()

# 確認
print()
cur.execute("SELECT name, priority FROM channels WHERE priority = 95")
print('priority=95 的頻道:')
for r in cur.fetchall():
    print(f'  {r[0]}: {r[1]}')

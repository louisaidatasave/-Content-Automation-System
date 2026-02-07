import sqlite3
conn = sqlite3.connect('data/ytauto.db')
cur = conn.cursor()

names = ['小Lin说', '老周横眉', 'Evelyn趣消费', '曲博科技教室 Dr. J Class', '艾森 Essen']

print('這 5 個頻道目前的 priority:')
for name in names:
    cur.execute("SELECT priority FROM channels WHERE name = ?", (name,))
    row = cur.fetchone()
    if row:
        print(f'  {name}: {row[0]}')
    else:
        print(f'  {name}: 找不到')

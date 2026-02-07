import sqlite3
conn = sqlite3.connect('data/ytauto.db')
cur = conn.cursor()

cur.execute("UPDATE channels SET priority = 95 WHERE name LIKE '%Evelyn%'")
conn.commit()
print(f'Updated: {cur.rowcount} row(s)')

# 確認
cur.execute("SELECT name, priority FROM channels WHERE name LIKE '%Evelyn%'")
for r in cur.fetchall():
    print(f'  {r[0]}: priority={r[1]}')

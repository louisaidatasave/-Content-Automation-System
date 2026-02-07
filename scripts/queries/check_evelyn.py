import sqlite3
conn = sqlite3.connect('data/ytauto.db')
cur = conn.cursor()

cur.execute("SELECT channel_id, name, priority, category FROM channels WHERE name LIKE '%Evelyn%'")
for r in cur.fetchall():
    print(f'Channel: {r[1]}')
    print(f'  ID: {r[0]}')
    print(f'  Priority: {r[2]}')
    print(f'  Category: {r[3]}')

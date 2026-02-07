import sqlite3
conn = sqlite3.connect('data/ytauto.db')
cur = conn.cursor()

# 查看 pending 任務的 priority 分布
cur.execute('''
    SELECT q.priority, COUNT(*) as cnt
    FROM download_queue q
    WHERE q.status = 'pending'
    GROUP BY q.priority
    ORDER BY q.priority DESC
''')
print('pending 任務的 priority 分布:')
for r in cur.fetchall():
    print(f'  priority={r[0]}: {r[1]} 筆')

# 查看前 10 個 pending 任務
print()
cur.execute('''
    SELECT q.priority, c.name, v.title
    FROM download_queue q
    JOIN video_archive v ON q.video_id = v.video_id
    LEFT JOIN channels c ON v.channel_id = c.channel_id
    WHERE q.status = 'pending'
    ORDER BY q.priority DESC
    LIMIT 10
''')
print('前 10 個 pending 任務 (按 DB priority):')
for r in cur.fetchall():
    title = (r[2] or '')[:40]
    print(f'  [{r[0]}] {r[1]}: {title}')

import sqlite3
conn = sqlite3.connect('data/ytauto.db')
cur = conn.cursor()

# 查看 priority=95 頻道的 pending 任務
print('priority=95 頻道的 pending 任務:')
cur.execute('''
    SELECT c.name, c.priority, COUNT(*) as pending_count
    FROM download_queue q
    JOIN video_archive v ON q.video_id = v.video_id
    JOIN channels c ON v.channel_id = c.channel_id
    WHERE c.priority = 95 AND q.status = 'pending'
    GROUP BY c.channel_id
''')
for r in cur.fetchall():
    print(f'  {r[0]} (priority={r[1]}): {r[2]} pending')

# 查看正在下載的任務
print()
print('正在下載 (processing):')
cur.execute('''
    SELECT c.name, c.priority, v.title
    FROM download_queue q
    JOIN video_archive v ON q.video_id = v.video_id
    LEFT JOIN channels c ON v.channel_id = c.channel_id
    WHERE q.status = 'processing'
''')
for r in cur.fetchall():
    title = (r[2] or '')[:40]
    print(f'  [{r[1]}] {r[0]}: {title}')

# 查看 download_queue 中的 priority 欄位
print()
print('download_queue 中 priority=95 頻道的任務 priority 值:')
cur.execute('''
    SELECT q.video_id, q.priority as queue_priority, c.priority as channel_priority, c.name
    FROM download_queue q
    JOIN video_archive v ON q.video_id = v.video_id
    JOIN channels c ON v.channel_id = c.channel_id
    WHERE c.priority = 95 AND q.status = 'pending'
    LIMIT 5
''')
for r in cur.fetchall():
    print(f'  {r[3]}: queue_priority={r[1]}, channel_priority={r[2]}')

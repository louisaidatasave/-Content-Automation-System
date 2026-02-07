import sqlite3
conn = sqlite3.connect('data/ytauto.db')
cur = conn.cursor()

channels_95 = ['小Lin说', '老周横眉', 'Evelyn趣消费', '曲博科技教室 Dr. J Class', '艾森 Essen']

print('priority=95 頻道詳細狀態:')
print('=' * 60)

for name in channels_95:
    cur.execute("SELECT channel_id FROM channels WHERE name = ?", (name,))
    row = cur.fetchone()
    if not row:
        print(f'{name}: 找不到頻道')
        continue
    
    ch_id = row[0]
    
    # video_archive 中有多少影片
    cur.execute("SELECT COUNT(*) FROM video_archive WHERE channel_id = ?", (ch_id,))
    archive_count = cur.fetchone()[0]
    
    # download_queue 中各狀態數量
    cur.execute('''
        SELECT q.status, COUNT(*)
        FROM download_queue q
        JOIN video_archive v ON q.video_id = v.video_id
        WHERE v.channel_id = ?
        GROUP BY q.status
    ''', (ch_id,))
    status_counts = dict(cur.fetchall())
    
    print(f'{name}:')
    print(f'  video_archive: {archive_count} 筆')
    print(f'  download_queue: pending={status_counts.get("pending", 0)}, completed={status_counts.get("completed", 0)}, processing={status_counts.get("processing", 0)}')
    print()

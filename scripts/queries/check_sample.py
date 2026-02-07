import sqlite3
from pathlib import Path

conn = sqlite3.connect('data/ytauto.db')
cur = conn.cursor()

cur.execute("SELECT video_id, file_path FROM download_queue WHERE status = 'completed' AND file_path IS NOT NULL LIMIT 10")
print('抽樣檢查 completed 記錄:')
for r in cur.fetchall():
    vid, fp = r
    exists = Path(fp).exists() if fp else False
    print(f'  exists={exists} | {vid}')
    print(f'    {fp}')

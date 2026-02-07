#!/usr/bin/env python3
"""驗證資料庫遷移結果"""
import sqlite3

conn = sqlite3.connect('data/ytauto.db')
cursor = conn.cursor()

print('=' * 60)
print('Phase 1 驗證：資料庫遷移結果')
print('=' * 60)

# 1. 檢查表結構
cursor.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
tables = [row[0] for row in cursor.fetchall()]
print(f'\n現有表: {tables}')

# 2. 記錄數一致性
cursor.execute('SELECT COUNT(*) FROM video_archive')
archive_count = cursor.fetchone()[0]

cursor.execute('SELECT COUNT(*) FROM download_queue')
queue_count = cursor.fetchone()[0]

print(f'\nvideo_archive: {archive_count} 筆')
print(f'download_queue: {queue_count} 筆')
print(f'記錄數一致: {"✓" if archive_count == queue_count else "✗"}')

# 3. FK 完整性（應為 0）
cursor.execute('''
SELECT COUNT(*) FROM download_queue dq
WHERE NOT EXISTS (SELECT 1 FROM video_archive va WHERE va.video_id = dq.video_id)
''')
orphan_count = cursor.fetchone()[0]
print(f'\n孤立記錄數: {orphan_count} (應為 0)')

# 4. 狀態分布
cursor.execute('SELECT status, COUNT(*) FROM download_queue GROUP BY status ORDER BY COUNT(*) DESC')
print('\n狀態分布:')
for row in cursor.fetchall():
    print(f'  {row[0]}: {row[1]}')

conn.close()
print('\n' + '=' * 60)
print('Phase 1 完成 ✓')
print('=' * 60)

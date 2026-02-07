"""檢查嵌套路徑問題"""
from pathlib import Path
import sqlite3

project_root = Path(__file__).parent.parent.parent
db_path = project_root / 'data' / 'ytauto.db'

conn = sqlite3.connect(db_path)
cursor = conn.cursor()

print("=" * 80)
print("嵌套路徑深度分析")
print("=" * 80)

# 1. 統計路徑類型
cursor.execute("""
    SELECT 
        CASE 
            WHEN file_path LIKE '%downloads%downloads%' THEN 'nested'
            ELSE 'correct'
        END as path_type,
        COUNT(*) as count
    FROM download_queue 
    WHERE status = 'completed' AND file_path IS NOT NULL AND file_path != ''
    GROUP BY path_type
""")

print("\n【已完成下載的路徑統計】")
for row in cursor.fetchall():
    print(f"  {row[0]}: {row[1]} 個")

# 2. 檢查嵌套路徑的檔案
cursor.execute("""
    SELECT video_id, file_path 
    FROM download_queue 
    WHERE status = 'completed' 
    AND file_path LIKE '%downloads%downloads%'
    LIMIT 20
""")

nested_files = cursor.fetchall()
print(f"\n【嵌套路徑的已完成檔案】(共 {len(nested_files)} 個樣本)")

existing_count = 0
missing_count = 0

for video_id, file_path in nested_files:
    if file_path:
        exists = Path(file_path).exists()
        if exists:
            existing_count += 1
        else:
            missing_count += 1
        status = "✓ 存在" if exists else "✗ 不存在"
        print(f"  {status} | {video_id} | {file_path[:70]}...")

# 3. 檢查實際檔案系統
print("\n【檔案系統分析】")

correct_temp = project_root / 'downloads' / '.temp'
nested_temp = project_root / 'downloads' / 'downloads' / '.temp'
nested_downloads = project_root / 'downloads' / 'downloads'

print(f"\n正確的 .temp 目錄: {correct_temp}")
print(f"  存在: {correct_temp.exists()}")
if correct_temp.exists():
    items = list(correct_temp.rglob('*'))
    files = [p for p in items if p.is_file()]
    total_size = sum(f.stat().st_size for f in files)
    print(f"  檔案數: {len(files)}, 大小: {total_size / 1024 / 1024:.2f} MB")

print(f"\n嵌套的 downloads 目錄: {nested_downloads}")
print(f"  存在: {nested_downloads.exists()}")
if nested_downloads.exists():
    subdirs = [p for p in nested_downloads.iterdir() if p.is_dir()]
    print(f"  子目錄: {[p.name for p in subdirs]}")

print(f"\n嵌套的 .temp 目錄: {nested_temp}")
print(f"  存在: {nested_temp.exists()}")
if nested_temp.exists():
    items = list(nested_temp.rglob('*'))
    files = [p for p in items if p.is_file()]
    total_size = sum(f.stat().st_size for f in files)
    print(f"  檔案數: {len(files)}, 大小: {total_size / 1024 / 1024:.2f} MB")
    
    # 檢查是否有完整的影片檔案
    video_exts = ['.mp4', '.mkv', '.webm', '.mp3', '.m4a']
    video_files = [f for f in files if f.suffix.lower() in video_exts]
    print(f"  完整影片檔案: {len(video_files)} 個")
    
    # 檢查是否有分片檔案
    frag_files = [f for f in files if 'Frag' in f.name or '.part' in f.name]
    print(f"  分片/暫存檔案: {len(frag_files)} 個")

conn.close()

print("\n" + "=" * 80)
print("分析完成")
print("=" * 80)

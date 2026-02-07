"""深度分析嵌套路徑問題的影響"""
from pathlib import Path
import sqlite3

project_root = Path(__file__).parent.parent.parent
db_path = project_root / 'data' / 'ytauto.db'
nested_temp = project_root / 'downloads' / 'downloads' / '.temp'

conn = sqlite3.connect(db_path)
cursor = conn.cursor()

print("=" * 80)
print("深度分析：嵌套路徑問題的影響")
print("=" * 80)

# 1. 資料庫中標記為 completed 但路徑在嵌套目錄的檔案
cursor.execute("""
    SELECT COUNT(*) FROM download_queue 
    WHERE status = 'completed' 
    AND file_path LIKE '%downloads%downloads%'
""")
db_nested_completed = cursor.fetchone()[0]

# 2. 資料庫中標記為 completed 且路徑正確的檔案
cursor.execute("""
    SELECT COUNT(*) FROM download_queue 
    WHERE status = 'completed' 
    AND file_path NOT LIKE '%downloads%downloads%'
    AND file_path IS NOT NULL AND file_path != ''
""")
db_correct_completed = cursor.fetchone()[0]

print(f"\n【資料庫統計】")
print(f"  正確路徑的已完成: {db_correct_completed} 個")
print(f"  嵌套路徑的已完成: {db_nested_completed} 個")
print(f"  嵌套比例: {db_nested_completed / (db_correct_completed + db_nested_completed) * 100:.1f}%")

# 3. 檔案系統中嵌套目錄的實際檔案
print(f"\n【嵌套目錄檔案系統分析】")
print(f"  路徑: {nested_temp}")

if nested_temp.exists():
    # 統計各類檔案
    all_files = list(nested_temp.rglob('*'))
    files_only = [f for f in all_files if f.is_file()]
    
    video_exts = ['.mp4', '.mkv', '.webm', '.avi', '.mov']
    audio_exts = ['.mp3', '.m4a', '.flac', '.wav', '.opus']
    temp_patterns = ['.part', '.temp', 'Frag', '.ytdl']
    
    video_files = [f for f in files_only if f.suffix.lower() in video_exts and not any(p in f.name for p in temp_patterns)]
    audio_files = [f for f in files_only if f.suffix.lower() in audio_exts and not any(p in f.name for p in temp_patterns)]
    temp_files = [f for f in files_only if any(p in f.name for p in temp_patterns)]
    other_files = [f for f in files_only if f not in video_files and f not in audio_files and f not in temp_files]
    
    def safe_size(files):
        total = 0
        for f in files:
            try:
                total += f.stat().st_size
            except:
                pass
        return total / 1024 / 1024 / 1024
    
    video_size = safe_size(video_files)
    audio_size = safe_size(audio_files)
    temp_size = safe_size(temp_files)
    
    print(f"\n  完整影片檔案: {len(video_files)} 個 ({video_size:.2f} GB)")
    print(f"  完整音訊檔案: {len(audio_files)} 個 ({audio_size:.2f} GB)")
    print(f"  暫存/分片檔案: {len(temp_files)} 個 ({temp_size:.2f} GB)")
    print(f"  其他檔案: {len(other_files)} 個")
    print(f"  總計: {len(files_only)} 個檔案, {(video_size + audio_size + temp_size):.2f} GB")
    
    # 4. 檢查這些完整檔案是否在資料庫中有記錄
    print(f"\n【完整檔案與資料庫對照】")
    
    # 從檔名提取 video_id (格式: title [video_id].ext)
    import re
    video_id_pattern = re.compile(r'\[([a-zA-Z0-9_-]{11})\]')
    
    matched_in_db = 0
    not_in_db = 0
    
    for vf in video_files[:100]:  # 檢查前 100 個
        match = video_id_pattern.search(vf.name)
        if match:
            vid = match.group(1)
            cursor.execute("SELECT status FROM download_queue WHERE video_id = ?", (vid,))
            result = cursor.fetchone()
            if result:
                matched_in_db += 1
            else:
                not_in_db += 1
    
    print(f"  抽樣 100 個完整影片檔案:")
    print(f"    在資料庫中有記錄: {matched_in_db} 個")
    print(f"    資料庫中無記錄: {not_in_db} 個")

# 5. 問題影響評估
print(f"\n【問題影響評估】")
print(f"""
  1. 已完成下載的影片:
     - 257 個檔案被存到嵌套路徑 (downloads/downloads/.temp/)
     - 這些檔案實際存在，但路徑不正確
     - 影響: 檔案管理混亂，但影片本身完整可用

  2. 下載失敗的影片:
     - 21 次 [Errno 2] 錯誤 (目錄不存在)
     - 100+ 次 [WinError 5] 錯誤 (檔案鎖定)
     - 影響: 這些影片需要重新下載

  3. 磁碟空間浪費:
     - 嵌套 .temp 目錄佔用 ~221 GB
     - 其中包含 {len(temp_files) if nested_temp.exists() else 0} 個暫存檔案
     - 影響: 需要清理暫存檔案

  4. 資料庫路徑不一致:
     - 257 個記錄的 file_path 指向嵌套路徑
     - 影響: 如果移動檔案，需要更新資料庫
""")

conn.close()

print("=" * 80)
print("分析完成")
print("=" * 80)

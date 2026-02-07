"""
精確驗證 completed 記錄
"""
import sqlite3
from pathlib import Path
import sys

DB_PATH = Path("data/ytauto.db")
DOWNLOADS_ROOT = Path("downloads")

def find_video_file(video_id: str) -> bool:
    """精確搜尋影片檔案"""
    extensions = ['.mp4', '.mkv', '.webm', '.mp3', '.m4a', '.flac']
    
    for ext in extensions:
        # 搜尋 [video_id].ext 格式
        for f in DOWNLOADS_ROOT.glob(f"**/*[{video_id}]{ext}"):
            if '.temp' not in str(f):
                return True
    return False

def main():
    fix_mode = '--fix' in sys.argv
    
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    
    cur.execute("SELECT video_id FROM download_queue WHERE status = 'completed'")
    rows = cur.fetchall()
    
    print(f"總共 {len(rows)} 筆 completed 記錄")
    print("正在驗證...")
    
    exists_count = 0
    missing = []
    
    for i, (video_id,) in enumerate(rows):
        if find_video_file(video_id):
            exists_count += 1
        else:
            missing.append(video_id)
        
        if (i + 1) % 500 == 0:
            print(f"  已檢查 {i+1}/{len(rows)}...")
    
    print()
    print(f"檔案存在: {exists_count}")
    print(f"檔案不存在: {len(missing)}")
    
    if missing and len(missing) <= 20:
        print(f"\n缺失的 video_id:")
        for vid in missing:
            print(f"  {vid}")
    
    if missing:
        print(f"\n需要重置: {len(missing)} 筆")
        
        if fix_mode:
            placeholders = ','.join(['?' for _ in missing])
            cur.execute(f"""
                UPDATE download_queue 
                SET status = 'pending', file_path = NULL, file_size = NULL,
                    completed_at = NULL, retry_count = 0, error_message = NULL
                WHERE video_id IN ({placeholders})
            """, missing)
            conn.commit()
            print(f"✓ 已重置 {len(missing)} 筆")
        else:
            print("使用 --fix 執行修復")
    
    conn.close()

if __name__ == "__main__":
    main()

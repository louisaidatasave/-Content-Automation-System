"""
驗證 completed 記錄的檔案是否存在
- 掃描所有 status='completed' 的記錄
- 檢查 file_path 是否存在
- 不存在的改為 pending 重新下載

使用方式:
    python scripts/verify_completed_files.py          # 預覽模式（不修改）
    python scripts/verify_completed_files.py --fix    # 修復模式（修改資料庫）
"""

import sqlite3
import sys
from pathlib import Path

# 資料庫路徑
DB_PATH = Path(__file__).parent.parent / "data" / "ytauto.db"
DOWNLOADS_ROOT = Path(__file__).parent.parent / "downloads"


def verify_completed_files(fix_mode: bool = False):
    """驗證 completed 記錄的檔案是否存在"""
    
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()
    
    # 查詢所有 completed 記錄
    cur.execute("""
        SELECT dq.video_id, dq.file_path, va.title, c.name as channel_name
        FROM download_queue dq
        LEFT JOIN video_archive va ON dq.video_id = va.video_id
        LEFT JOIN channels c ON va.channel_id = c.channel_id
        WHERE dq.status = 'completed'
    """)
    
    rows = cur.fetchall()
    total = len(rows)
    
    print(f"=" * 70)
    print(f"驗證 completed 記錄")
    print(f"=" * 70)
    print(f"總共 {total} 筆 completed 記錄")
    print()
    
    missing = []
    exists = []
    
    for row in rows:
        video_id = row['video_id']
        file_path = row['file_path']
        title = row['title'] or video_id
        channel = row['channel_name'] or 'Unknown'
        
        # 在 downloads 目錄搜尋實際檔案（排除 .temp）
        found = False
        for f in DOWNLOADS_ROOT.glob(f"**/*[{video_id}].*"):
            # 排除 .temp 目錄
            if '.temp' in str(f):
                continue
            if f.suffix.lower() in ['.mp4', '.mkv', '.webm', '.mp3', '.m4a']:
                exists.append(video_id)
                found = True
                break
        
        if not found:
            missing.append({
                'video_id': video_id,
                'file_path': file_path or 'NULL',
                'title': title,
                'channel': channel
            })
    
    # 統計結果
    print(f"檔案存在: {len(exists)} 筆")
    print(f"檔案不存在: {len(missing)} 筆")
    print()
    
    # 顯示缺失的檔案
    if missing:
        print(f"-" * 70)
        print(f"缺失檔案列表 (前 20 筆):")
        print(f"-" * 70)
        for i, item in enumerate(missing[:20]):
            print(f"{i+1}. [{item['video_id']}] {item['channel']}")
            print(f"   {item['title'][:50]}...")
            print()
    
    # 修復模式
    need_fix = missing
    if need_fix:
        print()
        print(f"=" * 70)
        print(f"需要重置: {len(need_fix)} 筆")
        print(f"=" * 70)
        
        if fix_mode:
            print("執行修復...")
            video_ids = [item['video_id'] for item in need_fix]
            
            # 批量更新
            placeholders = ','.join(['?' for _ in video_ids])
            cur.execute(f"""
                UPDATE download_queue 
                SET status = 'pending',
                    file_path = NULL,
                    file_size = NULL,
                    completed_at = NULL,
                    retry_count = 0,
                    error_message = NULL
                WHERE video_id IN ({placeholders})
            """, video_ids)
            
            conn.commit()
            print(f"✓ 已重置 {len(video_ids)} 筆記錄為 pending")
        else:
            print()
            print("預覽模式 - 不修改資料庫")
            print("使用 --fix 參數執行修復:")
            print("  python scripts/verify_completed_files.py --fix")
    else:
        print()
        print("✓ 所有 completed 記錄的檔案都存在，無需修復")
    
    conn.close()


def main():
    fix_mode = '--fix' in sys.argv
    
    if fix_mode:
        print("⚠️  修復模式 - 將修改資料庫")
        print()
    
    verify_completed_files(fix_mode)


if __name__ == "__main__":
    main()

"""
快速測試：只測試修正後的檔案搜尋功能
"""

import sys
from pathlib import Path

# 添加路徑
project_root = Path(__file__).parent.parent
src_path = project_root / "src"
sys.path.insert(0, str(project_root))
sys.path.insert(0, str(src_path))

sys.stdout.reconfigure(encoding="utf-8")

print("=" * 60)
print("測試：修正後的檔案搜尋功能")
print("=" * 60)

# 測試數據
test_cases = [
    ("826wjH_E86A", "downloads/科技"),
    ("AT4b9kLtQCQ", "downloads/科技"),
    ("crcGY037P6A", "downloads/財經投資"),
]

supported_extensions = [
    ".mp4",
    ".mkv",
    ".webm",
    ".avi",
    ".mov",
    ".mp3",
    ".m4a",
    ".flac",
    ".wav",
    ".opus",
    ".aac",
]

for video_id, search_dir in test_cases:
    print(f"\n測試 video_id: {video_id}")
    print(f"搜尋目錄: {search_dir}")

    output_dir = Path(search_dir)
    if not output_dir.exists():
        print(f"  ❌ 目錄不存在")
        continue

    # 使用修正後的 pattern
    pattern = f"**/*{video_id}*"
    print(f"  搜尋 pattern: {pattern}")

    found = False
    for file in output_dir.glob(pattern):
        if file.suffix.lower() in supported_extensions:
            if f"[{video_id}]" in file.name:
                print(f"  ✅ 找到檔案:")
                print(f"     {file}")
                found = True
                break

    if not found:
        print(f"  ❌ 找不到檔案")

print("\n" + "=" * 60)
print("測試完成")
print("=" * 60)

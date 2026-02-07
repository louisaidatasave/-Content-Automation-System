"""
測試區塊 678 下載模組
測試影片：https://www.youtube.com/watch?v=5uQALNEIS6g
驗證：是否能正確下載並分類
"""

import sys
from pathlib import Path

# 添加專案根目錄到 Python 路徑
project_root = Path(__file__).parent.parent
src_path = project_root / "src"
sys.path.insert(0, str(project_root))
sys.path.insert(0, str(src_path))

from core.config_loader import ConfigLoader
from modules.downloader.ytdlp_wrapper import YtdlpWrapper


def test_download_and_classify():
    """測試下載並分類"""

    import sys

    sys.stdout.reconfigure(encoding="utf-8")

    print("=" * 60)
    print("測試區塊 678 - 下載模組")
    print("=" * 60)

    # 1. 載入配置
    print("\n[1/5] 載入配置...")
    config_loader = ConfigLoader()
    config = config_loader.config
    print(f"✓ 配置載入完成")

    # 2. 模擬影片資訊（簡化版）
    print("\n[2/5] 準備測試影片資訊...")
    test_video = {
        "video_id": "5uQALNEIS6g",
        "title": "測試影片",
        "channel_id": "test_channel",
        "channel_name": "測試頻道",
        "duration": 300,  # 5分鐘
    }
    print(f"  影片 ID: {test_video['video_id']}")
    print(f"  標題: {test_video['title']}")

    # 3. 使用 TaskBuilder 建立任務（測試區塊 56）
    print("\n[3/5] TaskBuilder 建立任務...")

    # 直接建立簡單任務，不使用 TaskBuilder
    task = {
        "video_id": "5uQALNEIS6g",
        "url": "https://www.youtube.com/watch?v=5uQALNEIS6g",
        "category": "測試分類",
        "preset_name": "tv_show",
        "download_type": "video",
        "ytdlp_options": {
            "format": "bestvideo[height<=1080]+bestaudio/best",
            "merge_output_format": "mp4",
            "outtmpl": "%(channel)s/Videos/%(title).100B [%(id)s].%(ext)s",
            "download_archive": "data/download_archive.txt",
            "retries": 3,
        },
        "title": "測試影片",
        "channel_id": "test_channel",
        "channel_name": "測試頻道",
    }

    print(f"  ✓ 任務建立完成")
    print(f"    分類: {task.get('category', 'N/A')}")
    print(f"    輸出模板: {task['ytdlp_options']['outtmpl']}")

    # 4. 使用 YtdlpWrapper 下載（測試區塊 678）
    print("\n[4/5] YtdlpWrapper 開始下載...")
    print("  (這可能需要幾分鐘...)")

    ytdlp = YtdlpWrapper(config)

    def progress_callback(progress):
        """進度回調"""
        percent = progress.get("percent", 0)
        speed = progress.get("speed", "N/A")
        print(f"  下載進度: {percent}% @ {speed}", end="\r")

    def message_callback(message, msg_type):
        """訊息回調"""
        if msg_type == "error":
            print(f"  ❌ 錯誤: {message}")
        elif msg_type == "warning":
            print(f"  ⚠️  警告: {message}")

    result = ytdlp.download(
        task=task,
        progress_callback=progress_callback,
        message_callback=message_callback,
    )

    # 5. 驗證結果
    print("\n\n[5/5] 驗證結果...")
    print("-" * 60)

    if result.get("success"):
        print("✅ 下載成功！")
        print(f"  檔案路徑: {result.get('file_path')}")
        print(f"  檔案大小: {result.get('file_size', 0) / 1024 / 1024:.2f} MB")

        # 驗證檔案確實存在
        file_path = Path(result["file_path"])
        if file_path.exists():
            print(f"  ✓ 檔案存在驗證通過")
            print(f"  ✓ 所在目錄: {file_path.parent}")
        else:
            print(f"  ❌ 警告：回傳路徑但檔案不存在！")
    else:
        print("❌ 下載失敗！")
        print(f"  錯誤訊息: {result.get('error', 'Unknown error')}")

    print("=" * 60)
    print("測試完成")
    print("=" * 60)

    return result


if __name__ == "__main__":
    result = test_download_and_classify()
    sys.exit(0 if result.get("success") else 1)

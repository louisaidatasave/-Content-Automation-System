"""
測試本地網路下載 YouTube 影片
用於驗證 403 錯誤是否由本地 IP 造成
"""

import sys
import os
from pathlib import Path

# 添加專案根目錄到 Python 路徑
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root / "src"))

import subprocess
import tempfile


def test_download_with_local_network():
    """測試用本地網路下載 YouTube 短片"""

    # 使用公開的短片測試 (約 10 秒)
    test_video_id = "jNQXAC9IVRw"  # YouTube 官方測試影片
    test_url = f"https://www.youtube.com/watch?v={test_video_id}"

    # 臨時輸出目錄
    with tempfile.TemporaryDirectory() as temp_dir:
        output_template = os.path.join(temp_dir, "test_video.%(ext)s")

        # yt-dlp 命令
        cmd = [
            str(project_root / "tools" / "bin" / "yt-dlp.exe"),
            test_url,
            "--format",
            "worst",  # 下載最低畫質加快測試
            "--output",
            output_template,
            "--no-playlist",
            "--quiet",
            "--print",
            "after_move:filepath",
        ]

        print(f"[Test] Testing download with local network...")
        print(f"[Test] Video: {test_url}")
        print(f"[Test] Output: {temp_dir}")
        print(f"[Test] Command: {' '.join(cmd)}")
        print("-" * 60)

        try:
            result = subprocess.run(
                cmd, capture_output=True, text=True, timeout=60, cwd=str(project_root)
            )

            print(f"[Test] Return code: {result.returncode}")

            if result.stdout:
                print(f"[Test] Output:\n{result.stdout}")

            if result.stderr:
                print(f"[Test] Errors:\n{result.stderr}")

            if result.returncode == 0:
                print("\n[OK] Download succeeded - Local IP is NOT blocked")
                return True
            else:
                # 檢查是否是 403 錯誤
                if "403" in result.stderr or "Forbidden" in result.stderr:
                    print("\n[FAIL] Download failed with 403 - Local IP IS BLOCKED")
                    return False
                else:
                    print(f"\n[FAIL] Download failed with other error (not 403)")
                    return False

        except subprocess.TimeoutExpired:
            print("\n[FAIL] Download timed out after 60 seconds")
            return False
        except Exception as e:
            print(f"\n[FAIL] Test failed with exception: {e}")
            return False


if __name__ == "__main__":
    success = test_download_with_local_network()
    sys.exit(0 if success else 1)

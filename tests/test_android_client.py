"""
測試使用 Android client 下載是否能避免 403 SABR 錯誤
"""

import sys
import os
from pathlib import Path

project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root / "src"))

import subprocess
import tempfile


def test_android_client():
    """測試用 Android client 下載之前失敗的影片"""

    # 使用之前 403 的影片
    test_video_id = "M3WUgBi-1lQ"
    test_url = f"https://www.youtube.com/watch?v={test_video_id}"

    with tempfile.TemporaryDirectory() as temp_dir:
        output_template = os.path.join(temp_dir, "test_video.%(ext)s")

        # 使用 Android client
        cmd = [
            str(project_root / "tools" / "bin" / "yt-dlp.exe"),
            test_url,
            "--extractor-args",
            "youtube:player_client=android",
            "--format",
            "worst",
            "--output",
            output_template,
            "--no-playlist",
        ]

        print(f"[Test] Testing Android client method...")
        print(f"[Test] Video: {test_url}")
        print(f"[Test] Command: {' '.join(cmd)}")
        print("-" * 60)

        try:
            result = subprocess.run(
                cmd, capture_output=True, text=True, timeout=120, cwd=str(project_root)
            )

            print(f"[Test] Return code: {result.returncode}")

            if result.stdout:
                print(f"[Test] Output:\n{result.stdout}")

            if result.stderr:
                print(f"[Test] Errors:\n{result.stderr}")

            # 檢查結果
            if result.returncode == 0:
                print("\n[OK] Android client download succeeded!")
                return True
            else:
                if "403" in result.stderr or "Forbidden" in result.stderr:
                    print("\n[FAIL] Still got 403 with Android client")
                elif "SABR" in result.stderr:
                    print("\n[FAIL] Still forced to use SABR")
                else:
                    print("\n[INFO] Failed with other error")
                return False

        except subprocess.TimeoutExpired:
            print("\n[FAIL] Timed out after 120 seconds")
            return False
        except Exception as e:
            print(f"\n[FAIL] Exception: {e}")
            return False


if __name__ == "__main__":
    success = test_android_client()
    sys.exit(0 if success else 1)

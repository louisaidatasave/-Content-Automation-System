# -*- coding: utf-8 -*-
"""
Test concurrent downloads with current node to reproduce Fragment 403 issue.
"""

import subprocess
import requests
import time
import threading
from pathlib import Path
from datetime import datetime


def get_current_node():
    """Get current Clash proxy node."""
    try:
        resp = requests.get("http://127.0.0.1:9090/proxies/PROXY", timeout=5)
        if resp.status_code == 200:
            return resp.json().get("now", "Unknown")
    except Exception as e:
        print(f"[ERROR] Cannot get current node: {e}")
    return "Unknown"


def download_video(video_url, output_path, thread_id):
    """Download a single video."""
    proxy_url = "http://127.0.0.1:7890"
    ytdlp_path = "tools/bin/yt-dlp.exe"

    start_time = datetime.now()
    print(f"[Thread-{thread_id}] Started at {start_time.strftime('%H:%M:%S')}")
    print(f"[Thread-{thread_id}] URL: {video_url}")

    cmd = [
        ytdlp_path,
        "--proxy",
        proxy_url,
        "--no-playlist",
        "--format",
        "best[height<=480]",  # Lower quality for faster test
        "--output",
        str(output_path),
        "--newline",
        video_url,
    ]

    result = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=300,  # 5 minutes timeout
    )

    end_time = datetime.now()
    duration = (end_time - start_time).total_seconds()

    # Analyze result
    stdout = result.stdout
    stderr = result.stderr
    combined = stdout + "\n" + stderr

    success = result.returncode == 0
    has_403 = "403" in combined and "Forbidden" in combined
    has_429 = "429" in combined or "Too Many Requests" in combined
    fragment_403_count = combined.count("403: Forbidden")

    return {
        "thread_id": thread_id,
        "success": success,
        "has_403": has_403,
        "has_429": has_429,
        "fragment_403_count": fragment_403_count,
        "duration": duration,
        "returncode": result.returncode,
        "stdout": stdout,
        "stderr": stderr,
    }


def main() -> int:
    # Test videos - using the one you provided plus another
    test_videos = [
        "https://www.youtube.com/watch?v=wO1VVhxcXe4",  # Your video
        "https://www.youtube.com/watch?v=eHvUOG7bDOY",  # Test video
    ]

    output_dir = Path("debug/test_downloads/concurrent")
    output_dir.mkdir(parents=True, exist_ok=True)

    print("=" * 80)
    print(" Concurrent Download Test - Reproduce Fragment 403 Issue")
    print("=" * 80)

    # Get current node
    current_node = get_current_node()
    print(f"\n[INFO] Current node: {current_node}")
    print(f"[INFO] Testing {len(test_videos)} concurrent downloads...")
    print(f"[INFO] Start time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    # Start concurrent downloads
    threads = []
    results = [None, None]

    def download_wrapper(idx, url):
        output_path = output_dir / f"video_{idx}.%(ext)s"
        results[idx] = download_video(url, output_path, idx + 1)

    print(f"\n{'=' * 80}")
    print(" Starting Concurrent Downloads...")
    print(f"{'=' * 80}\n")

    start_time = datetime.now()

    for i, video_url in enumerate(test_videos):
        thread = threading.Thread(target=download_wrapper, args=(i, video_url))
        thread.start()
        threads.append(thread)
        time.sleep(0.5)  # Small delay between starts

    # Wait for all threads to complete
    for thread in threads:
        thread.join()

    end_time = datetime.now()
    total_duration = (end_time - start_time).total_seconds()

    # Display results
    print(f"\n{'=' * 80}")
    print(" RESULTS")
    print(f"{'=' * 80}")

    print(f"\nNode: {current_node}")
    print(f"Total Duration: {total_duration:.1f}s")

    for i, result in enumerate(results):
        if result is None:
            print(f"\nThread-{i + 1}: ERROR - No result")
            continue

        print(f"\nThread-{result['thread_id']} ({test_videos[i]}):")
        print(f"  Status: {'SUCCESS' if result['success'] else 'FAILED'}")
        print(f"  Duration: {result['duration']:.1f}s")
        print(f"  Fragment 403 Count: {result['fragment_403_count']}")
        print(f"  Has 429 errors: {'YES' if result['has_429'] else 'NO'}")
        print(f"  Return code: {result['returncode']}")

        if result["fragment_403_count"] > 0:
            print(
                f"\n  [WARNING] Detected {result['fragment_403_count']} Fragment 403 errors!"
            )
            # Show sample of errors
            stderr_lines = result["stderr"].split("\n")
            fragment_errors = [
                line
                for line in stderr_lines
                if "403" in line and "fragment" in line.lower()
            ]
            if fragment_errors:
                print(f"  Sample errors (first 5):")
                for line in fragment_errors[:5]:
                    print(f"    {line[:100]}")

    # Conclusion
    print(f"\n{'=' * 80}")
    print(" CONCLUSION")
    print(f"{'=' * 80}\n")

    total_fragment_403 = sum(r["fragment_403_count"] for r in results if r)
    success_count = sum(1 for r in results if r and r["success"])
    fail_count = len(results) - success_count

    if total_fragment_403 > 100:
        print(f"[CRITICAL] High Fragment 403 count: {total_fragment_403}")
        print(f"  -> Concurrent downloads trigger YouTube rate limiting!")
        print(
            f"  -> Node '{current_node}' cannot handle {len(test_videos)} concurrent downloads"
        )
    elif total_fragment_403 > 10:
        print(f"[WARNING] Moderate Fragment 403 count: {total_fragment_403}")
        print(f"  -> Some rate limiting detected")
    else:
        print(f"[OK] Low Fragment 403 count: {total_fragment_403}")
        print(f"  -> Node handles concurrent downloads well")

    print(f"\nSuccess: {success_count}/{len(test_videos)}")
    print(f"Failed: {fail_count}/{len(test_videos)}")

    print(f"\n{'=' * 80}\n")

    return 0 if success_count == len(test_videos) else 1


if __name__ == "__main__":
    raise SystemExit(main())

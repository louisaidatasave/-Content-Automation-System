# -*- coding: utf-8 -*-
"""Test concurrent downloads with detailed error output."""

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

    cmd = [
        ytdlp_path,
        "--proxy", proxy_url,
        "--no-playlist",
        "--format", "best[height<=480]",
        "--output", str(output_path),
        video_url,
    ]

    result = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=300,
    )

    end_time = datetime.now()
    duration = (end_time - start_time).total_seconds()
    
    combined = result.stdout + "\n" + result.stderr
    
    return {
        "thread_id": thread_id,
        "success": result.returncode == 0,
        "duration": duration,
        "stderr": result.stderr,
    }


current_node = get_current_node()
print(f"Current node: {current_node}")
print(f"Starting 2 concurrent downloads at {datetime.now().strftime('%H:%M:%S')}...")
print("=" * 80)

test_videos = [
    "https://www.youtube.com/watch?v=wO1VVhxcXe4",
    "https://www.youtube.com/watch?v=eHvUOG7bDOY",
]

output_dir = Path("debug/test_downloads/concurrent")
output_dir.mkdir(parents=True, exist_ok=True)

results = [None, None]

def download_wrapper(idx, url):
    output_path = output_dir / f"video_{idx}.%(ext)s"
    results[idx] = download_video(url, output_path, idx + 1)

threads = []
for i, video_url in enumerate(test_videos):
    thread = threading.Thread(target=download_wrapper, args=(i, video_url))
    thread.start()
    threads.append(thread)
    time.sleep(0.5)

for thread in threads:
    thread.join()

print("\n" + "=" * 80)
print("RESULTS:")
print("=" * 80)

for i, result in enumerate(results):
    if result:
        print(f"\nThread-{result['thread_id']}:")
        print(f"  Success: {result['success']}")
        print(f"  Duration: {result['duration']:.1f}s")
        print(f"  Error output:")
        error_lines = result['stderr'].split('\n')[:10]
        for line in error_lines:
            if line.strip():
                print(f"    {line}")


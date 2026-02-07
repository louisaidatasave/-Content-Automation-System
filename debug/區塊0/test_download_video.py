# -*- coding: utf-8 -*-
"""
Actual download test for a single YouTube video with node switching.
"""

import subprocess
import requests
import time
from pathlib import Path


def get_current_node():
    """Get current Clash proxy node."""
    try:
        resp = requests.get("http://127.0.0.1:9090/proxies/PROXY", timeout=5)
        if resp.status_code == 200:
            return resp.json().get("now", "Unknown")
    except Exception as e:
        print(f"[ERROR] Cannot get current node: {e}")
    return "Unknown"


def get_available_nodes():
    """Get list of available Clash proxy nodes."""
    try:
        resp = requests.get("http://127.0.0.1:9090/proxies/PROXY", timeout=5)
        if resp.status_code == 200:
            data = resp.json()
            all_nodes = data.get("all", [])
            # Filter out non-proxy entries
            nodes = [n for n in all_nodes if n not in ["DIRECT", "REJECT", "GLOBAL"]]
            return nodes
    except Exception as e:
        print(f"[ERROR] Cannot get available nodes: {e}")
    return []


def switch_node(node_name):
    """Switch to a different Clash proxy node."""
    try:
        resp = requests.put(
            "http://127.0.0.1:9090/proxies/PROXY",
            json={"name": node_name},
            timeout=5,
        )
        if resp.status_code == 204:
            print(f"[OK] Switched to node: {node_name}")
            time.sleep(2)  # Wait for switch to take effect
            return True
        else:
            print(f"[FAIL] Switch failed with status {resp.status_code}")
    except Exception as e:
        print(f"[ERROR] Cannot switch node: {e}")
    return False


def test_download(url, output_path):
    """Test download with current node."""
    proxy_url = "http://127.0.0.1:7890"
    ytdlp_path = "tools/bin/yt-dlp.exe"

    cmd = [
        ytdlp_path,
        "--proxy",
        proxy_url,
        "--no-playlist",
        "--format",
        "best",
        "--output",
        str(output_path),
        url,
    ]

    result = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,  # Shorter timeout
    )

    # Analyze result
    stdout = result.stdout
    stderr = result.stderr
    combined = stdout + "\n" + stderr

    success = result.returncode == 0
    has_403 = "403" in combined and "Forbidden" in combined
    has_429 = "429" in combined or "Too Many Requests" in combined

    return {
        "success": success,
        "has_403": has_403,
        "has_429": has_429,
        "returncode": result.returncode,
        "stdout": stdout,
        "stderr": stderr,
    }


def main() -> int:
    url = "https://www.youtube.com/watch?v=eHvUOG7bDOY"
    output_dir = Path("debug/test_downloads")
    output_dir.mkdir(parents=True, exist_ok=True)

    print("=" * 80)
    print(" VPN Node Quality Test - Download Test with Node Switching")
    print("=" * 80)

    # Get current node
    current_node = get_current_node()
    print(f"\n[INFO] Current node: {current_node}")

    # Test 1: Current node
    print(f"\n{'=' * 80}")
    print(f" TEST 1: Download with CURRENT node ({current_node})")
    print(f"{'=' * 80}")

    output_path = output_dir / "test_current.%(ext)s"
    result1 = test_download(url, output_path)

    print(f"\nResult: {'SUCCESS' if result1['success'] else 'FAILED'}")
    print(f"  - HTTP 403 errors: {'YES' if result1['has_403'] else 'NO'}")
    print(f"  - HTTP 429 errors: {'YES' if result1['has_429'] else 'NO'}")

    if not result1["success"]:
        print("\n[stderr sample]")
        stderr_lines = result1["stderr"].split("\n")
        for line in stderr_lines[:20]:  # Show first 20 lines
            if "403" in line or "429" in line or "ERROR" in line:
                try:
                    safe_line = line.encode("ascii", errors="ignore").decode("ascii")
                    print(f"  {safe_line}")
                except:
                    pass

    # Get available nodes for switching
    available_nodes = get_available_nodes()
    if not available_nodes:
        print("\n[ERROR] Cannot get available nodes for switching test")
        return result1["returncode"]

    # Find a different node (prefer different region)
    other_nodes = [n for n in available_nodes if n != current_node]
    if not other_nodes:
        print("\n[INFO] No other nodes available for switching test")
        return result1["returncode"]

    # Pick a node from different region if possible
    test_node = None
    current_region = current_node.split("-")[0] if "-" in current_node else ""

    for node in other_nodes:
        node_region = node.split("-")[0] if "-" in node else ""
        if node_region and node_region != current_region:
            test_node = node
            break

    if not test_node:
        test_node = other_nodes[0]  # Just pick first available

    # Test 2: Different node
    print(f"\n{'=' * 80}")
    print(f" TEST 2: Download with DIFFERENT node ({test_node})")
    print(f"{'=' * 80}")

    if not switch_node(test_node):
        print("\n[ERROR] Failed to switch node, skipping Test 2")
        return result1["returncode"]

    output_path2 = output_dir / "test_switched.%(ext)s"
    result2 = test_download(url, output_path2)

    print(f"\nResult: {'SUCCESS' if result2['success'] else 'FAILED'}")
    print(f"  - HTTP 403 errors: {'YES' if result2['has_403'] else 'NO'}")
    print(f"  - HTTP 429 errors: {'YES' if result2['has_429'] else 'NO'}")

    if not result2["success"]:
        print("\n[stderr sample]")
        stderr_lines = result2["stderr"].split("\n")
        for line in stderr_lines[:20]:
            if "403" in line or "429" in line or "ERROR" in line:
                try:
                    safe_line = line.encode("ascii", errors="ignore").decode("ascii")
                    print(f"  {safe_line}")
                except:
                    pass

    # Summary
    print(f"\n{'=' * 80}")
    print(" SUMMARY")
    print(f"{'=' * 80}")
    print(f"\nNode 1 ({current_node}):")
    print(f"  Result: {'[OK] SUCCESS' if result1['success'] else '[FAIL] FAILED'}")
    print(f"  403 Errors: {'YES' if result1['has_403'] else 'NO'}")
    print(f"  429 Errors: {'YES' if result1['has_429'] else 'NO'}")

    print(f"\nNode 2 ({test_node}):")
    print(f"  Result: {'[OK] SUCCESS' if result2['success'] else '[FAIL] FAILED'}")
    print(f"  403 Errors: {'YES' if result2['has_403'] else 'NO'}")
    print(f"  429 Errors: {'YES' if result2['has_429'] else 'NO'}")

    print(f"\n{'=' * 80}")
    print(" CONCLUSION")
    print(f"{'=' * 80}")

    if result1["success"] and result2["success"]:
        print("\n[OK] Both nodes work fine")
        print("  -> VPN nodes are healthy")
        print("  -> Problem was temporary or already resolved")
    elif result1["success"] and not result2["success"]:
        print(f"\n[OK] Node 1 ({current_node}) works")
        print(f"[FAIL] Node 2 ({test_node}) has issues")
        print("  -> Stick with current node")
        print("  -> Node quality varies significantly")
    elif not result1["success"] and result2["success"]:
        print(f"\n[FAIL] Node 1 ({current_node}) has issues")
        print(f"[OK] Node 2 ({test_node}) works")
        print("  -> Switching nodes resolves the problem!")
        print("  -> System should auto-switch when 403/429 occurs")
    else:
        print("\n[FAIL] Both nodes failed")
        print("  -> Possible widespread YouTube throttling")
        print("  -> May need to try more nodes or wait")

    # Switch back to original node
    print(f"\n[INFO] Switching back to original node: {current_node}")
    switch_node(current_node)

    print(f"\n{'=' * 80}\n")

    return 0 if (result1["success"] or result2["success"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())

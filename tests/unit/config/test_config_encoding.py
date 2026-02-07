"""
測試配置檔案編碼問題
診斷 ConfigLoader UTF-8 錯誤
"""

import sys
import os

# 添加 src 到路徑
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from pathlib import Path
import yaml


def test_channels_file_exists():
    """測試 channels 檔案是否存在"""
    channels_dir = Path('config/channels')
    files = list(channels_dir.glob('channels_v*.yaml'))
    print(f"[TEST] Found {len(files)} channel files")
    for f in files:
        print(f"  - {f.name} ({f.stat().st_size} bytes)")
    assert len(files) > 0, "No channel files found"


def test_file_encoding_detection():
    """測試檔案編碼"""
    channels_dir = Path('config/channels')
    files = sorted(channels_dir.glob('channels_v*.yaml'), reverse=True)
    
    if not files:
        print("[TEST] No files to test")
        return
    
    latest = files[0]
    print(f"[TEST] Testing: {latest}")
    
    # 讀取前 100 bytes
    with open(latest, 'rb') as f:
        header = f.read(100)
    
    # 檢查 BOM
    has_utf8_bom = header[:3] == b'\xef\xbb\xbf'
    has_utf16_le_bom = header[:2] == b'\xff\xfe'
    has_utf16_be_bom = header[:2] == b'\xfe\xff'
    
    print(f"  UTF-8 BOM: {has_utf8_bom}")
    print(f"  UTF-16 LE BOM: {has_utf16_le_bom}")
    print(f"  UTF-16 BE BOM: {has_utf16_be_bom}")
    print(f"  First 20 bytes: {list(header[:20])}")


def test_utf8_read():
    """測試 UTF-8 讀取"""
    channels_dir = Path('config/channels')
    files = sorted(channels_dir.glob('channels_v*.yaml'), reverse=True)
    
    if not files:
        print("[TEST] No files to test")
        return
    
    latest = files[0]
    print(f"[TEST] UTF-8 read: {latest}")
    
    try:
        with open(latest, 'r', encoding='utf-8') as f:
            content = f.read()
        print(f"  ✓ Success: {len(content)} chars")
    except UnicodeDecodeError as e:
        print(f"  ✗ Failed: {e}")
        print(f"    Position: {e.start}-{e.end}")
        
        # 讀取問題位置附近的 bytes
        with open(latest, 'rb') as f:
            f.seek(max(0, e.start - 10))
            context = f.read(30)
        print(f"    Context bytes: {list(context)}")


def test_yaml_parse():
    """測試 YAML 解析"""
    channels_dir = Path('config/channels')
    files = sorted(channels_dir.glob('channels_v*.yaml'), reverse=True)
    
    if not files:
        print("[TEST] No files to test")
        return
    
    latest = files[0]
    print(f"[TEST] YAML parse: {latest}")
    
    try:
        with open(latest, 'r', encoding='utf-8') as f:
            data = yaml.safe_load(f)
        
        categories = data.get('categories', [])
        total_channels = sum(len(c.get('channels', [])) for c in categories)
        
        print(f"  ✓ Success")
        print(f"    Categories: {len(categories)}")
        print(f"    Total channels: {total_channels}")
    except Exception as e:
        print(f"  ✗ Failed: {e}")


def test_config_loader():
    """測試 ConfigLoader 類別"""
    print("[TEST] ConfigLoader")
    
    try:
        from modules.queue.config_loader import ConfigLoader
        
        loader = ConfigLoader('./config')
        config = loader.load_channels_config()
        
        if config:
            categories = config.get('categories', [])
            print(f"  ✓ Success: {len(categories)} categories")
        else:
            print("  ✗ Failed: Empty config returned")
    except Exception as e:
        print(f"  ✗ Failed: {e}")


def test_find_bad_bytes():
    """找出檔案中的問題 bytes"""
    channels_dir = Path('config/channels')
    files = sorted(channels_dir.glob('channels_v*.yaml'), reverse=True)
    
    if not files:
        print("[TEST] No files to test")
        return
    
    latest = files[0]
    print(f"[TEST] Scanning for bad bytes: {latest}")
    
    with open(latest, 'rb') as f:
        content = f.read()
    
    # 嘗試逐段解碼找出問題位置
    chunk_size = 1000
    bad_positions = []
    
    for i in range(0, len(content), chunk_size):
        chunk = content[i:i+chunk_size]
        try:
            chunk.decode('utf-8')
        except UnicodeDecodeError as e:
            bad_pos = i + e.start
            bad_positions.append(bad_pos)
            print(f"  Bad byte at position {bad_pos}: {content[bad_pos:bad_pos+5]}")
    
    if not bad_positions:
        print("  ✓ No bad bytes found")
    else:
        print(f"  ✗ Found {len(bad_positions)} bad positions")


if __name__ == '__main__':
    # 切換到 YTAUTO_V2 目錄
    os.chdir(os.path.join(os.path.dirname(__file__), '..'))
    
    print("=" * 60)
    print("Config Encoding Diagnostic Tests")
    print("=" * 60)
    print()
    
    test_channels_file_exists()
    print()
    
    test_file_encoding_detection()
    print()
    
    test_utf8_read()
    print()
    
    test_yaml_parse()
    print()
    
    test_find_bad_bytes()
    print()
    
    test_config_loader()
    print()
    
    print("=" * 60)
    print("Tests completed")
    print("=" * 60)

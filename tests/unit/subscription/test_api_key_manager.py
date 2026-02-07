"""
測試 API Key Manager - API Key 輪替管理器
"""

import json
import tempfile
from pathlib import Path
from unittest.mock import patch, mock_open

import sys
sys.path.insert(0, str(Path(__file__).parent.parent.parent / 'src'))

from modules.subscription.api_key_manager import APIKeyManager


def test_load_api_keys():
    """測試載入 API Keys"""
    config_data = {
        "api_keys": ["key1", "key2", "key3"],
        "current_index": 0,
        "rotation_enabled": True,
        "quota_limit_per_key": 10000
    }
    
    with patch('pathlib.Path.exists', return_value=True):
        with patch('builtins.open', mock_open(read_data=json.dumps(config_data))):
            manager = APIKeyManager()
            
            assert manager.get_key_count() == 3
            assert manager.has_keys() == True
            assert manager.get_current_key() == "key1"


def test_rotate_key():
    """測試 Key 輪替"""
    config_data = {
        "api_keys": ["key1", "key2", "key3"],
        "current_index": 0,
        "rotation_enabled": True,
        "quota_limit_per_key": 10000
    }
    
    with patch('pathlib.Path.exists', return_value=True):
        with patch('builtins.open', mock_open(read_data=json.dumps(config_data))):
            manager = APIKeyManager()
            
            # 初始 Key
            assert manager.get_current_key() == "key1"
            
            # 輪替到下一個
            with patch.object(manager, '_save_config'):
                next_key = manager.rotate_key()
                assert next_key == "key2"
                assert manager.current_index == 1
                
                # 再輪替
                next_key = manager.rotate_key()
                assert next_key == "key3"
                assert manager.current_index == 2
                
                # 輪替回第一個
                next_key = manager.rotate_key()
                assert next_key == "key1"
                assert manager.current_index == 0


def test_mark_key_exhausted():
    """測試標記 Key 配額耗盡"""
    config_data = {
        "api_keys": ["key1", "key2", "key3"],
        "current_index": 0,
        "rotation_enabled": True,
        "quota_limit_per_key": 10000
    }
    
    with patch('pathlib.Path.exists', return_value=True):
        with patch('builtins.open', mock_open(read_data=json.dumps(config_data))):
            manager = APIKeyManager()
            
            # 當前 Key
            assert manager.get_current_key() == "key1"
            
            # 標記配額耗盡，自動輪替
            with patch.object(manager, '_save_config'):
                next_key = manager.mark_key_exhausted()
                assert next_key == "key2"
                assert manager.current_index == 1


def test_no_keys():
    """測試沒有 API Keys 的情況"""
    config_data = {
        "api_keys": [],
        "current_index": 0,
        "rotation_enabled": True,
        "quota_limit_per_key": 10000
    }
    
    with patch('pathlib.Path.exists', return_value=True):
        with patch('builtins.open', mock_open(read_data=json.dumps(config_data))):
            manager = APIKeyManager()
            
            assert manager.has_keys() == False
            assert manager.get_key_count() == 0
            assert manager.get_current_key() is None


def test_rotation_disabled():
    """測試禁用輪替"""
    config_data = {
        "api_keys": ["key1", "key2", "key3"],
        "current_index": 0,
        "rotation_enabled": False,
        "quota_limit_per_key": 10000
    }
    
    with patch('pathlib.Path.exists', return_value=True):
        with patch('builtins.open', mock_open(read_data=json.dumps(config_data))):
            manager = APIKeyManager()
            
            # 禁用輪替時，應該返回當前 Key
            current = manager.get_current_key()
            next_key = manager.rotate_key()
            
            assert next_key == current
            assert manager.current_index == 0


def test_get_status():
    """測試獲取狀態"""
    config_data = {
        "api_keys": ["key1", "key2", "key3"],
        "current_index": 1,
        "rotation_enabled": True,
        "quota_limit_per_key": 10000
    }
    
    with patch('pathlib.Path.exists', return_value=True):
        with patch('builtins.open', mock_open(read_data=json.dumps(config_data))):
            manager = APIKeyManager()
            
            status = manager.get_status()
            
            assert status['total_keys'] == 3
            assert status['current_index'] == 1
            assert status['rotation_enabled'] == True
            assert status['quota_limit'] == 10000
            assert status['has_keys'] == True


def test_config_file_not_exists():
    """測試配置文件不存在"""
    with patch('pathlib.Path.exists', return_value=False):
        manager = APIKeyManager()
        
        assert manager.has_keys() == False
        assert manager.get_current_key() is None


if __name__ == '__main__':
    print("=" * 60)
    print("測試 API Key Manager")
    print("=" * 60)
    
    tests = [
        ("載入 API Keys", test_load_api_keys),
        ("Key 輪替", test_rotate_key),
        ("標記配額耗盡", test_mark_key_exhausted),
        ("沒有 Keys", test_no_keys),
        ("禁用輪替", test_rotation_disabled),
        ("獲取狀態", test_get_status),
        ("配置文件不存在", test_config_file_not_exists),
    ]
    
    passed = 0
    failed = 0
    
    for name, test_func in tests:
        try:
            test_func()
            print(f"✓ {name}")
            passed += 1
        except AssertionError as e:
            print(f"✗ {name}: {e}")
            failed += 1
        except Exception as e:
            print(f"✗ {name}: {e}")
            failed += 1
    
    print("=" * 60)
    print(f"測試結果: {passed} 通過, {failed} 失敗")
    print("=" * 60)

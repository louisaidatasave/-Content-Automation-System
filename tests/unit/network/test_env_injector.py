"""
單元測試：環境變數注入
測試環境變數的注入和清理
"""

import sys
import os
from pathlib import Path

# 添加 src 到路徑
sys.path.insert(0, str(Path(__file__).parent.parent.parent / 'src'))

from network.env_injector import EnvInjector


def test_get_proxy_env():
    """測試獲取代理環境變數"""
    config = {
        'network': {
            'clash': {
                'proxy': {
                    'http_port': 7890,
                    'socks_port': 7891
                }
            }
        }
    }
    
    injector = EnvInjector(config)
    proxy_env = injector.get_proxy_env()
    
    # 驗證環境變數格式
    assert 'HTTP_PROXY' in proxy_env
    assert 'HTTPS_PROXY' in proxy_env
    assert 'ALL_PROXY' in proxy_env
    assert 'NO_PROXY' in proxy_env
    
    assert proxy_env['HTTP_PROXY'] == 'http://127.0.0.1:7890'
    assert proxy_env['HTTPS_PROXY'] == 'http://127.0.0.1:7890'
    assert proxy_env['ALL_PROXY'] == 'socks5://127.0.0.1:7891'
    
    print("✓ 獲取代理環境變數測試通過")


def test_inject_and_cleanup():
    """測試注入和清理環境變數"""
    config = {
        'network': {
            'clash': {
                'proxy': {
                    'http_port': 7890,
                    'socks_port': 7891
                }
            }
        }
    }
    
    injector = EnvInjector(config)
    
    # 保存原始環境變數
    original_http_proxy = os.environ.get('HTTP_PROXY')
    
    # 注入
    injector.inject()
    
    # 驗證已注入
    assert os.environ.get('HTTP_PROXY') == 'http://127.0.0.1:7890'
    assert injector.is_injected()
    
    print("✓ 注入環境變數測試通過")
    
    # 清理
    injector.cleanup()
    
    # 驗證已清理
    if original_http_proxy:
        assert os.environ.get('HTTP_PROXY') == original_http_proxy
    else:
        assert 'HTTP_PROXY' not in os.environ or os.environ.get('HTTP_PROXY') == ''
    
    print("✓ 清理環境變數測試通過")


def test_subprocess_env():
    """測試 subprocess 環境變數"""
    config = {
        'network': {
            'clash': {
                'proxy': {
                    'http_port': 7890,
                    'socks_port': 7891
                }
            }
        }
    }
    
    injector = EnvInjector(config)
    subprocess_env = injector.get_subprocess_env()
    
    # 驗證包含代理環境變數
    assert 'HTTP_PROXY' in subprocess_env
    assert subprocess_env['HTTP_PROXY'] == 'http://127.0.0.1:7890'
    
    # 驗證包含原有環境變數
    assert 'PATH' in subprocess_env
    
    print("✓ subprocess 環境變數測試通過")


if __name__ == '__main__':
    print("\n" + "="*60)
    print("單元測試：環境變數注入")
    print("="*60 + "\n")
    
    test_get_proxy_env()
    test_inject_and_cleanup()
    test_subprocess_env()
    
    print("\n" + "="*60)
    print("✓ 所有測試通過")
    print("="*60)

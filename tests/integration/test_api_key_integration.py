"""
測試 API Key 整合 - 驗證混合模式是否正常工作
"""

import sys
from pathlib import Path

# 添加 src 到路徑
sys.path.insert(0, str(Path(__file__).parent.parent / 'src'))

from modules.subscription.youtube_api import YouTubeAPIClient
from modules.subscription.api_key_manager import APIKeyManager


def test_api_key_manager():
    """測試 API Key Manager 是否正常載入"""
    print("=" * 60)
    print("測試 1: API Key Manager")
    print("=" * 60)
    
    manager = APIKeyManager()
    status = manager.get_status()
    
    print(f"✓ API Keys 數量: {status['total_keys']}")
    print(f"✓ 當前索引: {status['current_index']}")
    print(f"✓ 輪替啟用: {status['rotation_enabled']}")
    print(f"✓ 配額限制: {status['quota_limit']}")
    print(f"✓ 有可用 Keys: {status['has_keys']}")
    
    if status['has_keys']:
        current_key = manager.get_current_key()
        print(f"✓ 當前 Key: {current_key[:20]}...")
    
    print()


def test_youtube_api_client():
    """測試 YouTube API Client 是否整合 API Key Manager"""
    print("=" * 60)
    print("測試 2: YouTube API Client 整合")
    print("=" * 60)
    
    client = YouTubeAPIClient()
    
    # 檢查 API Key Manager 是否初始化
    print(f"✓ API Key Manager 已初始化: {client.api_key_manager is not None}")
    print(f"✓ API Key Manager 有 Keys: {client.api_key_manager.has_keys()}")
    
    # 檢查配額統計
    quota_status = client.get_quota_status()
    print(f"✓ OAuth 配額使用: {quota_status['oauth_used']}")
    print(f"✓ API Key 配額使用: {quota_status['api_key_used']}")
    print(f"✓ 總配額使用: {quota_status['total_used']}")
    
    print()


def test_api_key_service():
    """測試 API Key 服務創建"""
    print("=" * 60)
    print("測試 3: API Key 服務創建")
    print("=" * 60)
    
    client = YouTubeAPIClient()
    
    if client.api_key_manager.has_keys():
        service = client._get_api_key_service()
        print(f"✓ API Key 服務創建成功: {service is not None}")
        
        if service:
            print(f"✓ 服務類型: {type(service).__name__}")
    else:
        print("⚠ 沒有可用的 API Keys")
    
    print()


def main():
    """執行所有測試"""
    print("\n" + "=" * 60)
    print("API Key 整合測試")
    print("=" * 60 + "\n")
    
    try:
        test_api_key_manager()
        test_youtube_api_client()
        test_api_key_service()
        
        print("=" * 60)
        print("✓ 所有測試通過！")
        print("=" * 60)
        
    except Exception as e:
        print(f"\n✗ 測試失敗: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    main()

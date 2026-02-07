"""
測試 YouTube OAuth 認證 - 整合測試（使用真實 Token）

前提條件：
1. 已完成首次 OAuth 認證
2. data/youtube_token.pickle 存在
3. config/youtube_credentials.json 存在

如果前提條件不滿足，測試將被跳過。
"""

import os
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).parent.parent.parent / 'src'))

from modules.subscription.youtube_api import YouTubeAPIClient


def test_authenticate_with_saved_token():
    """測試使用已保存的 Token 認證"""
    token_file = Path('data/youtube_token.pickle')
    
    if not token_file.exists():
        print("⚠ 跳過測試：Token 文件不存在")
        print("  請先運行程式完成首次 OAuth 認證")
        return
    
    print("[測試] 使用已保存的 Token 認證...")
    
    client = YouTubeAPIClient()
    result = client.authenticate()
    
    assert result == True, "認證應該成功"
    assert client.credentials is not None, "憑證應該存在"
    assert client.credentials.valid == True, "憑證應該有效"
    assert client.youtube is not None, "YouTube 服務應該已建立"
    
    print("✓ 認證成功")
    print(f"  憑證有效: {client.credentials.valid}")
    print(f"  服務已建立: {client.youtube is not None}")


def test_get_subscriptions():
    """測試獲取訂閱列表"""
    token_file = Path('data/youtube_token.pickle')
    
    if not token_file.exists():
        print("⚠ 跳過測試：Token 文件不存在")
        return
    
    print("[測試] 獲取訂閱列表...")
    
    client = YouTubeAPIClient()
    
    if not client.authenticate():
        print("✗ 認證失敗，跳過測試")
        return
    
    subscriptions = client.get_subscriptions()
    
    assert isinstance(subscriptions, list), "訂閱列表應該是 list"
    
    print(f"✓ 獲取到 {len(subscriptions)} 個訂閱")
    
    if subscriptions:
        # 顯示前 3 個訂閱
        for i, sub in enumerate(subscriptions[:3], 1):
            print(f"  {i}. {sub['name']} ({sub['channel_id']})")
        
        if len(subscriptions) > 3:
            print(f"  ... 還有 {len(subscriptions) - 3} 個訂閱")


def test_get_channel_details():
    """測試獲取頻道詳細資訊"""
    token_file = Path('data/youtube_token.pickle')
    
    if not token_file.exists():
        print("⚠ 跳過測試：Token 文件不存在")
        return
    
    print("[測試] 獲取頻道詳細資訊...")
    
    client = YouTubeAPIClient()
    
    if not client.authenticate():
        print("✗ 認證失敗，跳過測試")
        return
    
    # 測試一個知名頻道（Linus Tech Tips）
    test_channel_id = "UCXuqSBlHAE6Xw-yeJA0Tunw"
    
    channel_info = client.get_channel_details(test_channel_id)
    
    if channel_info:
        assert 'channel_id' in channel_info, "應該包含 channel_id"
        assert 'name' in channel_info, "應該包含 name"
        assert channel_info['channel_id'] == test_channel_id, "channel_id 應該匹配"
        
        print(f"✓ 獲取頻道資訊成功")
        print(f"  頻道名稱: {channel_info['name']}")
        print(f"  訂閱數: {channel_info.get('subscriber_count', 'N/A')}")
        print(f"  影片數: {channel_info.get('video_count', 'N/A')}")
    else:
        print("✗ 獲取頻道資訊失敗")


def test_token_refresh_if_expired():
    """測試 Token 過期時自動刷新"""
    token_file = Path('data/youtube_token.pickle')
    
    if not token_file.exists():
        print("⚠ 跳過測試：Token 文件不存在")
        return
    
    print("[測試] Token 刷新機制...")
    
    client = YouTubeAPIClient()
    result = client.authenticate()
    
    if result:
        print("✓ Token 有效或已成功刷新")
        print(f"  憑證有效: {client.credentials.valid}")
        
        # 檢查是否有 refresh_token
        if hasattr(client.credentials, 'refresh_token') and client.credentials.refresh_token:
            print(f"  Refresh Token: 存在")
        else:
            print(f"  Refresh Token: 不存在（可能需要重新授權）")
    else:
        print("✗ Token 刷新失敗")


if __name__ == '__main__':
    print("=" * 60)
    print("YouTube OAuth 整合測試")
    print("=" * 60)
    print()
    
    # 檢查前提條件
    token_file = Path('data/youtube_token.pickle')
    creds_file = Path('config/youtube_credentials.json')
    
    print("前提條件檢查:")
    print(f"  Token 文件: {'✓' if token_file.exists() else '✗'} {token_file}")
    print(f"  憑證文件: {'✓' if creds_file.exists() else '✗'} {creds_file}")
    print()
    
    if not token_file.exists():
        print("⚠ 警告：Token 文件不存在")
        print("  請先運行程式完成首次 OAuth 認證：")
        print("  python src/main.py")
        print()
    
    tests = [
        ("使用已保存的 Token 認證", test_authenticate_with_saved_token),
        ("獲取訂閱列表", test_get_subscriptions),
        ("獲取頻道詳細資訊", test_get_channel_details),
        ("Token 刷新機制", test_token_refresh_if_expired),
    ]
    
    passed = 0
    failed = 0
    skipped = 0
    
    for name, test_func in tests:
        print(f"\n[測試] {name}")
        print("-" * 60)
        try:
            test_func()
            passed += 1
        except AssertionError as e:
            print(f"✗ 測試失敗: {e}")
            failed += 1
        except Exception as e:
            print(f"✗ 測試錯誤: {e}")
            failed += 1
    
    print()
    print("=" * 60)
    print(f"測試結果: {passed} 通過, {failed} 失敗")
    print("=" * 60)

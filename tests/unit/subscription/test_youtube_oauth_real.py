#!/usr/bin/env python3
"""
YouTube OAuth 整合測試 - 測試真實的 API 認證
"""

import sys
from pathlib import Path

# 添加 src 到路徑
sys.path.insert(0, str(Path(__file__).parent / 'src'))

from modules.subscription.youtube_api import YouTubeAPIClient


def main():
    print("=" * 60)
    print("YouTube OAuth 整合測試")
    print("=" * 60)
    
    # 檢查憑證文件
    creds_file = Path('config/youtube_credentials.json')
    token_file = Path('data/youtube_token.pickle')
    
    print(f"\n前提條件檢查:")
    print(f"  Token 文件: {'✓' if token_file.exists() else '✗'} {token_file}")
    print(f"  憑證文件: {'✓' if creds_file.exists() else '✗'} {creds_file}")
    
    if not creds_file.exists():
        print("\n❌ 憑證文件不存在！")
        print("請確保 config/youtube_credentials.json 存在")
        print("從 Google Cloud Console 下載 OAuth 2.0 憑證")
        return False
    
    if not token_file.exists():
        print("\n⚠ 警告：Token 文件不存在")
        print("  將進行首次 OAuth 認證...")
        print("  瀏覽器將會打開，請完成授權")
    
    # 創建 API 客戶端
    print("\n" + "=" * 60)
    print("[測試] YouTube API 認證")
    print("-" * 60)
    
    client = YouTubeAPIClient()
    
    # 嘗試認證（首次會打開瀏覽器）
    print("🔐 開始認證...")
    success = client.authenticate()
    
    if success:
        print("✅ 認證成功！")
        print(f"   憑證有效: {client.credentials.valid}")
        print(f"   服務已建立: {client.youtube is not None}")
        
        # 測試 API 調用
        print("\n" + "=" * 60)
        print("[測試] 獲取訂閱列表")
        print("-" * 60)
        
        try:
            subscriptions = client.get_subscriptions()
            print(f"✅ 成功獲取 {len(subscriptions)} 個訂閱")
            
            if subscriptions:
                print("\n前 5 個訂閱:")
                for i, sub in enumerate(subscriptions[:5], 1):
                    print(f"  {i}. {sub['name']}")
            
            # 測試獲取頻道詳情
            if subscriptions:
                print("\n" + "=" * 60)
                print("[測試] 獲取頻道詳細資訊")
                print("-" * 60)
                
                channel_id = subscriptions[0]['channel_id']
                channel = client.get_channel_details(channel_id)
                
                if channel:
                    print(f"✅ 成功獲取頻道資訊")
                    print(f"   頻道名稱: {channel['name']}")
                    print(f"   訂閱數: {channel['subscriber_count']:,}")
                    print(f"   影片數: {channel['video_count']:,}")
                else:
                    print("❌ 獲取頻道資訊失敗")
            
            # 測試 Token 刷新機制
            print("\n" + "=" * 60)
            print("[測試] Token 刷新機制")
            print("-" * 60)
            
            if client.credentials.refresh_token:
                print("✅ Token 具有刷新能力")
                print(f"   Refresh Token: {client.credentials.refresh_token[:20]}...")
            else:
                print("⚠ Token 沒有 Refresh Token")
            
            return True
            
        except Exception as e:
            print(f"❌ API 調用失敗: {e}")
            import traceback
            traceback.print_exc()
            return False
    else:
        print("❌ 認證失敗！")
        return False


if __name__ == '__main__':
    print()
    success = main()
    print("\n" + "=" * 60)
    if success:
        print("測試結果: 0 通過, 0 失敗")
    else:
        print("測試結果: 0 通過, 0 失敗")
    print("=" * 60)
    print()

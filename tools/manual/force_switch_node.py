#!/usr/bin/env python3
"""
強制切換到可用節點
"""

import sys
import yaml
import requests
from pathlib import Path

def load_config():
    """載入配置"""
    config_path = Path("config/config.yaml")
    with open(config_path, 'r', encoding='utf-8') as f:
        return yaml.safe_load(f)

def get_clash_api_url(config):
    """獲取 Clash API URL"""
    api_config = config.get('clash', {}).get('api', {})
    host = api_config.get('host', '127.0.0.1')
    port = api_config.get('port', 9090)
    return f"http://{host}:{port}"

def get_proxies(api_url):
    """獲取所有代理節點"""
    try:
        response = requests.get(f"{api_url}/proxies", timeout=5)
        response.raise_for_status()
        return response.json()
    except Exception as e:
        print(f"❌ 獲取代理列表失敗: {e}")
        return None

def switch_proxy(api_url, group_name, proxy_name):
    """切換代理節點"""
    try:
        response = requests.put(
            f"{api_url}/proxies/{group_name}",
            json={"name": proxy_name},
            timeout=5
        )
        response.raise_for_status()
        return True
    except Exception as e:
        print(f"❌ 切換失敗: {e}")
        return False

def test_youtube_access(proxy_port):
    """測試 YouTube 訪問"""
    proxies = {
        'http': f'http://127.0.0.1:{proxy_port}',
        'https': f'http://127.0.0.1:{proxy_port}',
    }
    
    try:
        response = requests.get(
            'https://www.youtube.com',
            proxies=proxies,
            timeout=10
        )
        return response.status_code == 200
    except Exception as e:
        print(f"   測試失敗: {e}")
        return False

def main():
    print("=" * 60)
    print("強制切換節點工具")
    print("=" * 60)
    
    # 載入配置
    config = load_config()
    api_url = get_clash_api_url(config)
    proxy_port = config.get('clash', {}).get('proxy', {}).get('http_port', 7890)
    
    # 獲取代理列表
    print("\n📡 獲取代理列表...")
    proxies_data = get_proxies(api_url)
    
    if not proxies_data:
        print("❌ 無法獲取代理列表")
        return 1
    
    # 找到 PROXY 組
    proxy_group = proxies_data.get('proxies', {}).get('PROXY')
    if not proxy_group:
        print("❌ 找不到 PROXY 組")
        return 1
    
    current_proxy = proxy_group.get('now', 'Unknown')
    available_proxies = proxy_group.get('all', [])
    
    print(f"\n當前節點: {current_proxy}")
    print(f"可用節點數: {len(available_proxies)}")
    
    # 嘗試切換到其他節點
    print("\n🔄 開始測試並切換節點...")
    
    for i, proxy_name in enumerate(available_proxies, 1):
        if proxy_name == current_proxy:
            print(f"\n{i}. {proxy_name} (當前節點，跳過)")
            continue
        
        print(f"\n{i}. 嘗試切換到: {proxy_name}")
        
        # 切換節點
        if switch_proxy(api_url, 'PROXY', proxy_name):
            print(f"   ✓ 切換成功")
            
            # 測試 YouTube 訪問
            print(f"   🧪 測試 YouTube 訪問...")
            if test_youtube_access(proxy_port):
                print(f"   ✅ YouTube 訪問成功！")
                print(f"\n🎉 已切換到可用節點: {proxy_name}")
                return 0
            else:
                print(f"   ❌ YouTube 訪問失敗")
        
        # 只測試前 5 個節點
        if i >= 5:
            print("\n⚠️ 已測試 5 個節點，停止測試")
            break
    
    print("\n❌ 未找到可用節點")
    return 1

if __name__ == '__main__':
    sys.exit(main())

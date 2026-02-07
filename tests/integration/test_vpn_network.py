"""
獨立測試 VPN 網路功能
不需要運行完整系統
"""
import sys
from pathlib import Path
import yaml

# 添加 src 到路徑
sys.path.insert(0, str(Path(__file__).parent / 'src'))

from network.node_pool_manager import NodePoolManager
from network.routing_rules import RoutingRules
from network.clash_api import ClashAPIClient
from network.daemon import ClashDaemon

def test_vpn_network():
    """測試 VPN 網路功能"""
    print("="*60)
    print("VPN 網路功能測試")
    print("="*60)
    
    # 載入配置
    print("\n[1/6] 載入配置...")
    with open('config/config.yaml', encoding='utf-8') as f:
        config = yaml.safe_load(f)
    print("✓ 配置已載入")
    
    # 初始化節點池
    print("\n[2/6] 初始化節點池...")
    node_pool = NodePoolManager(config)
    print(f"✓ 節點池已載入: {len(node_pool.nodes)} 個節點")
    
    # 生成 Clash 配置
    print("\n[3/6] 生成 Clash 配置...")
    routing_rules = RoutingRules(config)
    clash_config_path = config.get('clash', {}).get('config_path', 'data/network/clash_config.yaml')
    
    if routing_rules.generate_and_save(clash_config_path, node_pool.nodes):
        print(f"✓ Clash 配置已生成: {clash_config_path}")
    else:
        print("✗ 配置生成失敗")
        return False
    
    # 啟動 Clash 守護進程
    print("\n[4/6] 啟動 Clash 守護進程...")
    daemon = ClashDaemon(config)
    
    if daemon.start():
        print("✓ Clash 已啟動")
    else:
        print("✗ Clash 啟動失敗")
        return False
    
    # 測試 Clash API
    print("\n[5/6] 測試 Clash API...")
    api_config = config.get('clash', {}).get('api', {})
    clash_api = ClashAPIClient(
        host=api_config.get('host', '127.0.0.1'),
        port=api_config.get('port', 9090),
        secret=api_config.get('secret', '')
    )
    
    version = clash_api.get_version()
    if version:
        print(f"✓ Clash API 正常 (版本: {version})")
    else:
        print("✗ Clash API 無響應")
        daemon.stop()
        return False
    
    # 測試節點切換
    print("\n[6/6] 測試節點切換...")
    best_node = node_pool.get_best_node()
    
    if best_node:
        print(f"✓ 最佳節點: {best_node.get('name')}")
        print(f"  服務器: {best_node.get('server')}:{best_node.get('port')}")
        print(f"  延遲: {best_node.get('latency')}ms")
        
        # 嘗試切換到該節點
        if clash_api.switch_proxy('PROXY', best_node.get('name')):
            print(f"✓ 已切換到節點: {best_node.get('name')}")
            
            # 測試連通性
            print("\n[額外] 測試代理連通性...")
            import requests
            try:
                proxies = {
                    'http': 'http://127.0.0.1:7890',
                    'https': 'http://127.0.0.1:7890',
                }
                response = requests.get('http://www.google.com', proxies=proxies, timeout=10)
                if response.status_code == 200:
                    print("✓ 代理連通性測試通過")
                else:
                    print(f"⚠ 代理返回狀態碼: {response.status_code}")
            except Exception as e:
                print(f"✗ 代理連通性測試失敗: {e}")
        else:
            print("✗ 節點切換失敗")
    else:
        print("✗ 沒有可用節點")
    
    # 清理
    print("\n[清理] 停止 Clash...")
    daemon.stop()
    print("✓ 已停止")
    
    print("\n" + "="*60)
    print("測試完成")
    print("="*60)
    
    return True

if __name__ == '__main__':
    try:
        test_vpn_network()
    except KeyboardInterrupt:
        print("\n\n測試被中斷")
    except Exception as e:
        print(f"\n✗ 測試失敗: {e}")
        import traceback
        traceback.print_exc()

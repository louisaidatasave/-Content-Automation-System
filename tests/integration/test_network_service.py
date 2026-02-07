#!/usr/bin/env python3
"""
測試網路服務的完整流程
獨立測試腳本，模擬 main.py 的執行過程
"""

import sys
import logging
import time
from pathlib import Path

# 添加 src 目錄到路徑
sys.path.insert(0, str(Path(__file__).parent / 'src'))

# 設置日誌
logging.basicConfig(
    level=logging.INFO,
    format='%(levelname)-8s %(name)s: %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout)
    ]
)

logger = logging.getLogger(__name__)


def test_network_service():
    """測試網路服務完整流程"""
    
    print("=" * 70)
    print("測試網路服務 - 完整流程")
    print("=" * 70)
    print()
    
    try:
        # 1. 載入配置
        print("[步驟 1/7] 載入配置...")
        from core import ConfigLoader
        
        config_loader = ConfigLoader('config')
        config = config_loader.load_all()
        print("✓ 配置載入完成")
        print()
        
        # 2. 初始化網路服務
        print("[步驟 2/7] 初始化網路服務...")
        from network.service import NetworkService
        
        network_service = NetworkService(config)
        print("✓ 網路服務初始化完成")
        print()
        
        # 3. 檢查初始化狀態
        print("[步驟 3/7] 檢查初始化狀態...")
        checks = network_service.check_initialization()
        for key, value in checks.items():
            status = "✓" if value else "✗"
            print(f"  {status} {key}")
        print()
        
        # 4. 啟動網路服務（這裡會執行完整的兩階段測試）
        print("[步驟 4/7] 啟動網路服務...")
        print("-" * 70)
        
        start_time = time.time()
        success = network_service.start()
        elapsed = time.time() - start_time
        
        print("-" * 70)
        if success:
            print(f"✓ 網路服務啟動成功（耗時: {elapsed:.1f} 秒）")
        else:
            print(f"✗ 網路服務啟動失敗（耗時: {elapsed:.1f} 秒）")
            return False
        print()
        
        # 5. 檢查節點池狀態
        print("[步驟 5/7] 檢查節點池狀態...")
        node_pool = network_service.node_pool
        
        total_nodes = len(node_pool.nodes)
        verified_nodes = [n for n in node_pool.nodes if n.get('verified', False)]
        
        print(f"  總節點數: {total_nodes}")
        print(f"  驗證通過: {len(verified_nodes)}")
        
        if verified_nodes:
            print(f"\n  前 3 個驗證通過的節點:")
            for i, node in enumerate(verified_nodes[:3], 1):
                print(f"    {i}. {node.get('name')} (延遲: {node.get('latency')}ms)")
        print()
        
        # 6. 檢查當前使用的節點
        print("[步驟 6/7] 檢查當前節點...")
        try:
            import requests
            response = requests.get('http://127.0.0.1:9090/proxies')
            proxies_data = response.json()
            current_proxy = proxies_data['proxies']['PROXY']['now']
            print(f"  當前節點: {current_proxy}")
        except Exception as e:
            print(f"  ✗ 無法獲取當前節點: {e}")
        print()
        
        # 7. 測試 YouTube 訪問
        print("[步驟 7/7] 測試 YouTube 訪問...")
        try:
            proxy_port = config.get('clash', {}).get('proxy', {}).get('http_port', 7890)
            proxies = {
                'http': f'http://127.0.0.1:{proxy_port}',
                'https': f'http://127.0.0.1:{proxy_port}',
            }
            
            response = requests.get('https://www.youtube.com', proxies=proxies, timeout=10)
            if response.status_code == 200:
                print(f"  ✓ YouTube 訪問成功 (狀態碼: {response.status_code})")
            else:
                print(f"  ✗ YouTube 訪問失敗 (狀態碼: {response.status_code})")
        except Exception as e:
            print(f"  ✗ YouTube 訪問失敗: {e}")
        print()
        
        # 測試完成
        print("=" * 70)
        print("測試完成！")
        print("=" * 70)
        print()
        print("提示：")
        print("  - 網路服務正在背景運行")
        print("  - NodeSwitcher 將在 3 小時後開始定期切換")
        print("  - HealthChecker 將在 60 秒後開始定期檢查")
        print("  - 按 Ctrl+C 停止測試")
        print()
        
        # 保持運行
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            print("\n\n正在停止網路服務...")
            network_service.stop()
            print("✓ 網路服務已停止")
            return True
        
    except Exception as e:
        logger.error(f"測試失敗: {e}", exc_info=True)
        return False


if __name__ == '__main__':
    success = test_network_service()
    sys.exit(0 if success else 1)

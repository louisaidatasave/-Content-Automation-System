"""
整合測試：Clash 守護進程
需要真實的 mihomo.exe 和配置文件
"""

import sys
import time
from pathlib import Path

# 添加 src 到路徑
sys.path.insert(0, str(Path(__file__).parent.parent.parent / 'src'))

from network.daemon import ClashDaemon
from network.clash_api import ClashAPIClient


def test_daemon_lifecycle():
    """測試守護進程生命週期"""
    print("\n[測試] Clash 守護進程生命週期")
    
    # 準備配置
    config = {
        'clash': {
            'binary_path': 'tools/bin/mihomo.exe',
            'config_path': 'tests/fixtures/test_clash_config.yaml',
            'log_file': 'logs/network/test_daemon.log',
            'api': {
                'host': '127.0.0.1',
                'port': 9090,
                'secret': ''
            }
        }
    }
    
    daemon = ClashDaemon(config)
    
    # 檢查初始狀態
    assert not daemon.is_running(), "初始狀態應該未運行"
    print("✓ 初始狀態正確")
    
    # 啟動
    print("\n[1/4] 啟動 Clash...")
    if not daemon.start():
        print("✗ Clash 啟動失敗")
        print("  可能原因：")
        print("  1. mihomo.exe 不存在")
        print("  2. 配置文件不存在")
        print("  3. 端口被佔用")
        return False
    
    print("✓ Clash 已啟動")
    
    # 驗證運行狀態
    time.sleep(2)
    assert daemon.is_running(), "啟動後應該在運行"
    print("✓ 運行狀態正確")
    
    # 獲取狀態
    print("\n[2/4] 獲取狀態...")
    status = daemon.get_status()
    print(f"  PID: {status.get('pid')}")
    print(f"  運行中: {status.get('running')}")
    
    # 測試 API
    print("\n[3/4] 測試 Clash API...")
    api = ClashAPIClient(
        host=config['clash']['api']['host'],
        port=config['clash']['api']['port']
    )
    
    version = api.get_version()
    if version:
        print(f"✓ Clash 版本: {version}")
    else:
        print("⚠ 無法獲取版本（API 可能未就緒）")
    
    # 停止
    print("\n[4/4] 停止 Clash...")
    daemon.stop()
    time.sleep(1)
    
    assert not daemon.is_running(), "停止後應該未運行"
    print("✓ Clash 已停止")
    
    return True


def test_daemon_restart():
    """測試守護進程重啟"""
    print("\n[測試] Clash 守護進程重啟")
    
    config = {
        'clash': {
            'binary_path': 'tools/bin/mihomo.exe',
            'config_path': 'tests/fixtures/test_clash_config.yaml',
            'log_file': 'logs/network/test_daemon.log'
        }
    }
    
    daemon = ClashDaemon(config)
    
    # 啟動
    if not daemon.start():
        print("✗ 初始啟動失敗")
        return False
    
    old_pid = daemon.pid
    print(f"  原 PID: {old_pid}")
    
    # 重啟
    daemon.restart()
    time.sleep(2)
    
    new_pid = daemon.pid
    print(f"  新 PID: {new_pid}")
    
    assert daemon.is_running(), "重啟後應該在運行"
    assert new_pid != old_pid, "重啟後 PID 應該不同"
    
    print("✓ 重啟成功")
    
    # 清理
    daemon.stop()
    
    return True


if __name__ == '__main__':
    print("\n" + "="*60)
    print("整合測試：Clash 守護進程")
    print("="*60)
    print("\n⚠ 注意：此測試需要：")
    print("  1. tools/bin/mihomo.exe 存在")
    print("  2. tests/fixtures/test_clash_config.yaml 存在")
    print("  3. 端口 9090 未被佔用")
    print("\n按 Enter 繼續...")
    input()
    
    success = True
    
    if not test_daemon_lifecycle():
        success = False
    
    if not test_daemon_restart():
        success = False
    
    print("\n" + "="*60)
    if success:
        print("✓ 所有測試通過")
    else:
        print("✗ 部分測試失敗")
    print("="*60)

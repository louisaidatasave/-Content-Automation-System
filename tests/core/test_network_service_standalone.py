"""
測試腳本：NetworkService (0.5 區塊) - 使用真實模組

此腳本使用 src/network/ 的真實代碼進行測試，包含：
- 從 GitHub 來源自動更新節點池
- 完整的 SSL 驗證
- 黑名單持久化

使用方法：
    cd L:\YT_AUTO
    .venv\Scripts\python.exe tests/test_network_service_standalone.py

功能：
    1. 從 GitHub 來源拉取最新節點 (update_pool)
    2. 更新 Clash 配置文件
    3. 驗證節點可用性 (SSL + YouTube 測試)
    4. 找出可用節點並切換
"""

import sys
import os
import time
import logging
from pathlib import Path

# 添加項目根目錄到 Python 路徑
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

# ============================================================================
# 設置日誌
# ============================================================================


def setup_logging():
    """設置日誌"""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )


# ============================================================================
# 載入配置
# ============================================================================


def load_config():
    """載入完整配置（合併所有配置文件）"""
    import yaml

    config = {}
    config_dir = PROJECT_ROOT / "config"

    # 載入順序：base -> 各模組配置
    config_files = [
        "config.yaml",
        "network.yaml",
        "node_sources.yaml",
    ]

    for filename in config_files:
        filepath = config_dir / filename
        if filepath.exists():
            try:
                with open(filepath, "r", encoding="utf-8") as f:
                    data = yaml.safe_load(f) or {}
                    # 深度合併
                    for key, value in data.items():
                        if (
                            key in config
                            and isinstance(config[key], dict)
                            and isinstance(value, dict)
                        ):
                            config[key].update(value)
                        else:
                            config[key] = value
                logging.info(f"[Config] Loaded: {filename}")
            except Exception as e:
                logging.warning(f"[Config] Failed to load {filename}: {e}")

    return config


# ============================================================================
# 測試函數
# ============================================================================


def test_update_pool(node_pool):
    """測試從 GitHub 來源更新節點池"""
    print("\n" + "=" * 60)
    print("[Test] Updating Node Pool from GitHub Sources")
    print("=" * 60)

    print("\nThis will fetch latest nodes from configured sources:")
    print("  - peasoft/NoMoreWalls")
    print("  - Pawdroid/Free-servers")
    print("  - aiboboxx/clashfree")
    print("\nPlease wait...\n")

    try:
        new_count = node_pool.update_pool()
        print(f"\n✓ Update completed: {new_count} new nodes added")
        print(f"  Total nodes in pool: {len(node_pool.nodes)}")
        return True
    except Exception as e:
        print(f"\n✗ Update failed: {e}")
        logging.error(f"Update pool error: {e}", exc_info=True)
        return False


def test_generate_clash_config(node_pool, clash_api, routing_rules, config):
    """測試生成 Clash 配置文件 (V2: 使用 RoutingRules)"""
    print("\n" + "=" * 60)
    print("[Test] Generating Clash Config (V2)")
    print("=" * 60)

    try:
        clash_config_path = Path(
            config.get("clash", {}).get("config_path", "data/network/clash_config.yaml")
        )

        # 顯示配置文件更新前時間
        if clash_config_path.exists():
            mtime = clash_config_path.stat().st_mtime
            from datetime import datetime

            mtime_str = datetime.fromtimestamp(mtime).strftime("%Y-%m-%d %H:%M:%S")
            print(f"  Config file BEFORE: {mtime_str}")

        # [V2 FIX] 使用 RoutingRules 生成配置，而不是 node_pool.generate_clash_config()
        nodes = node_pool.nodes if node_pool.nodes else []
        print(f"\n  Generating config with {len(nodes)} nodes...")

        success = routing_rules.generate_and_save(
            output_path=str(clash_config_path),
            nodes=nodes,
        )

        if success:
            print(f"  ✓ Clash config generated: {clash_config_path}")

            # 顯示配置文件更新後時間
            if clash_config_path.exists():
                mtime = clash_config_path.stat().st_mtime
                from datetime import datetime

                mtime_str = datetime.fromtimestamp(mtime).strftime("%Y-%m-%d %H:%M:%S")
                print(f"  Config file AFTER: {mtime_str}")

            # [V2 FIX] 熱重載 Clash 配置
            print(f"\n  Reloading Clash config...")
            reload_success = clash_api.reload_config()
            if reload_success:
                print(f"  ✓ Clash config reloaded successfully")
            else:
                print(f"  ⚠ Clash reload returned false (may still work)")

            # 等待 Clash 處理新配置
            import time

            time.sleep(2)

            # 驗證新節點在 Clash 中可用
            try:
                proxies = clash_api.get_proxies()
                if proxies:
                    proxy_group = proxies.get("proxies", {}).get("PROXY", {})
                    all_proxies = proxy_group.get("all", [])
                    print(
                        f"  ✓ Clash now has {len(all_proxies)} proxies in PROXY group"
                    )

                    # 檢查是否有新節點
                    if nodes and len(all_proxies) > 2:  # 除了 DIRECT 和 REJECT
                        sample_node = nodes[0].get("name", "Unknown") if nodes else None
                        if sample_node and sample_node in all_proxies:
                            print(
                                f"  ✓ Sample node '{sample_node[:30]}...' found in Clash"
                            )
                        else:
                            print(f"  ⚠ Sample node not found - Clash may need restart")
            except Exception as e:
                print(f"  ⚠ Could not verify Clash proxies: {e}")

            return True
        else:
            print(f"  ✗ Failed to generate config")
            return False

    except Exception as e:
        print(f"✗ Generate config failed: {e}")
        import traceback

        traceback.print_exc()
        return False


def test_verify_nodes(node_pool, clash_api, min_required=5):
    """測試驗證節點"""
    print("\n" + "=" * 60)
    print(f"[Test] Verifying Nodes (need {min_required} working nodes)")
    print("=" * 60)

    print("\nThis will test each node by:")
    print("  1. Switching Clash to the node")
    print("  2. Testing HTTPS connection to YouTube")
    print("  3. Verifying SSL handshake")
    print("\nPlease wait (this may take a few minutes)...\n")

    try:
        verified_count = node_pool.verify_nodes(clash_api, min_required=min_required)
        total_verified = node_pool.get_verified_count()

        print(f"\n✓ Verification completed:")
        print(f"  New verified nodes: {verified_count}")
        print(f"  Total verified nodes: {total_verified}")

        # 顯示已驗證的節點
        if node_pool.verified_nodes:
            print(f"\n  Working nodes:")
            for i, node in enumerate(node_pool.verified_nodes[:10], 1):
                name = node.get("name", "Unknown")
                latency = node.get("latency", node.get("delay", "N/A"))
                ssl_ok = node.get("ssl_ok", "Unknown")
                print(f"    {i}. {name} (latency: {latency}ms, SSL: {ssl_ok})")
            if len(node_pool.verified_nodes) > 10:
                print(f"    ... and {len(node_pool.verified_nodes) - 10} more")

        return verified_count > 0
    except Exception as e:
        print(f"\n✗ Verification failed: {e}")
        logging.error(f"Verify nodes error: {e}", exc_info=True)
        return False


def test_switch_to_best_node(node_pool, clash_api):
    """測試切換到最佳節點"""
    print("\n" + "=" * 60)
    print("[Test] Switching to Best Node")
    print("=" * 60)

    try:
        best_node = node_pool.get_best_node(verified_only=True)

        if not best_node:
            print("✗ No verified nodes available")
            return False

        node_name = best_node.get("name", "Unknown")
        latency = best_node.get("latency", best_node.get("delay", "N/A"))

        print(f"\n  Best node: {node_name}")
        print(f"  Latency: {latency}ms")
        print(f"\n  Switching...")

        if clash_api.switch_proxy("PROXY", node_name):
            print(f"  ✓ Switched to: {node_name}")

            # 測試連接
            time.sleep(2)
            print(f"\n  Testing YouTube access...")

            import requests

            proxies = {
                "http": "http://127.0.0.1:7890",
                "https": "http://127.0.0.1:7890",
            }

            try:
                resp = requests.get(
                    "https://www.youtube.com", proxies=proxies, timeout=10
                )
                if resp.status_code == 200:
                    print(f"  ✓ YouTube accessible (HTTP {resp.status_code})")
                    return True
                else:
                    print(f"  ✗ YouTube returned HTTP {resp.status_code}")
                    return False
            except Exception as e:
                print(f"  ✗ YouTube access failed: {type(e).__name__}")
                return False
        else:
            print(f"  ✗ Failed to switch")
            return False

    except Exception as e:
        print(f"\n✗ Switch failed: {e}")
        return False


def show_status(node_pool, clash_api):
    """顯示當前狀態"""
    print("\n" + "=" * 60)
    print("Current Status")
    print("=" * 60)

    # 節點池狀態
    print(f"\n  Node Pool:")
    print(f"    Total nodes: {len(node_pool.nodes)}")
    print(f"    Verified nodes: {node_pool.get_verified_count()}")

    # 黑名單狀態
    if hasattr(node_pool, "blacklist"):
        print(f"    Blacklisted nodes: {len(node_pool.blacklist)}")

    # Clash 狀態
    try:
        proxies = clash_api.get_proxies()
        if proxies:
            proxy_group = proxies.get("proxies", {}).get("PROXY", {})
            current = proxy_group.get("now", "Unknown")
            total = len(proxy_group.get("all", []))
            print(f"\n  Clash:")
            print(f"    Current proxy: {current}")
            print(f"    Available proxies: {total}")
    except Exception as e:
        print(f"\n  Clash: Error - {e}")

    print("=" * 60)


# ============================================================================
# 主程式
# ============================================================================


def main():
    """主測試流程"""
    setup_logging()

    print("=" * 60)
    print("NetworkService (0.5 Block) - Real Module Test")
    print("=" * 60)
    print("\nThis test uses the REAL src/network/ modules")
    print("and will UPDATE your node pool from GitHub sources.\n")

    # 確認工作目錄
    os.chdir(PROJECT_ROOT)
    print(f"Working directory: {os.getcwd()}")

    # ====================================================================
    # Step 1: 載入配置
    # ====================================================================
    print("\n[Step 1] Loading configuration...")
    config = load_config()

    if not config:
        print("✗ Failed to load configuration")
        return 1
    print("✓ Configuration loaded")

    # ====================================================================
    # Step 2: 導入真實模組
    # ====================================================================
    print("\n[Step 2] Importing real modules...")
    try:
        from src.network.node_pool_manager import NodePoolManager
        from src.network.clash_api import ClashAPIClient
        from src.network.daemon import ClashDaemon
        from src.network.routing_rules import RoutingRules  # [V2 FIX] 新增

        print("✓ Modules imported successfully")
    except ImportError as e:
        print(f"✗ Failed to import modules: {e}")
        print("\nMake sure you're running from the project root:")
        print("  cd L:\\YT_AUTO")
        print("  .venv\\Scripts\\python.exe tests/test_network_service_standalone.py")
        return 1

    # ====================================================================
    # Step 3: 初始化組件
    # ====================================================================
    print("\n[Step 3] Initializing components...")

    # 創建必要目錄
    Path("data/network").mkdir(parents=True, exist_ok=True)
    Path("logs/network").mkdir(parents=True, exist_ok=True)

    # 初始化 Clash API
    api_config = config.get("clash", {}).get("api", {})
    clash_api = ClashAPIClient(
        host=api_config.get("host", "127.0.0.1"),
        port=api_config.get("port", 9090),
        secret=api_config.get("secret", ""),
    )

    # 初始化節點池管理器
    node_pool = NodePoolManager(config)

    # 初始化 Clash Daemon
    daemon = ClashDaemon(config)

    # [V2 FIX] 初始化 RoutingRules (用於生成 Clash 配置)
    routing_rules = RoutingRules(config)

    print("✓ Components initialized")

    # ====================================================================
    # Step 4: 確保 Clash 運行
    # ====================================================================
    print("\n[Step 4] Checking Clash daemon...")

    # 檢查 Clash API 是否可用
    try:
        version = clash_api.get_version() if hasattr(clash_api, "get_version") else None
        if version:
            print(f"✓ Clash is running (version: {version})")
        else:
            # 嘗試獲取 proxies 來確認 API 可用
            proxies = clash_api.get_proxies()
            if proxies:
                print("✓ Clash API is accessible")
            else:
                raise Exception("Clash API not responding")
    except Exception as e:
        print(f"  Clash not running, starting...")
        if daemon.start():
            print("✓ Clash started")
            time.sleep(3)  # 等待 API 就緒
        else:
            print("✗ Failed to start Clash")
            print("\nPlease start Clash manually or check the configuration.")
            return 1

    # ====================================================================
    # Step 5: 執行測試
    # ====================================================================

    try:
        # 顯示當前狀態
        show_status(node_pool, clash_api)

        # 測試 1: 從 GitHub 更新節點池
        input("\nPress Enter to start updating node pool from GitHub...")
        if not test_update_pool(node_pool):
            print("\n⚠ Node pool update failed, but continuing with existing nodes...")

        # 測試 2: 生成 Clash 配置 [V2 FIX: 新增 clash_api 和 routing_rules 參數]
        test_generate_clash_config(node_pool, clash_api, routing_rules, config)

        # 測試 3: 驗證節點
        input("\nPress Enter to start verifying nodes (this may take a few minutes)...")
        test_verify_nodes(node_pool, clash_api, min_required=5)

        # 測試 4: 切換到最佳節點
        input("\nPress Enter to switch to best node...")
        test_switch_to_best_node(node_pool, clash_api)

        # 顯示最終狀態
        show_status(node_pool, clash_api)

        print("\n" + "=" * 60)
        print("Test completed!")
        print("=" * 60)

        # 詢問是否保持 Clash 運行
        choice = input("\nKeep Clash running? (y/N): ").strip().lower()
        if choice != "y":
            print("\nSwitching to DIRECT and stopping...")
            clash_api.switch_proxy("PROXY", "DIRECT")
            daemon.stop()
            print("✓ Cleanup completed")
        else:
            print("\nClash will keep running. Use Ctrl+C to stop.")
            try:
                while True:
                    time.sleep(10)
            except KeyboardInterrupt:
                print("\n\nStopping...")
                clash_api.switch_proxy("PROXY", "DIRECT")
                daemon.stop()

        return 0

    except KeyboardInterrupt:
        print("\n\n⚠ Test interrupted by user")
        return 1
    except Exception as e:
        logging.error(f"Test failed: {e}", exc_info=True)
        return 1
    finally:
        # 確保切換回 DIRECT
        try:
            clash_api.switch_proxy("PROXY", "DIRECT")
        except:
            pass


if __name__ == "__main__":
    sys.exit(main())

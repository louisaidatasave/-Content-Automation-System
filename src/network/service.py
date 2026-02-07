"""
[SPEC 02] Network Service - 網路服務入口
統一管理網路服務層的所有組件

區塊結構：
    A. 初始化 - 配置載入、各組件實例化
    B. 預檢與初始化流程 - 狀態檢查、目錄創建、配置生成
    C. 內部工具 - YouTube 測試、殘留進程清理
    D. 啟動流程 - 四階段啟動（TCP測試→Clash→驗證→後台服務）
    E. 背景更新 - 節點池定時更新、緊急補充
    F. 網路模式切換 - 切換到本地網路
    G. 生命週期管理 - 停止、重啟
    H. 狀態查詢 - 運行狀態、連線降級檢查
    I. 下載整合 - 下載失敗切換、成功記錄
    J. 狀態報告 - 完整服務狀態
"""

import logging
import time
import requests
from pathlib import Path
from typing import Dict, Any, List

from .daemon import ClashDaemon
from .node_pool_manager import NodePoolManager
from .node_switcher import NodeSwitcher
from .env_injector import EnvInjector
from .health_checker import NetworkHealthChecker
from .clash_api import ClashAPIClient
from .routing_rules import RoutingRules

logger = logging.getLogger(__name__)


class NetworkService:
    """網路服務統一管理器"""

    # ============================================================
    # 區塊 A：初始化
    # ============================================================

    def __init__(self, config: Dict[str, Any]):
        """
        初始化網路服務

        Args:
            config: 配置字典
        """
        self.config = config
        self.network_config = config.get("network", {})

        # 初始化 Clash API 客戶端
        api_config = config.get("clash", {}).get("api", {})
        self.clash_api = ClashAPIClient(
            host=api_config.get("host", "127.0.0.1"),
            port=api_config.get("port", 9090),
            secret=api_config.get("secret", ""),
        )

        # 初始化各組件
        self.routing_rules = RoutingRules(config)
        self.daemon = ClashDaemon(config)
        self.node_pool = NodePoolManager(config)
        self.node_switcher = NodeSwitcher(config, self.node_pool, self.clash_api)
        self.env_injector = EnvInjector(config)
        self.health_checker = NetworkHealthChecker(
            config, self.daemon, self.clash_api, self.node_switcher
        )

        self._running = False
        self._initialized = False
        self._update_thread = None  # 節點池更新線程
        self._should_stop_update = False  # 停止更新標誌
        self._direct_mode_failed = False  # DIRECT 模式是否失敗

    # ============================================================
    # 區塊 B：預檢與初始化流程
    # ============================================================

    def check_initialization(self) -> Dict[str, bool]:
        """
        檢查初始化狀態

        Returns:
            檢查結果字典
        """
        clash_config = self.config.get("clash", {})
        binary_path = Path(clash_config.get("binary_path", "tools/bin/mihomo.exe"))
        config_path = Path(
            clash_config.get("config_path", "data/network/clash_config.yaml")
        )

        checks = {
            "clash_binary": binary_path.exists(),
            "clash_config": config_path.exists(),
            "data_dir": Path("data").exists(),
            "logs_dir": Path("logs/network").exists(),
        }

        return checks

    def initialize(self) -> bool:
        """
        首次初始化網路服務

        Returns:
            是否初始化成功
        """
        logger.info("[NetworkService] Starting initialization...")

        try:
            # 1. 檢查狀態
            checks = self.check_initialization()
            logger.info(f"[NetworkService] Initialization check: {checks}")

            # 2. 創建必要目錄
            Path("data").mkdir(parents=True, exist_ok=True)
            Path("logs/network").mkdir(parents=True, exist_ok=True)
            logger.info("[NetworkService] Directories created")

            # 3. 檢查 Clash 二進制
            if not checks["clash_binary"]:
                logger.error("[NetworkService] Clash binary not found")
                logger.error(
                    f"[NetworkService] Please ensure {self.config.get('clash', {}).get('binary_path')} exists"
                )
                return False

            # 4. 生成 Clash 配置（如果不存在）
            if not checks["clash_config"]:
                logger.info("[NetworkService] Generating default Clash config...")
                if not self._generate_default_config():
                    logger.error("[NetworkService] Failed to generate config")
                    return False

            self._initialized = True
            logger.info("[NetworkService] Initialization completed")
            return True

        except Exception as e:
            logger.error(f"[NetworkService] Initialization failed: {e}", exc_info=True)
            return False

    def _generate_default_config(self) -> bool:
        """
        生成預設的 Clash 配置（無節點版本）

        Returns:
            是否成功
        """
        try:
            clash_config = self.config.get("clash", {})
            config_path = clash_config.get(
                "config_path", "data/network/clash_config.yaml"
            )

            # 使用 RoutingRules 生成配置
            success = self.routing_rules.generate_and_save(
                output_path=config_path,
                nodes=None,  # 無節點，只使用 DIRECT
            )

            if success:
                logger.info(f"[NetworkService] Default config generated: {config_path}")

            return success

        except Exception as e:
            logger.error(f"[NetworkService] Failed to generate config: {e}")
            return False

    # ============================================================
    # 區塊 C：內部工具
    # ============================================================

    def _test_youtube_access(self) -> bool:
        """
        測試通過代理訪問 YouTube

        Returns:
            是否可以訪問
        """
        try:
            proxy_port = (
                self.config.get("clash", {}).get("proxy", {}).get("http_port", 7890)
            )
            proxies = {
                "http": f"http://127.0.0.1:{proxy_port}",
                "https": f"http://127.0.0.1:{proxy_port}",
            }

            test_url = self.config.get("network", {}).get(
                "test_url", "https://www.youtube.com"
            )
            response = requests.get(test_url, proxies=proxies, timeout=5)  # 改為 5 秒
            return response.status_code == 200
        except Exception as e:
            logger.debug(f"[NetworkService] YouTube access test failed: {e}")
            return False

    def _cleanup_residual_processes(self) -> int:
        """
        Clean up residual mihomo/clash processes before starting

        Returns:
            Number of processes killed
        """
        try:
            import psutil

            killed = 0
            target_names = ["mihomo.exe", "mihomo", "clash.exe", "clash"]

            for proc in psutil.process_iter(["name", "pid"]):
                if proc.info["name"] in target_names:
                    try:
                        proc.kill()
                        killed += 1
                        logger.debug(
                            f"[NetworkService] Killed residual process: {proc.info['name']} (PID: {proc.info['pid']})"
                        )
                    except (psutil.NoSuchProcess, psutil.AccessDenied):
                        pass

            return killed

        except Exception as e:
            logger.warning(
                f"[NetworkService] Failed to cleanup residual processes: {e}"
            )
            return 0

    # ============================================================
    # 區塊 D：啟動流程
    # ============================================================

    def start(self) -> bool:
        """
        啟動網路服務

        Returns:
            是否啟動成功
        """
        if not self.network_config.get("enabled", True):
            logger.info("[NetworkService] Network service disabled, skipping startup")
            return True

        # [Step 0] 清理殘留進程
        killed = self._cleanup_residual_processes()
        if killed > 0:
            logger.info(f"[NetworkService] Cleaned up {killed} residual process(es)")
            time.sleep(1)  # 等待進程完全終止

        # 檢查並初始化
        if not self._initialized:
            logger.info(
                "[NetworkService] Not initialized, starting auto-initialization..."
            )
            if not self.initialize():
                logger.error("[NetworkService] Initialization failed, cannot start")
                return False

        logger.info("[NetworkService] Starting network service...")

        try:
            # ========================================================================
            # 階段 1: TCP 測試和配置生成
            # ========================================================================
            if self.config.get("node_pool", {}).get("enabled", True):
                logger.info("[NetworkService] [1/6] Updating node pool (TCP test)...")
                tcp_count = self.node_pool.update_pool()
                logger.info(
                    f"[NetworkService] TCP test completed, available nodes: {tcp_count}"
                )

                # 重新生成 Clash 配置（包含 TCP 測試通過的節點）
                logger.info("[NetworkService] [2/6] Generating Clash config...")
                clash_config_path = self.config.get("clash", {}).get(
                    "config_path", "data/network/clash_config.yaml"
                )
                if not self.routing_rules.generate_and_save(
                    output_path=clash_config_path, nodes=self.node_pool.nodes
                ):
                    logger.warning(
                        "[NetworkService] Failed to generate Clash config, using existing config"
                    )
                else:
                    logger.info(
                        f"[NetworkService] Generated config with {len(self.node_pool.nodes)} nodes"
                    )

                # 啟動節點池定時更新（每 6 小時）
                logger.info(
                    "[NetworkService] [3/6] Starting node pool scheduled updater..."
                )
                self._start_node_pool_updater()

            # ========================================================================
            # 階段 2: 啟動 Clash
            # ========================================================================
            logger.info("[NetworkService] [4/6] Starting Clash daemon...")
            try:
                if not self.daemon.start():
                    logger.error("[NetworkService] Clash startup failed")
                    logger.error("[NetworkService] Please check:")
                    logger.error(
                        "[NetworkService]   1. Port may be occupied by another process"
                    )
                    logger.error(
                        "[NetworkService]   2. Clash config file may be incorrect"
                    )
                    logger.error(
                        "[NetworkService]   3. Another Clash instance may be running"
                    )
                    return False
            except Exception as e:
                logger.error(
                    f"[NetworkService] Clash startup exception: {e}", exc_info=True
                )
                return False

            # 等待 Clash API 就緒
            logger.info("[NetworkService] Waiting for Clash API to be ready...")
            time.sleep(2)

            # ========================================================================
            # 階段 3: 完整驗證（通過代理測試 YouTube）- 0.5 區塊優化
            # 改進：驗證直到找到足夠的可用節點，而非固定數量
            # ========================================================================
            logger.info(
                "[NetworkService] [5/6] Verifying nodes (testing YouTube access)..."
            )

            # 檢查現有可用池
            existing_verified = self.node_pool.get_verified_count()
            min_required = (
                self.config.get("node_pool", {})
                .get("verified_pool", {})
                .get("min_verified_nodes", 5)
            )

            if existing_verified >= min_required:
                logger.info(
                    f"[NetworkService] Verified pool already has {existing_verified} nodes, skipping full verification"
                )
                verified_count = existing_verified
            else:
                # 需要補充可用節點
                need_count = min_required - existing_verified
                logger.info(
                    f"[NetworkService] Need {need_count} more verified nodes (current: {existing_verified})"
                )
                self.node_pool.verify_nodes(self.clash_api, min_required=need_count)
                verified_count = self.node_pool.get_verified_count()

            if verified_count > 0:
                # 有可用節點，切換到最佳節點
                best_node = self.node_pool.get_best_verified_node()
                if best_node:
                    logger.info(
                        f"[NetworkService] Switching to best verified node: {best_node.get('name')}"
                    )
                    self.clash_api.switch_proxy("PROXY", best_node["name"])
                    logger.info(
                        f"[NetworkService] Verified pool has {verified_count} available nodes"
                    )
                    # [2026-02-07] 只在有可用節點時才注入環境變數
                    self.env_injector.inject()
                    logger.info("[NetworkService] Proxy environment injected")
            else:
                # 沒有可用節點，不注入代理，使用本地網路
                logger.warning(
                    "[NetworkService] No available VPN nodes, using local network (no proxy injected)"
                )

            # ========================================================================
            # 階段 4: 啟動後台服務
            # ========================================================================
            logger.info("[NetworkService] [6/6] Starting background services...")

            # 啟動節點切換器（定期切換，延遲啟動）
            if self.config.get("node_switcher", {}).get("enabled", True):
                self.node_switcher.start()

            # 啟動健康檢查（定期檢查，延遲啟動）
            self.health_checker.start()

            self._running = True
            logger.info("[NetworkService] Network service started successfully")
            return True

        except Exception as e:
            logger.error(f"[NetworkService] Startup failed: {e}", exc_info=True)
            self.stop()
            return False

    # ============================================================
    # 區塊 E：背景更新
    # ============================================================

    def _start_node_pool_updater(self) -> None:
        """
        啟動節點池定時更新線程

        0.5 區塊優化：
        - 每 N 小時補充可用節點
        - 每 M 小時健康檢查可用池
        - 可用池低於閾值時緊急補充
        """
        import threading
        import time

        # 獲取配置
        verified_pool_config = self.config.get("node_pool", {}).get("verified_pool", {})
        replenish_interval = verified_pool_config.get("replenish_interval", 12)  # 小時
        health_check_interval = verified_pool_config.get(
            "health_check_interval", 2
        )  # 小時
        # [FIX 2026-01-23] 提高默認閾值從3到5，更早觸發緊急補充
        emergency_threshold = verified_pool_config.get("emergency_threshold", 5)
        min_verified = verified_pool_config.get("min_verified_nodes", 5)

        def update_loop():
            """節點池更新循環"""
            logger.info(f"[NetworkService] Node pool updater started:")
            logger.info(
                f"[NetworkService]   - Replenish interval: {replenish_interval}h"
            )
            logger.info(
                f"[NetworkService]   - Health check interval: {health_check_interval}h"
            )
            logger.info(
                f"[NetworkService]   - Emergency threshold: {emergency_threshold}"
            )

            last_replenish = time.time()
            last_health_check = time.time()

            while not self._should_stop_update:
                try:
                    # 每 30 秒檢查一次
                    time.sleep(30)
                    if self._should_stop_update:
                        return

                    current_time = time.time()
                    current_verified = self.node_pool.get_verified_count()

                    # ========================================
                    # 緊急補充：可用池低於閾值
                    # ========================================
                    if current_verified < emergency_threshold:
                        logger.warning(
                            f"[NetworkService] Emergency: verified pool low ({current_verified} < {emergency_threshold})"
                        )
                        self._emergency_replenish()
                        last_replenish = current_time
                        continue

                    # ========================================
                    # 定期健康檢查
                    # ========================================
                    if current_time - last_health_check >= health_check_interval * 3600:
                        logger.info(
                            "[NetworkService] Starting scheduled health check..."
                        )
                        removed = self.node_pool.health_check_verified_pool(
                            self.clash_api
                        )
                        if removed > 0:
                            logger.info(
                                f"[NetworkService] Health check removed {removed} failed nodes"
                            )
                        last_health_check = current_time

                    # ========================================
                    # 定期補充可用節點
                    # ========================================
                    if current_time - last_replenish >= replenish_interval * 3600:
                        logger.info("[NetworkService] Starting scheduled replenish...")

                        # 🔥 修正: 先更新節點池（TCP 測試）
                        # 確保節點池是最新的，再進行同步
                        self.node_pool.update_pool()

                        # 🔥 方案 3: 與 Clash 同步，清理失效節點
                        # 在更新後同步，避免失效節點被重新添加
                        removed = self.node_pool.sync_with_clash(self.clash_api)
                        if removed > 0:
                            logger.info(
                                f"[NetworkService] Synced with Clash, removed {removed} invalid nodes"
                            )

                        # 補充可用節點
                        new_verified = self.node_pool.verify_nodes(
                            self.clash_api, min_required=min_verified
                        )
                        logger.info(
                            f"[NetworkService] Replenish completed: {new_verified} new verified nodes"
                        )

                        # 重新生成 Clash 配置
                        clash_config_path = self.config.get("clash", {}).get(
                            "config_path", "data/network/clash_config.yaml"
                        )
                        if self.routing_rules.generate_and_save(
                            output_path=clash_config_path, nodes=self.node_pool.nodes
                        ):
                            if self.clash_api.reload_config():
                                logger.info("[NetworkService] Clash config reloaded")

                        last_replenish = current_time

                except Exception as e:
                    logger.error(
                        f"[NetworkService] Node pool update error: {e}", exc_info=True
                    )
                    # 錯誤後等待 5 分鐘再重試
                    for _ in range(10):
                        if self._should_stop_update:
                            return
                        time.sleep(30)

        self._should_stop_update = False
        self._update_thread = threading.Thread(
            target=update_loop, daemon=True, name="NodePoolUpdater"
        )
        self._update_thread.start()

    def _emergency_replenish(self) -> None:
        """
        緊急補充可用節點

        當可用池低於閾值時觸發
        """
        logger.info("[NetworkService] Starting emergency replenish...")

        verified_pool_config = self.config.get("node_pool", {}).get("verified_pool", {})
        min_verified = verified_pool_config.get("min_verified_nodes", 5)

        try:
            # 先更新節點池
            self.node_pool.update_pool()

            # [V2 FIX] 更新節點池後，重新生成 Clash 配置並熱重載
            # 這確保 nodes_pool.json 和 clash_config.yaml 保持同步
            clash_config_path = self.config.get("clash", {}).get(
                "config_path", "data/network/clash_config.yaml"
            )
            if self.node_pool.nodes:
                logger.info(
                    f"[NetworkService] Regenerating Clash config with {len(self.node_pool.nodes)} nodes..."
                )
                config_success = self.routing_rules.generate_and_save(
                    output_path=clash_config_path,
                    nodes=self.node_pool.nodes,
                )
                if config_success:
                    # 熱重載 Clash 配置
                    reload_success = self.clash_api.reload_config()
                    if reload_success:
                        logger.info(
                            "[NetworkService] Clash config regenerated and reloaded"
                        )
                    else:
                        logger.warning(
                            "[NetworkService] Clash config regenerated but reload failed"
                        )
                else:
                    logger.warning("[NetworkService] Failed to regenerate Clash config")

            # 驗證直到找到足夠的可用節點
            new_verified = self.node_pool.verify_nodes(
                self.clash_api, min_required=min_verified
            )

            if new_verified > 0:
                # 切換到最佳節點
                best_node = self.node_pool.get_best_verified_node()
                if best_node:
                    self.clash_api.switch_proxy("PROXY", best_node["name"])
                    logger.info(
                        f"[NetworkService] Emergency replenish: switched to {best_node.get('name')}"
                    )

                logger.info(
                    f"[NetworkService] Emergency replenish completed: {new_verified} new nodes"
                )
            else:
                logger.error(
                    "[NetworkService] Emergency replenish failed: no working nodes found"
                )

        except Exception as e:
            logger.error(
                f"[NetworkService] Emergency replenish error: {e}", exc_info=True
            )

    # ============================================================
    # 區塊 F：網路模式切換
    # ============================================================

    def switch_to_local(self) -> bool:
        """
        切換到本地網路（不使用代理）

        用於系統關閉時，避免網路請求卡住

        Returns:
            是否成功切換
        """
        try:
            logger.info("[NetworkService] Switching to local network...")

            # 1. 切換 Clash 到 DIRECT 模式
            if self.clash_api:
                try:
                    self.clash_api.switch_proxy("PROXY", "DIRECT")
                    logger.info("[NetworkService] Switched Clash to DIRECT mode")
                except Exception as e:
                    logger.warning(f"[NetworkService] Failed to switch Clash: {e}")

            # 2. 清除環境變數中的代理設置
            import os

            cleared: List[str] = []
            for key in [
                "HTTP_PROXY",
                "HTTPS_PROXY",
                "http_proxy",
                "https_proxy",
                "ALL_PROXY",
                "all_proxy",
            ]:
                if key in os.environ:
                    del os.environ[key]
                    cleared.append(key)

            if cleared:
                logger.info(
                    f"[NetworkService] Cleared proxy env vars: {', '.join(cleared)}"
                )

            logger.info("[NetworkService] ✓ Switched to local network")
            return True

        except Exception as e:
            logger.error(f"[NetworkService] Failed to switch to local: {e}")
            return False

    # ============================================================
    # 區塊 G：生命週期管理
    # ============================================================

    def stop(self) -> bool:
        """
        停止網路服務

        Returns:
            是否停止成功
        """
        if not self._running:
            logger.warning("[NetworkService] Network service not running")
            return True

        logger.info("[NetworkService] Stopping network service...")

        try:
            # 停止節點池更新線程
            if self._update_thread and self._update_thread.is_alive():
                logger.info("[NetworkService] Stopping node pool updater thread...")
                self._should_stop_update = True
                self._update_thread.join(timeout=2)

            # 停止健康檢查
            self.health_checker.stop()

            # 停止節點切換器
            self.node_switcher.stop()

            # 清理環境變數
            self.env_injector.cleanup()

            # 停止 Clash 守護進程
            self.daemon.stop()

            self._running = False
            logger.info("[NetworkService] Network service stopped")
            return True

        except Exception as e:
            logger.error(f"[NetworkService] Stop failed: {e}", exc_info=True)
            return False

    def restart(self) -> bool:
        """
        重啟網路服務

        Returns:
            是否重啟成功
        """
        logger.info("[NetworkService] Restarting network service...")
        self.stop()
        time.sleep(2)
        return self.start()

    # ============================================================
    # 區塊 H：狀態查詢
    # ============================================================

    def is_running(self) -> bool:
        """
        檢查網路服務是否運行

        Returns:
            是否運行中
        """
        return self._running

    def is_connection_degraded(self) -> bool:
        """
        檢查連接是否處於降級狀態（DIRECT 模式失敗）

        Returns:
            True 表示連接降級，VPN 和 DIRECT 都不可用
        """
        return self._direct_mode_failed

    # ============================================================
    # 區塊 I：下載整合
    # ============================================================

    def switch_on_failure(self, error_type: str) -> bool:
        """
        下載失敗時觸發節點切換（對外接口）

        Args:
            error_type: 錯誤類型（network, timeout, SSL 等）

        Returns:
            是否切換成功
        """
        if not self._running:
            logger.warning("[NetworkService] Service not running, cannot switch")
            return False

        # 記錄當前節點失敗
        current_node = self.node_switcher.get_current_node()
        if current_node:
            node_name = current_node.get("name", "Unknown")
            self.node_pool.record_failure(node_name, error_type)
            logger.info(
                f"[NetworkService] Recorded failure for {node_name} ({error_type})"
            )

        # [FIX 2026-01-23] 統一使用小寫比對，修復 'SSL' vs 'network' 不一致問題
        error_type_lower = error_type.lower()
        if error_type_lower in ["network", "ssl", "timeout"]:
            logger.info(
                f"[NetworkService] Triggering node switch due to {error_type} error"
            )
            return self.node_switcher.switch_node(force=True)

        return False

    def record_download_success(self) -> None:
        """記錄下載成功（更新節點統計）"""
        current_node = self.node_switcher.get_current_node()
        if current_node:
            node_name = current_node.get("name", "Unknown")
            self.node_pool.record_success(node_name)

    # ============================================================
    # 區塊 J：狀態報告
    # ============================================================

    def get_status(self) -> Dict[str, Any]:
        """
        獲取網路服務狀態

        Returns:
            狀態字典
        """
        return {
            "running": self._running,
            "daemon": self.daemon.get_status(),
            "node_pool": self.node_pool.get_status(),
            "health": self.health_checker.get_status(),
        }

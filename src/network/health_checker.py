"""
[SPEC 02] Network Health Checker - 網路健康檢查器
定期檢查網路服務健康狀態

區塊結構：
    A. 初始化 - 配置載入和變數設置
    B. 生命週期管理 - 啟動/停止健康檢查
    C. 檢查循環 - 背景執行緒主循環
    D. 健康檢查主邏輯 - 執行所有檢查項目
    E. 個別檢查函數 - Clash API/代理/YouTube 檢查
    F. 自動恢復 - 失敗時的恢復機制
    G. 狀態查詢 - 取得目前健康狀態
"""

import logging
import threading
import time
from typing import TYPE_CHECKING, Any, Dict, List, Optional

import requests

if TYPE_CHECKING:
    from .clash_api import ClashAPIClient
    from .daemon import ClashDaemon
    from .node_switcher import NodeSwitcher

logger = logging.getLogger(__name__)


class NetworkHealthChecker:
    """網路健康檢查器"""

    # ============================================================
    # 區塊 A：初始化
    # ============================================================

    def __init__(
        self,
        config: Dict[str, Any],
        daemon: "ClashDaemon",
        clash_api: Optional["ClashAPIClient"] = None,
        node_switcher: Optional["NodeSwitcher"] = None,
    ):
        """
        Initialize health checker

        Args:
            config: Configuration dictionary
            daemon: Clash daemon instance
            clash_api: Clash API client (optional)
            node_switcher: Node switcher for auto-recovery (optional)
        """
        self.config = config
        # FIX: health_check config is at top level after merge
        self.health_config = config.get("health_check", {})
        self.daemon = daemon
        self.clash_api = clash_api
        self.node_switcher = node_switcher

        self.interval = self.health_config.get("interval", 60)
        # FIX: test_url is in network config at top level
        self.test_url = config.get("network", {}).get(
            "test_url", "https://www.youtube.com"
        )
        # 從配置讀取啟用的檢查項目
        self._enabled_checks: List[str] = self.health_config.get(
            "checks",
            ["clash_process", "clash_api", "proxy_connectivity", "youtube_access"],
        )

        self._running = False
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._last_status: Dict[str, Any] = {}
        self._last_check_time: Optional[float] = None

        # 連續失敗計數器，防止快速重啟迴圈
        self._consecutive_failures: Dict[str, int] = {}
        self._max_consecutive_failures = 3  # 連續失敗超過此數才執行恢復

    # ============================================================
    # 區塊 B：生命週期管理
    # ============================================================

    def start(self) -> None:
        """啟動健康檢查"""
        if self._running:
            logger.warning("[NetworkHealth] Health checker already running")
            return

        self._running = True
        self._thread = threading.Thread(target=self._check_loop, daemon=True)
        self._thread.start()

        logger.info(
            f"[NetworkHealth] Health checker started (interval: {self.interval}s)"
        )

    def stop(self) -> None:
        """停止健康檢查"""
        if not self._running:
            return

        self._running = False
        self._stop_event.set()  # 中斷 sleep，令執行緒快速結束
        if self._thread:
            self._thread.join(timeout=10)

        logger.info("[NetworkHealth] Health checker stopped")

    # ============================================================
    # 區塊 C：檢查循環
    # ============================================================

    def _check_loop(self) -> None:
        """檢查循環（使用 Event 實現可中斷等待）"""
        # 首次啟動時先等待，避免與初始測試衝突
        logger.info(
            f"[NetworkHealth] Will start periodic checks in {self.interval} seconds"
        )
        if self._stop_event.wait(self.interval):
            return  # 收到停止信號

        while self._running:
            try:
                self.check_health()
            except Exception as e:
                logger.error(f"[NetworkHealth] Check failed: {e}", exc_info=True)

            # 使用 Event.wait 代替 time.sleep，可被 stop() 中斷
            if self._stop_event.wait(self.interval):
                return  # 收到停止信號

    # ============================================================
    # 區塊 D：健康檢查主邏輯
    # ============================================================

    def check_health(self) -> Dict[str, bool]:
        """
        執行健康檢查（僅執行配置中啟用的檢查項目）

        Returns:
            檢查結果字典，可包含：
            - clash_process: Clash 進程是否運行
            - clash_api: Clash API 是否響應
            - proxy_connectivity: 代理是否連通
            - youtube_access: YouTube 是否可訪問
        """
        check_map = {
            "clash_process": lambda: self.daemon.is_running(),
            "clash_api": self._check_clash_api,
            "proxy_connectivity": self._check_proxy,
            "youtube_access": self._check_youtube,
        }

        results: Dict[str, bool] = {}
        for check_name in self._enabled_checks:
            if check_name in check_map:
                results[check_name] = check_map[check_name]()

        self._last_status = results
        self._last_check_time = time.time()

        # 更新連續失敗計數器
        for check_name, passed in results.items():
            if passed:
                self._consecutive_failures[check_name] = 0
            else:
                self._consecutive_failures[check_name] = (
                    self._consecutive_failures.get(check_name, 0) + 1
                )

        # 記錄結果
        if all(results.values()):
            logger.debug("[NetworkHealth] All checks passed")
        else:
            failed = [k for k, v in results.items() if not v]
            logger.warning(f"[NetworkHealth] Checks failed: {', '.join(failed)}")

            # 自動恢復（僅在連續失敗達到閾值時觸發，防止快速重啟迴圈）
            if self.health_config.get("auto_recovery", True):
                recoverable = [
                    k
                    for k in failed
                    if self._consecutive_failures.get(k, 0)
                    >= self._max_consecutive_failures
                ]
                if recoverable:
                    self._auto_recover(recoverable)

        return results

    # ============================================================
    # 區塊 E：個別檢查函數
    # ============================================================

    def _check_clash_api(self) -> bool:
        """
        檢查 Clash API 是否響應

        Returns:
            True 如果 API 響應正常，否則 False
        """
        if not self.clash_api:
            return True  # 如果沒有 API 客戶端，跳過檢查

        try:
            # 檢查 API 端口是否響應
            version = self.clash_api.get_version()
            if version:
                logger.debug(f"[NetworkHealth] Clash API OK (version: {version})")
                return True
            return False
        except Exception as e:
            logger.debug(f"[NetworkHealth] Clash API check failed: {e}")
            return False

    def _check_proxy(self) -> bool:
        """
        檢查代理連通性（使用 HTTPS 確保準確測試）

        測試目標: https://www.google.com

        Returns:
            True 如果代理連通，否則 False
        """
        try:
            proxies = {
                "http": f"http://127.0.0.1:{self.config.get('network', {}).get('proxy_port', 7890)}",
                "https": f"http://127.0.0.1:{self.config.get('network', {}).get('proxy_port', 7890)}",
            }

            # 使用 HTTPS 測試，更準確反映代理狀態
            response = requests.get(
                "https://www.google.com", proxies=proxies, timeout=5
            )

            return response.status_code == 200

        except Exception as e:
            logger.debug(f"[NetworkHealth] Proxy check failed: {e}")
            return False

    def _check_youtube(self) -> bool:
        """
        檢查 YouTube 訪問

        測試目標: self.test_url (預設 https://www.youtube.com)

        [FIX 2026-01-23] 必須通過代理檢查 YouTube，否則無法準確反映 VPN 狀態

        Returns:
            True 如果 YouTube 可訪問，否則 False
        """
        try:
            # [FIX 2026-01-23] 使用代理進行 YouTube 訪問測試
            proxy_port = self.config.get("network", {}).get("proxy_port", 7890)
            proxies = {
                "http": f"http://127.0.0.1:{proxy_port}",
                "https": f"http://127.0.0.1:{proxy_port}",
            }

            response = requests.get(
                self.test_url,
                proxies=proxies,  # 通過代理訪問
                timeout=10,
                verify=True,  # SSL 驗證
            )

            if response.status_code == 200:
                logger.debug("[NetworkHealth] YouTube access via proxy OK")
                return True
            else:
                logger.debug(
                    f"[NetworkHealth] YouTube returned status: {response.status_code}"
                )
                return False

        except requests.exceptions.SSLError as e:
            logger.warning(f"[NetworkHealth] YouTube check SSL error: {e}")
            return False
        except Exception as e:
            logger.debug(f"[NetworkHealth] YouTube check failed: {e}")
            return False

    # ============================================================
    # 區塊 F：自動恢復
    # ============================================================

    def _auto_recover(self, failed_checks: List[str]) -> None:
        """
        自動恢復

        Args:
            failed_checks: 連續失敗達閾值的檢查項目列表

        恢復策略：
            - clash_process 失敗 → 重啟 Clash
            - clash_api 失敗 → 重啟 Clash
            - proxy_connectivity 失敗 → 切換節點
            - youtube_access 失敗 → 切換節點
        """
        logger.info(
            f"[NetworkHealth] Attempting auto recovery: {', '.join(failed_checks)}"
        )

        # Clash 進程或 API 異常 → 重啟
        if "clash_process" in failed_checks or "clash_api" in failed_checks:
            logger.info("[NetworkHealth] Restarting Clash process...")
            try:
                self.daemon.restart()
                # 重啟後重置所有連續失敗計數器
                self._consecutive_failures.clear()
            except Exception as e:
                logger.error(f"[NetworkHealth] Clash restart failed: {e}")
            return  # 重啟後先等待下次檢查再判斷

        # 代理或 YouTube 訪問失敗（但 Clash 本身正常）→ 切換節點
        if "proxy_connectivity" in failed_checks or "youtube_access" in failed_checks:
            if self.node_switcher:
                # [FIX 2026-02-07] 檢查可用節點數量，決定恢復策略
                try:
                    from .node_pool_manager import NodePoolManager

                    if hasattr(self.node_switcher, "node_pool") and isinstance(
                        self.node_switcher.node_pool, NodePoolManager
                    ):
                        verified_count = len(
                            self.node_switcher.node_pool.verified_nodes
                        )
                        emergency_threshold = (
                            self.config.get("node_pool", {})
                            .get("verified_pool", {})
                            .get("emergency_threshold", 5)
                        )

                        # 如果可用節點數低於緊急閾值，直接嘗試 DIRECT 模式
                        if verified_count < emergency_threshold:
                            logger.warning(
                                f"[NetworkHealth] Verified nodes critically low ({verified_count}/{emergency_threshold}), "
                                f"attempting DIRECT mode fallback"
                            )
                            # 嘗試切換到 DIRECT 模式
                            if hasattr(self.node_switcher, "_switch_to_direct"):
                                if self.node_switcher._switch_to_direct():
                                    logger.info(
                                        "[NetworkHealth] Fallback to DIRECT mode successful"
                                    )
                                    self._consecutive_failures.pop(
                                        "proxy_connectivity", None
                                    )
                                    self._consecutive_failures.pop(
                                        "youtube_access", None
                                    )
                                    return
                                else:
                                    logger.error(
                                        "[NetworkHealth] DIRECT mode fallback failed"
                                    )
                except Exception as e:
                    logger.debug(
                        f"[NetworkHealth] Error checking node pool status: {e}"
                    )

                # 正常切換節點流程
                logger.info(
                    "[NetworkHealth] Switching node due to connectivity failure..."
                )
                try:
                    success = self.node_switcher.switch_node(force=True)
                    if success:
                        logger.info("[NetworkHealth] Node switched successfully")
                        # 切換成功，重置代理相關的連續失敗計數器
                        self._consecutive_failures.pop("proxy_connectivity", None)
                        self._consecutive_failures.pop("youtube_access", None)
                    else:
                        logger.warning("[NetworkHealth] Node switch failed")
                except Exception as e:
                    logger.error(f"[NetworkHealth] Node switch error: {e}")
            else:
                logger.warning(
                    "[NetworkHealth] No node_switcher available, cannot switch node"
                )

    # ============================================================
    # 區塊 G：狀態查詢
    # ============================================================

    def get_status(self) -> Dict[str, Any]:
        """
        獲取健康狀態

        Returns:
            狀態字典，包含：
            - running: 是否正在運行
            - last_check: 最後一次檢查結果
            - last_check_time: 上次檢查時間戳
            - healthy: 是否健康（全部通過）
            - consecutive_failures: 各項目連續失敗次數
        """
        return {
            "running": self._running,
            "last_check": self._last_status,
            "last_check_time": self._last_check_time,
            "healthy": all(self._last_status.values()) if self._last_status else None,
            "consecutive_failures": dict(self._consecutive_failures),
        }

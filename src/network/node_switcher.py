"""
[SPEC 02] Node Switcher - 節點切換器
定時自動切換代理節點

區塊結構：
    A. 初始化 - 配置載入與變數設置
    B. 生命週期管理 - 啟動/停止
    C. 切換循環 - 背景執行緒主迴圈
    D. 核心切換邏輯 - 執行節點切換流程
    E. 節點選擇與執行 - 策略選擇、實際切換
    F. 連線驗證與降級 - YouTube 驗證、DIRECT 模式
    G. 工具與查詢 - 節點標識、當前節點
"""

import logging
import threading
import time
import requests
from typing import Dict, Any, Optional

from core.event_bus import event_bus, EventType

logger = logging.getLogger(__name__)


class NodeSwitcher:
    """節點切換器"""

    # ============================================================
    # 區塊 A：初始化
    # ============================================================

    def __init__(self, config: Dict[str, Any], node_pool_manager, clash_api=None):
        """
        初始化節點切換器

        Args:
            config: 配置字典
            node_pool_manager: 節點池管理器實例
            clash_api: Clash API 客戶端（可選）
        """
        self.config = config
        self.switcher_config = config.get("node_switcher", {})
        self.node_pool = node_pool_manager
        self.clash_api = clash_api

        # 主動定時切換節點，避免單一 IP 被 YouTube 標記
        self.enabled = self.switcher_config.get("enabled", True)  # 預設開啟
        self.interval = self.switcher_config.get("interval", 6) * 3600  # 6 小時
        self.strategy = self.switcher_config.get("strategy", "quality")
        self.max_retries = self.switcher_config.get("max_retries", 3)

        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._current_node: Optional[Dict[str, Any]] = None
        self._failed_nodes = set()  # 記錄失敗的節點

    # ============================================================
    # 區塊 B：生命週期管理
    # ============================================================

    def start(self) -> None:
        """啟動節點切換器"""
        if self._running:
            logger.warning("[NodeSwitcher] Node switcher already running")
            return

        self._running = True
        self._thread = threading.Thread(target=self._switch_loop, daemon=True)
        self._thread.start()

        logger.info(
            f"[NodeSwitcher] Node switcher started (interval: {self.interval / 3600}h)"
        )

    def stop(self) -> None:
        """停止節點切換器"""
        if not self._running:
            return

        self._running = False
        if self._thread:
            self._thread.join(timeout=5)

        logger.info("[NodeSwitcher] Node switcher stopped")

    # ============================================================
    # 區塊 C：切換循環
    # ============================================================

    def _switch_loop(self) -> None:
        """切換循環"""
        # 首次啟動時先等待，避免與初始測試衝突
        logger.info(
            f"[NodeSwitcher] Will start periodic switching in {self.interval / 3600} hours"
        )
        time.sleep(self.interval)

        while self._running:
            try:
                self.switch_node()
                time.sleep(self.interval)
            except Exception as e:
                logger.error(f"[NodeSwitcher] Switch failed: {e}", exc_info=True)
                time.sleep(60)  # 失敗後等待 1 分鐘

    # ============================================================
    # 區塊 D：核心切換邏輯
    # ============================================================

    def switch_node(self, force: bool = False) -> bool:
        """
        切換節點

        [FIX 2026-01-23] 優先從 verified_nodes 選擇，確保 SSL 驗證通過

        Args:
            force: 是否強制切換

        Returns:
            是否切換成功
        """
        logger.info("[NodeSwitcher] Starting node switch...")

        # [FIX 2026-01-23] 優先從 verified_nodes 獲取，然後降級到 nodes
        # 優先使用已驗證 SSL OK 的節點
        if self.node_pool.verified_nodes:
            available_nodes = [
                node
                for node in self.node_pool.verified_nodes
                if self._get_node_key(node) not in self._failed_nodes
                and node.get("ssl_ok", True)  # 確保 SSL OK
                and not self.node_pool.is_blacklisted(
                    node.get("name", "")
                )  # 排除黑名單
            ]
            if available_nodes:
                logger.info(
                    f"[NodeSwitcher] Using {len(available_nodes)} verified nodes"
                )
            else:
                logger.warning(
                    "[NodeSwitcher] No verified nodes available, falling back to unverified"
                )
                available_nodes = [
                    node
                    for node in self.node_pool.nodes
                    if self._get_node_key(node) not in self._failed_nodes
                    and not self.node_pool.is_blacklisted(node.get("name", ""))
                ]
        else:
            # 降級：使用未驗證的 nodes
            available_nodes = [
                node
                for node in self.node_pool.nodes
                if self._get_node_key(node) not in self._failed_nodes
                and not self.node_pool.is_blacklisted(node.get("name", ""))
            ]

        if not available_nodes:
            logger.warning("[NodeSwitcher] No available nodes, trying DIRECT mode")
            return self._switch_to_direct()

        # [FIX 2026-01-23] 按質量排序，SSL OK 優先
        sorted_nodes = sorted(
            available_nodes,
            key=lambda x: (
                0 if x.get("ssl_ok", False) else 1,  # SSL OK 優先
                -x.get("success_rate", 0),  # 成功率高優先
                x.get("latency", 9999),  # 延遲低優先
                -x.get("last_test", 0),  # 最近測試優先
            ),
        )

        # 限制嘗試次數（最多嘗試 5 個節點，減少時間）
        max_attempts = min(len(sorted_nodes), 5)
        logger.info(f"[NodeSwitcher] Will try {max_attempts} nodes")

        # 嘗試每個節點
        for i, node in enumerate(sorted_nodes[:max_attempts], 1):
            node_name = node.get("name", "Unknown")
            node_key = self._get_node_key(node)

            # 跳過當前節點（除非強制切換）
            if not force and node == self._current_node:
                logger.debug(
                    f"[NodeSwitcher] [{i}/{max_attempts}] Skipping current node: {node_name}"
                )
                continue

            logger.info(f"[NodeSwitcher] [{i}/{max_attempts}] Trying node: {node_name}")

            # 執行切換
            if self._do_switch(node):
                self._current_node = node
                logger.info(f"[NodeSwitcher] Switched to node: {node_name}")

                # 發送節點切換事件到 UI
                event_bus.publish(
                    EventType.NODE_SWITCHED,
                    {"node_name": node_name, "node_type": node.get("type", "unknown")},
                )

                # 驗證連通性
                logger.info(f"[NodeSwitcher] Verifying connectivity...")
                if self._verify_connectivity():
                    logger.info(f"[NodeSwitcher] Node available: {node_name}")
                    self._failed_nodes.discard(node_key)  # 清除失敗記錄
                    return True
                else:
                    logger.warning(f"[NodeSwitcher] Node unavailable: {node_name}")
                    self._failed_nodes.add(node_key)
            else:
                # 🔥 方案 2: 切換失敗時從節點池中移除
                logger.warning(
                    f"[NodeSwitcher] Switch failed (node may not exist in Clash): {node_name}"
                )
                self._failed_nodes.add(node_key)

                # 從節點池中永久移除該節點
                self.node_pool.remove_node(node_name)
                logger.info(
                    f"[NodeSwitcher] Removed invalid node from pool: {node_name}"
                )

        # 所有 VPN 節點都失敗，嘗試 DIRECT
        logger.warning("[NodeSwitcher] All VPN nodes failed, trying DIRECT mode")

        if self._switch_to_direct():
            return True

        # [FIX 2026-01-23] VPN 和 DIRECT 都失敗，發送 NETWORK_DOWN 事件
        logger.error(
            "[NodeSwitcher] All nodes failed including DIRECT - network unavailable"
        )
        event_bus.publish(
            EventType.NETWORK_DOWN,
            {
                "reason": "all_nodes_failed",
                "message": "All VPN nodes and DIRECT mode failed to connect",
                "failed_count": len(self._failed_nodes),
            },
        )
        return False

    # ============================================================
    # 區塊 E：節點選擇與執行
    # ============================================================

    def _select_node(self) -> Optional[Dict[str, Any]]:
        """
        根據策略選擇節點

        Returns:
            選中的節點
        """
        if self.strategy == "quality":
            # 傳遞失敗節點列表，避免重複選擇
            return self.node_pool.get_best_node(exclude_nodes=self._failed_nodes)
        elif self.strategy == "random":
            import random

            # 過濾掉失敗的節點
            available_nodes = [
                node
                for node in self.node_pool.nodes
                if self._get_node_key(node) not in self._failed_nodes
            ]
            return random.choice(available_nodes) if available_nodes else None
        elif self.strategy == "round_robin":
            # TODO: 實作輪詢策略
            return self.node_pool.get_best_node(exclude_nodes=self._failed_nodes)
        else:
            return self.node_pool.get_best_node(exclude_nodes=self._failed_nodes)

    def _do_switch(self, node: Dict[str, Any]) -> bool:
        """
        執行節點切換

        Args:
            node: 節點配置

        Returns:
            是否成功
        """
        if not self.clash_api:
            logger.warning("[NodeSwitcher] Clash API not initialized")
            return False

        try:
            node_name = node.get("name", "")
            return self.clash_api.switch_proxy("PROXY", node_name)
        except Exception as e:
            logger.error(f"[NodeSwitcher] Switch failed: {e}")
            return False

    # ============================================================
    # 區塊 F：連線驗證與降級
    # ============================================================

    def _verify_connectivity(self) -> bool:
        """
        驗證連通性（通過代理訪問 YouTube）

        Returns:
            是否連通
        """
        test_url = self.config.get("network", {}).get(
            "test_url", "https://www.youtube.com"
        )

        try:
            # 通過 Clash 代理訪問
            proxy_port = (
                self.config.get("clash", {}).get("proxy", {}).get("http_port", 7890)
            )
            proxies = {
                "http": f"http://127.0.0.1:{proxy_port}",
                "https": f"http://127.0.0.1:{proxy_port}",
            }

            response = requests.get(test_url, proxies=proxies, timeout=5)  # 改為 5 秒
            return response.status_code == 200
        except Exception as e:
            logger.debug(f"[NodeSwitcher] Connectivity test failed: {e}")
            return False

    def _switch_to_direct(self) -> bool:
        """
        切換到 DIRECT 模式（本地網路）

        Returns:
            是否成功
        """
        try:
            logger.info("[NodeSwitcher] Trying to switch to DIRECT mode...")

            if not self.clash_api:
                logger.warning("[NodeSwitcher] Clash API not initialized")
                return False

            # 切換到 DIRECT
            if self.clash_api.switch_proxy("PROXY", "DIRECT"):
                logger.info("[NodeSwitcher] Switched to DIRECT mode")

                # 驗證 DIRECT 模式是否可用
                if self._verify_connectivity():
                    logger.info("[NodeSwitcher] DIRECT mode available")
                    self._current_node = {"name": "DIRECT", "type": "direct"}

                    # 發送節點切換事件到 UI
                    event_bus.publish(
                        EventType.NODE_SWITCHED,
                        {"node_name": "DIRECT", "node_type": "direct"},
                    )
                    return True
                else:
                    logger.error("[NodeSwitcher] DIRECT mode cannot access YouTube")
                    return False
            else:
                logger.error("[NodeSwitcher] Failed to switch to DIRECT")
                return False

        except Exception as e:
            logger.error(f"[NodeSwitcher] Exception switching to DIRECT: {e}")
            return False

    # ============================================================
    # 區塊 G：工具與查詢
    # ============================================================

    def _get_node_key(self, node: Dict[str, Any]) -> str:
        """
        獲取節點唯一標識

        Args:
            node: 節點配置

        Returns:
            節點標識
        """
        return f"{node.get('server', '')}:{node.get('port', '')}"

    def get_current_node(self) -> Optional[Dict[str, Any]]:
        """
        獲取當前節點

        Returns:
            當前節點配置
        """
        return self._current_node

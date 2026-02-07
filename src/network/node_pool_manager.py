"""
[SPEC 02] Node Pool Manager - 節點清單管理器
管理免費代理節點的獲取、測試和維護

區塊結構：
    A. 初始化 - 配置載入、檔案路徑、資料載入
    B. 節點池更新與抓取 - 更新流程、從外部源獲取節點
    C. 節點解析 - Clash 配置解析、Base64 節點解析
    D. 節點處理 - 去重、配置修復
    E. TCP 測試 - 基本連通性測試
    F. 代理驗證 - 通過代理訪問 YouTube 驗證節點
    G. 已驗證池管理 - 可用節點池的增刪查、健康檢查
    H. 最佳節點選取 - 多條件排序選擇最佳節點
    I. 持久化 - 節點池/已驗證池的載入與儲存
    J. 狀態查詢 - 節點池狀態報告
    K. 節點統計 - 成功/失敗記錄、成功率計算
    L. 黑名單管理 - 黑名單增刪查、過期清理
    M. Clash 同步 - 與 Clash 配置同步、節點移除
    N. 配置重生成 - 重新生成 Clash 配置、完整更新流程
"""

import logging
import json
import time
import requests
import base64
from pathlib import Path
from typing import TYPE_CHECKING, List, Dict, Any, Optional
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime

if TYPE_CHECKING:
    from .clash_api import ClashAPIClient

logger = logging.getLogger(__name__)


class NodePoolManager:
    """節點池管理器"""

    # ============================================================
    # 區塊 A：初始化
    # ============================================================

    def __init__(self, config: Dict[str, Any]):
        """
        Initialize node pool manager

        Args:
            config: Configuration dictionary
        """
        self.config = config
        # FIX: node_pool config is at top level after merge
        self.pool_config = config.get("node_pool", {})

        # 可用池配置
        self.verified_pool_config = self.pool_config.get("verified_pool", {})

        self.pool_file = Path("data/network/nodes_pool.json")
        self.history_file = Path("data/network/nodes_history.json")
        self.verified_pool_file = Path("data/network/verified_nodes.json")
        self.stats_file = Path("data/network/node_stats.json")  # 節點統計文件
        self.blacklist_file = Path(
            "data/network/node_blacklist.json"
        )  # [FIX 2026-01-23] 黑名單持久化

        self.nodes: List[Dict[str, Any]] = []
        self.verified_nodes: List[Dict[str, Any]] = []  # 已驗證可用的節點池
        self.node_stats: Dict[str, Dict[str, Any]] = {}  # 節點統計數據
        self.blacklist: Dict[str, Dict[str, Any]] = {}  # [FIX 2026-01-23] 節點黑名單

        self.load_pool()
        self._load_verified_pool()
        self._load_node_stats()
        self._load_blacklist()  # [FIX 2026-01-23]

    # ============================================================
    # 區塊 B：節點池更新與抓取
    # ============================================================

    def update_pool(self) -> int:
        """
        更新節點池

        Returns:
            新增節點數量
        """
        logger.info("[NodePool] Starting node pool update...")

        # 從配置載入節點源
        sources = self.config.get("node_sources", {}).get("sources", [])

        if not sources:
            logger.warning("[NodePool] No node sources configured")
            return 0

        all_nodes = []

        # 並行獲取所有節點源
        with ThreadPoolExecutor(max_workers=5) as executor:
            futures = {
                executor.submit(self._fetch_source, source): source
                for source in sources
                if source.get("enabled", True)
            }

            for future in as_completed(futures):
                source = futures[future]
                try:
                    nodes = future.result()
                    all_nodes.extend(nodes)
                    logger.info(
                        f"[NodePool] Fetched {len(nodes)} nodes from {source['name']}"
                    )
                except Exception as e:
                    logger.error(f"[NodePool] Fetch failed {source['name']}: {e}")

        # 去重
        unique_nodes = self._deduplicate_nodes(all_nodes)
        logger.info(f"[NodePool] After deduplication: {len(unique_nodes)} nodes")

        # 測試節點
        if self.pool_config.get("test", {}).get("enabled", True):
            tested_nodes = self._test_nodes(unique_nodes)
        else:
            tested_nodes = unique_nodes

        # 保存節點池
        old_count = len(self.nodes)
        self.nodes = tested_nodes
        self.save_pool()

        # [FIX 2026-01-23] 清理 verified_nodes 中已不存在於新節點池的舊節點
        self._cleanup_stale_verified_nodes()

        new_count = len(self.nodes) - old_count
        logger.info(f"[NodePool] Node pool update completed, added {new_count} nodes")

        return new_count

    # ============================================================
    # 區塊 C：節點解析
    # ============================================================

    def _fetch_source(self, source: Dict[str, Any]) -> List[Dict[str, Any]]:
        """
        從單個源獲取節點

        Args:
            source: 節點源配置

        Returns:
            節點列表
        """
        try:
            response = requests.get(source["url"], timeout=10)
            response.raise_for_status()

            if source["type"] == "clash":
                return self._parse_clash_config(response.text, source["name"])
            elif source["type"] == "base64":
                return self._parse_base64_nodes(response.text, source["name"])
            else:
                logger.warning(f"[NodePool] Unsupported type: {source['type']}")
                return []

        except Exception as e:
            logger.error(f"[NodePool] Fetch failed {source['url']}: {e}")
            return []

    def _parse_clash_config(
        self, content: str, source_name: str
    ) -> List[Dict[str, Any]]:
        """
        解析 Clash 配置

        Args:
            content: YAML 內容
            source_name: 來源名稱

        Returns:
            節點列表
        """
        try:
            import yaml

            data = yaml.safe_load(content)
            proxies = data.get("proxies", [])

            nodes = []
            for proxy in proxies:
                if isinstance(proxy, dict):
                    node = proxy.copy()
                    node["source"] = source_name
                    node["added_at"] = datetime.now().isoformat()

                    # 自動修復節點配置
                    node = self._fix_node_config(node)

                    nodes.append(node)

            return nodes
        except Exception as e:
            logger.error(f"[NodePool] Failed to parse Clash config: {e}")
            return []

    def _parse_base64_nodes(
        self, content: str, source_name: str
    ) -> List[Dict[str, Any]]:
        """
        解析 Base64 編碼的節點

        Args:
            content: Base64 內容
            source_name: 來源名稱

        Returns:
            節點列表
        """
        try:
            # 解碼 Base64
            decoded = base64.b64decode(content).decode("utf-8")
            lines = decoded.strip().split("\n")

            nodes = []
            for line in lines:
                line = line.strip()
                if not line:
                    continue

                # 簡單解析（實際需要更複雜的解析邏輯）
                if (
                    line.startswith("vmess://")
                    or line.startswith("trojan://")
                    or line.startswith("ss://")
                ):
                    node = {
                        "raw": line,
                        "source": source_name,
                        "added_at": datetime.now().isoformat(),
                    }
                    nodes.append(node)

            return nodes
        except Exception as e:
            logger.error(f"[NodePool] Failed to parse Base64 nodes: {e}")
            return []

    # ============================================================
    # 區塊 D：節點處理
    # ============================================================

    def _deduplicate_nodes(self, nodes: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        節點去重

        Args:
            nodes: 節點列表

        Returns:
            去重後的節點列表
        """
        seen = set()
        unique = []

        for node in nodes:
            # 使用 server + port 作為唯一標識
            key = f"{node.get('server')}:{node.get('port')}"
            if key not in seen:
                seen.add(key)
                unique.append(node)

        return unique

    def _fix_node_config(self, node: Dict[str, Any]) -> Dict[str, Any]:
        """
        自動修復節點配置中的常見錯誤

        Args:
            node: 節點配置

        Returns:
            修復後的節點配置
        """
        node_type = node.get("type", "").lower()
        port = node.get("port", 0)

        # 修復 port 類型（有些節點源的 port 是字串）
        if isinstance(port, str):
            try:
                port = int(port)
                node["port"] = port
            except ValueError:
                logger.warning(
                    f"[NodePool] Invalid port value: {port} for {node.get('name')}"
                )
                port = 0
                node["port"] = 0

        # 修復節點名稱（移除特殊字符，避免 Clash API 400 錯誤）
        if "name" in node:
            original_name = node["name"]
            # 移除 emoji 和特殊字符，只保留字母、數字、中文、空格、連字符、底線、方括號
            import re

            # 移除 emoji（Unicode 範圍）
            cleaned_name = re.sub(r"[\U0001F000-\U0001F9FF]", "", original_name)
            # 移除其他特殊字符，保留基本字符
            cleaned_name = re.sub(r"[|:@#$%^&*()+={}\\<>?/~`]", "", cleaned_name)
            # 移除多餘空格
            cleaned_name = re.sub(r"\s+", " ", cleaned_name).strip()
            # 如果名稱為空，生成一個
            if not cleaned_name:
                cleaned_name = f"node-{node.get('server', 'unknown')}-{port}"
            node["name"] = cleaned_name

        # 修復 VLESS/VMess 的 TLS 配置
        if node_type in ["vless", "vmess"]:
            # 規則 1: 443 端口通常需要 TLS
            if port == 443 and node.get("servername"):
                if not node.get("tls"):
                    logger.debug(
                        f"[NodePool] Fix {node.get('name')}: enabling TLS for port 443"
                    )
                    node["tls"] = True

            # 規則 2: 有 servername 通常需要 TLS
            if node.get("servername") and not node.get("tls"):
                logger.debug(
                    f"[NodePool] Fix {node.get('name')}: servername exists, enabling TLS"
                )
                node["tls"] = True

            # 規則 3: WebSocket 路徑包含 security=tls
            if node.get("network") == "ws":
                ws_opts = node.get("ws-opts", {})
                path = ws_opts.get("path", "")
                if "security=tls" in path and not node.get("tls"):
                    logger.debug(
                        f"[NodePool] Fix {node.get('name')}: WS path contains security=tls, enabling TLS"
                    )
                    node["tls"] = True

            # 規則 4: gRPC 通常使用 TLS
            if node.get("network") == "grpc" and port == 443:
                if not node.get("tls"):
                    logger.debug(
                        f"[NodePool] Fix {node.get('name')}: gRPC + port 443, enabling TLS"
                    )
                    node["tls"] = True

        # 修復 Trojan 配置（Trojan 總是使用 TLS）
        if node_type == "trojan":
            if not node.get("tls"):
                node["tls"] = True
            if not node.get("skip-cert-verify"):
                node["skip-cert-verify"] = True  # Trojan 通常需要跳過證書驗證

        # 修復 Hysteria2 配置
        if node_type == "hysteria2":
            # Hysteria2 使用自己的加密，不需要 TLS 字段
            # 但需要確保有 password 或 auth
            if not node.get("password") and not node.get("auth"):
                logger.warning(
                    f"[NodePool] {node.get('name')}: Hysteria2 missing password/auth"
                )

        return node

    # ============================================================
    # 區塊 E：TCP 測試
    # ============================================================

    def _test_nodes(self, nodes: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        測試節點連通性（只做 TCP 測試）

        Args:
            nodes: 節點列表

        Returns:
            可用節點列表
        """
        logger.info(f"[NodePool] Starting TCP test for {len(nodes)} nodes...")

        test_config = self.pool_config.get("test", {})
        max_workers = test_config.get("max_workers", 20)

        alive_nodes = []

        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            futures = {
                executor.submit(self._test_single_node, node): node for node in nodes
            }

            for future in as_completed(futures):
                node = futures[future]
                try:
                    if future.result():
                        alive_nodes.append(node)
                except Exception as e:
                    logger.debug(f"[NodePool] Test failed: {e}")

        logger.info(
            f"[NodePool] TCP test completed, available nodes: {len(alive_nodes)}/{len(nodes)}"
        )
        return alive_nodes

    # ============================================================
    # 區塊 F：代理驗證
    # ============================================================

    def verify_nodes(
        self, clash_api: "ClashAPIClient", min_required: Optional[int] = None
    ) -> int:
        """
        使用 Clash 驗證節點（完整測試：通過代理訪問 YouTube）

        改進邏輯：持續驗證直到找到足夠的可用節點，而非固定數量

        Args:
            clash_api: Clash API 客戶端
            min_required: 最少需要的可用節點數，None 則使用配置值

        Returns:
            驗證通過的節點數量
        """
        if not self.nodes:
            logger.warning("[NodePool] Node pool empty, cannot verify")
            return 0

        # 從配置獲取參數
        min_verified = min_required or self.verified_pool_config.get(
            "min_verified_nodes", 5
        )
        max_test = self.verified_pool_config.get("max_test_per_batch", 50)
        max_pool_size = self.verified_pool_config.get("max_size", 20)

        # 排序節點：優先測試成功率高、延遲低的
        sorted_nodes = sorted(
            self.nodes,
            key=lambda x: (
                -x.get("success_rate", 0),
                x.get("latency", 9999),
                -x.get("last_test", 0),
            ),
        )

        # 排除已在可用池中的節點
        existing_names = {n.get("name") for n in self.verified_nodes}
        candidates = [n for n in sorted_nodes if n.get("name") not in existing_names]

        logger.info(
            f"[NodePool] Starting verification (target: {min_verified} nodes, max test: {max_test})"
        )
        logger.info(
            f"[NodePool] Candidates: {len(candidates)}, already verified: {len(self.verified_nodes)}"
        )

        new_verified = []
        tested_count = 0

        for node in candidates:
            # 停止條件：已找到足夠的可用節點 或 已測試達到上限
            if len(new_verified) >= min_verified:
                logger.info(
                    f"[NodePool] Reached target: {len(new_verified)} verified nodes found"
                )
                break
            if tested_count >= max_test:
                logger.warning(f"[NodePool] Reached max test limit: {max_test}")
                break

            tested_count += 1
            node_name = node.get("name", "Unknown")
            logger.info(f"[NodePool] [{tested_count}] Verifying: {node_name}")

            if self._verify_single_node(node, clash_api):
                node["verified"] = True
                node["verified_at"] = time.time()
                new_verified.append(node)
                logger.info(
                    f"[NodePool]   ✓ Passed ({len(new_verified)}/{min_verified})"
                )
            else:
                node["verified"] = False
                logger.warning(f"[NodePool]   ✗ Failed")

        # 將新驗證的節點加入可用池
        for node in new_verified:
            if len(self.verified_nodes) < max_pool_size:
                self.verified_nodes.append(node)

        # 保存可用池
        self._save_verified_pool()

        # 重新排序 nodes：驗證通過的排在最前面
        verified_names = {n.get("name") for n in self.verified_nodes}
        self.nodes = sorted(
            self.nodes,
            key=lambda x: (
                0 if x.get("name") in verified_names else 1,
                x.get("latency", 9999),
            ),
        )

        logger.info(
            f"[NodePool] Verification completed: {len(new_verified)} new, {len(self.verified_nodes)} total verified"
        )
        return len(new_verified)

    # ============================================================
    # 區塊 G：已驗證池管理
    # ============================================================

    def get_verified_count(self) -> int:
        """獲取當前可用池中的節點數量"""
        return len(self.verified_nodes)

    def get_best_verified_node(self) -> Dict[str, Any]:
        """
        獲取可用池中最佳的節點

        Returns:
            最佳節點，如果可用池為空則返回 None
        """
        if not self.verified_nodes:
            return None

        # 按延遲排序，返回最佳節點
        return min(self.verified_nodes, key=lambda x: x.get("latency", 9999))

    def remove_from_verified_pool(self, node_name: str) -> bool:
        """
        從可用池中移除失效的節點

        Args:
            node_name: 節點名稱

        Returns:
            是否成功移除
        """
        before_count = len(self.verified_nodes)
        self.verified_nodes = [
            n for n in self.verified_nodes if n.get("name") != node_name
        ]

        if len(self.verified_nodes) < before_count:
            logger.info(f"[NodePool] Removed '{node_name}' from verified pool")
            self._save_verified_pool()
            return True
        return False

    def health_check_verified_pool(self, clash_api: "ClashAPIClient") -> int:
        """
        健康檢查可用池中的節點，移除失效的

        Args:
            clash_api: Clash API 客戶端

        Returns:
            移除的節點數量
        """
        if not self.verified_nodes:
            return 0

        logger.info(
            f"[NodePool] Health checking {len(self.verified_nodes)} verified nodes..."
        )

        removed_count = 0
        still_valid = []

        for node in self.verified_nodes:
            node_name = node.get("name", "Unknown")
            if self._verify_single_node(node, clash_api):
                node["last_health_check"] = time.time()
                still_valid.append(node)
                logger.debug(f"[NodePool] Health check passed: {node_name}")
            else:
                removed_count += 1
                logger.warning(f"[NodePool] Health check failed, removing: {node_name}")

        self.verified_nodes = still_valid
        self._save_verified_pool()

        logger.info(
            f"[NodePool] Health check completed: {removed_count} removed, {len(self.verified_nodes)} remaining"
        )
        return removed_count

    def _verify_single_node(
        self, node: Dict[str, Any], clash_api: "ClashAPIClient"
    ) -> bool:
        """
        驗證單個節點（通過代理訪問 YouTube，包含 SSL 驗證）

        Args:
            node: 節點配置
            clash_api: Clash API 客戶端

        Returns:
            是否驗證通過
        """
        try:
            import time
            import requests
            import ssl

            node_name = node.get("name", "")

            # 切換到該節點
            if not clash_api.switch_proxy("PROXY", node_name):
                logger.debug(f"[NodePool] Failed to switch to node: {node_name}")
                return False

            # 等待切換生效
            time.sleep(1)

            # 通過代理測試 YouTube 訪問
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

            # 測試 1: 基本連通性
            start_time = time.time()
            response = requests.get(test_url, proxies=proxies, timeout=8)
            latency = int((time.time() - start_time) * 1000)

            if response.status_code != 200:
                logger.debug(
                    f"[NodePool] HTTP status {response.status_code}: {node_name}"
                )
                return False

            # 記錄延遲
            node["latency"] = latency
            node["last_verified"] = time.time()

            # 測試 2: 增強型 SSL 穩定性測試
            # [FIX 2026-02-07] 模擬真實 YouTube 使用場景，檢測連接穩定性
            try:
                # 2.1: 基礎 SSL 握手測試
                ssl_test_url = "https://www.youtube.com/favicon.ico"
                ssl_response = requests.head(ssl_test_url, proxies=proxies, timeout=5)

                # 2.2: 測試 googlevideo.com (YouTube CDN)
                # 實際下載時會訪問此域名
                cdn_test_url = "https://googlevideo.com"
                cdn_response = requests.get(
                    cdn_test_url, proxies=proxies, timeout=6, stream=True
                )

                # 2.3: 測試持久連接穩定性（模擬 API 調用）
                # 下載 YouTube 首頁的部分內容，測試連接是否會中途斷開
                yt_content_url = "https://www.youtube.com"
                content_response = requests.get(
                    yt_content_url, proxies=proxies, timeout=8, stream=True
                )

                # 嘗試讀取至少 100KB 數據，測試連接持久性
                chunk_size = 8192
                bytes_read = 0
                target_bytes = 102400  # 100KB

                for chunk in content_response.iter_content(chunk_size=chunk_size):
                    if chunk:
                        bytes_read += len(chunk)
                        if bytes_read >= target_bytes:
                            break

                if bytes_read < target_bytes:
                    logger.warning(
                        f"[NodePool] Connection dropped prematurely ({bytes_read}/{target_bytes} bytes): {node_name}"
                    )
                    node["ssl_ok"] = False
                    node["ssl_error"] = "Connection closed prematurely"
                    return False

                # 2.4: 測試 YouTube API endpoint (最接近實際使用)
                api_test_url = "https://www.youtube.com/youtubei/v1/browse"
                api_headers = {
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
                }
                api_response = requests.get(
                    api_test_url, proxies=proxies, headers=api_headers, timeout=6
                )

                # 所有測試通過
                node["ssl_ok"] = True
                node["ssl_stable"] = True
                logger.debug(
                    f"[NodePool] Enhanced SSL verification passed: {node_name}"
                )

            except requests.exceptions.SSLError as ssl_err:
                # SSL 錯誤 - 直接失敗，不加入 verified_nodes
                error_msg = str(ssl_err)[:100]
                logger.warning(
                    f"[NodePool] SSL verification FAILED: {node_name} - {error_msg}"
                )
                node["ssl_ok"] = False
                node["ssl_error"] = error_msg
                return False  # 🔥 直接返回失敗，不加入 verified_nodes
            except requests.exceptions.Timeout:
                # SSL 測試超時也視為失敗
                logger.warning(f"[NodePool] SSL test timeout: {node_name}")
                node["ssl_ok"] = False
                node["ssl_error"] = "SSL test timeout"
                return False
            except requests.exceptions.ChunkedEncodingError as chunk_err:
                # 連接中途斷開 - 這是最常見的問題
                logger.warning(
                    f"[NodePool] Connection unstable (chunked encoding error): {node_name}"
                )
                node["ssl_ok"] = False
                node["ssl_error"] = "Connection unstable"
                return False
            except Exception as test_err:
                # 其他測試失敗
                logger.warning(
                    f"[NodePool] Enhanced verification failed: {node_name} - {str(test_err)[:80]}"
                )
                node["ssl_ok"] = False
                node["ssl_error"] = str(test_err)[:100]
                return False

            return True

        except requests.exceptions.SSLError as e:
            # SSL 錯誤 - 節點可能有問題
            error_msg = str(e).lower()
            if "wrong_version_number" in error_msg or "eof occurred" in error_msg:
                logger.warning(
                    f"[NodePool] SSL protocol error, marking node: {node.get('name')}"
                )
                node["ssl_ok"] = False
                node["ssl_error"] = str(e)[:100]
            return False
        except requests.exceptions.Timeout:
            logger.debug(f"[NodePool] Timeout: {node.get('name')}")
            return False
        except Exception as e:
            logger.debug(f"[NodePool] Node verification failed {node.get('name')}: {e}")
            return False

    def _test_single_node(self, node: Dict[str, Any]) -> bool:
        """
        測試單個節點

        Args:
            node: 節點配置

        Returns:
            是否可用
        """
        try:
            import time

            # 簡單的連通性測試：嘗試連接節點的 server:port
            # 注意：這只是基本測試，不是完整的代理測試
            test_config = self.pool_config.get("test", {})
            timeout = test_config.get("timeout", 5)

            # 記錄測試開始時間
            start_time = time.time()

            # 使用 socket 測試端口連通性
            import socket

            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(timeout)

            try:
                server = node.get("server", "")
                port = node.get("port", 0)

                if not server or not port:
                    logger.debug(
                        f"[NodePool] Node missing server or port: {node.get('name')}"
                    )
                    return False

                # 嘗試連接
                result = sock.connect_ex((server, port))
                sock.close()

                # 計算延遲
                latency = int((time.time() - start_time) * 1000)

                if result == 0:
                    # 連接成功，添加測試數據
                    node["latency"] = latency
                    node["success_rate"] = 1.0  # 初始成功率設為 100%
                    node["last_test"] = time.time()
                    logger.debug(
                        f"[NodePool] Node available: {node.get('name')} (latency: {latency}ms)"
                    )
                    return True
                else:
                    logger.debug(
                        f"[NodePool] Node unavailable: {node.get('name')} (error code: {result})"
                    )
                    return False

            except socket.gaierror:
                logger.debug(f"[NodePool] DNS resolution failed: {node.get('name')}")
                return False
            except socket.timeout:
                logger.debug(f"[NodePool] Connection timeout: {node.get('name')}")
                return False
            except Exception as e:
                logger.debug(f"[NodePool] Test failed {node.get('name')}: {e}")
                return False
            finally:
                try:
                    sock.close()
                except:
                    pass

        except Exception as e:
            logger.debug(f"[NodePool] Test node exception: {e}")
            return False

    # ============================================================
    # 區塊 H：最佳節點選取
    # ============================================================

    def get_best_node(
        self, exclude_nodes: set = None, verified_only: bool = True
    ) -> Optional[Dict[str, Any]]:
        """
        獲取最佳節點（根據成功率、延遲、測試時間排序）

        [FIX 2026-01-23] 優先從 verified_nodes 選擇，確保 SSL 驗證通過
        [FIX 2026-01-23] 自動排除黑名單節點

        Args:
            exclude_nodes: 要排除的節點集合（使用 server:port 作為 key）
            verified_only: 是否只從 verified_nodes 選擇（預設 True）

        Returns:
            最佳節點配置
        """
        exclude_nodes = exclude_nodes or set()

        # [FIX 2026-01-23] Helper: 檢查節點是否應被排除（包含黑名單檢查）
        def _is_excluded(node: Dict[str, Any]) -> bool:
            node_key = f"{node.get('server')}:{node.get('port')}"
            node_name = node.get("name", "")
            # 檢查 exclude_nodes 集合
            if node_key in exclude_nodes:
                return True
            # 檢查黑名單（同時檢查 node_key 和 node_name）
            if self.is_blacklisted(node_key) or self.is_blacklisted(node_name):
                return True
            return False

        # 🔥 優先從 verified_nodes 選擇（SSL 驗證通過的節點）
        if verified_only and self.verified_nodes:
            candidates = [
                n
                for n in self.verified_nodes
                if not _is_excluded(n) and n.get("ssl_ok", True)  # 必須 SSL OK
            ]

            if candidates:
                # 按延遲排序
                best = min(candidates, key=lambda x: x.get("latency", 9999))
                logger.debug(
                    f"[NodePool] Selected from verified pool: {best.get('name')} "
                    f"(latency: {best.get('latency', 0)}ms, ssl_ok: True)"
                )
                return best
            else:
                logger.warning(
                    "[NodePool] No available nodes in verified pool, falling back to unverified"
                )

        # 降級：從 nodes 選擇（標記警告）
        if not self.nodes:
            logger.warning("[NodePool] Node pool is empty")
            return None

        # 多條件排序選擇最佳節點
        try:
            sorted_nodes = sorted(
                self.nodes,
                key=lambda x: (
                    0 if x.get("ssl_ok", False) else 1,  # 🔥 SSL OK 優先
                    -x.get("success_rate", 0),  # 成功率高優先（降序）
                    x.get("latency", 9999),  # 延遲低優先（升序）
                    -x.get("last_test", 0),  # 最近測試優先（降序）
                ),
                reverse=False,
            )

            # 過濾掉明顯不可用的節點和排除的節點（包含黑名單）
            available_nodes = [
                node
                for node in sorted_nodes
                if node.get("success_rate", 0) > 0.3  # 成功率 > 30%
                and node.get("latency", 9999) < 3000  # 延遲 < 3000ms
                and not _is_excluded(node)  # [FIX 2026-01-23] 使用統一的排除檢查
            ]

            if available_nodes:
                best_node = available_nodes[0]
                logger.debug(
                    f"[NodePool] Selected best node (fallback): {best_node.get('name')} "
                    f"(success rate: {best_node.get('success_rate', 0):.2%}, "
                    f"latency: {best_node.get('latency', 0)}ms, "
                    f"ssl_ok: {best_node.get('ssl_ok', 'unknown')})"
                )
                return best_node
            else:
                # 如果沒有符合條件的，返回第一個未排除的節點
                fallback_nodes = [
                    node
                    for node in sorted_nodes
                    if not _is_excluded(node)  # [FIX 2026-01-23]
                ]
                if fallback_nodes:
                    logger.warning(
                        "[NodePool] No high quality nodes, returning first available"
                    )
                    return fallback_nodes[0]
                else:
                    logger.warning("[NodePool] All nodes excluded")
                    return None

        except Exception as e:
            logger.error(f"[NodePool] Failed to select best node: {e}")
            # 降級：返回第一個未排除的節點
            for node in self.nodes:
                if not _is_excluded(node):  # [FIX 2026-01-23]
                    return node
            return None

    # ============================================================
    # 區塊 I：持久化
    # ============================================================

    def load_pool(self) -> None:
        """從文件載入節點池"""
        if self.pool_file.exists():
            try:
                with open(self.pool_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    self.nodes = data.get("nodes", [])
                logger.info(f"[NodePool] Loaded {len(self.nodes)} nodes")
            except Exception as e:
                logger.error(f"[NodePool] Load failed: {e}")
                self.nodes = []

    def _load_verified_pool(self) -> None:
        """從文件載入已驗證的可用節點池"""
        if self.verified_pool_file.exists():
            try:
                with open(self.verified_pool_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    self.verified_nodes = data.get("verified_nodes", [])
                logger.info(
                    f"[NodePool] Loaded {len(self.verified_nodes)} verified nodes"
                )
            except Exception as e:
                logger.error(f"[NodePool] Load verified pool failed: {e}")
                self.verified_nodes = []

    def _save_verified_pool(self) -> None:
        """保存已驗證的可用節點池到文件"""
        try:
            self.verified_pool_file.parent.mkdir(parents=True, exist_ok=True)
            with open(self.verified_pool_file, "w", encoding="utf-8") as f:
                json.dump(
                    {
                        "verified_nodes": self.verified_nodes,
                        "updated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                    },
                    f,
                    ensure_ascii=False,
                    indent=2,
                )
            logger.debug(f"[NodePool] Saved {len(self.verified_nodes)} verified nodes")
        except Exception as e:
            logger.error(f"[NodePool] Save verified pool failed: {e}")

    def _cleanup_stale_verified_nodes(self) -> None:
        """
        [FIX 2026-01-23] 清理 verified_nodes 中已不存在於新節點池的舊節點

        當 update_pool() 拉取新節點後，舊的 verified_nodes 可能包含已過期的節點，
        這些節點不在新的 nodes 列表中，會導致切換時出現 400 Bad Request。
        """
        if not self.verified_nodes:
            return

        # 取得當前節點池中所有節點的 server:port 組合
        current_node_keys = set()
        for node in self.nodes:
            server = node.get("server", "")
            port = node.get("port", "")
            if server and port:
                current_node_keys.add(f"{server}:{port}")

        # 過濾掉不在當前節點池中的 verified_nodes
        before_count = len(self.verified_nodes)
        self.verified_nodes = [
            node
            for node in self.verified_nodes
            if f"{node.get('server', '')}:{node.get('port', '')}" in current_node_keys
        ]

        removed_count = before_count - len(self.verified_nodes)
        if removed_count > 0:
            self._save_verified_pool()
            logger.info(
                f"[NodePool] Cleaned up {removed_count} stale verified nodes, "
                f"{len(self.verified_nodes)} remaining"
            )

    def save_pool(self) -> None:
        """保存節點池到文件"""
        self.pool_file.parent.mkdir(parents=True, exist_ok=True)

        data = {
            "updated_at": datetime.now().isoformat(),
            "count": len(self.nodes),
            "nodes": self.nodes,
        }

        with open(self.pool_file, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

        logger.debug(f"[NodePool] Saved {len(self.nodes)} nodes")

    # ============================================================
    # 區塊 J：狀態查詢
    # ============================================================

    def get_status(self) -> Dict[str, Any]:
        """
        獲取節點池狀態

        Returns:
            狀態字典
        """
        # 統計高質量節點數量
        available_nodes = [
            node
            for node in self.nodes
            if node.get("success_rate", 0) > 0.3 and node.get("latency", 9999) < 3000
        ]

        return {
            "total_nodes": len(self.nodes),
            "available_nodes": len(available_nodes),
            "pool_file": str(self.pool_file),
        }

    # ============================================================
    # 區塊 K：節點統計
    # ============================================================

    def _load_node_stats(self) -> None:
        """從文件載入節點統計數據"""
        if self.stats_file.exists():
            try:
                with open(self.stats_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    self.node_stats = data.get("stats", {})
                logger.info(f"[NodePool] Loaded stats for {len(self.node_stats)} nodes")
            except Exception as e:
                logger.error(f"[NodePool] Load node stats failed: {e}")
                self.node_stats = {}

    def _save_node_stats(self) -> None:
        """保存節點統計數據到文件"""
        try:
            self.stats_file.parent.mkdir(parents=True, exist_ok=True)
            with open(self.stats_file, "w", encoding="utf-8") as f:
                json.dump(
                    {
                        "stats": self.node_stats,
                        "updated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                    },
                    f,
                    ensure_ascii=False,
                    indent=2,
                )
            logger.debug(f"[NodePool] Saved stats for {len(self.node_stats)} nodes")
        except Exception as e:
            logger.error(f"[NodePool] Save node stats failed: {e}")

    def _update_success_rate(self, node_name: str) -> None:
        """更新節點成功率"""
        if node_name not in self.node_stats:
            return
        stats = self.node_stats[node_name]
        total = stats.get("success", 0) + stats.get("failure", 0)
        if total > 0:
            stats["success_rate"] = stats.get("success", 0) / total

    def record_success(self, node_name: str) -> None:
        """
        記錄下載成功

        [FIX 2026-01-23] 成功時重置連續失敗計數器

        Args:
            node_name: 節點名稱
        """
        if not node_name:
            return

        if node_name not in self.node_stats:
            self.node_stats[node_name] = {
                "success": 0,
                "failure": 0,
                "errors": {},
                "consecutive_failures": 0,
            }

        self.node_stats[node_name]["success"] = (
            self.node_stats[node_name].get("success", 0) + 1
        )
        self.node_stats[node_name]["last_success"] = time.time()

        # [FIX 2026-01-23] 成功時重置連續失敗計數
        self.node_stats[node_name]["consecutive_failures"] = 0

        self._update_success_rate(node_name)
        self._save_node_stats()

        logger.debug(
            f"[NodePool] Recorded success for {node_name}, "
            f"rate: {self.node_stats[node_name].get('success_rate', 0):.1%}"
        )

    def record_failure(self, node_name: str, error_type: str) -> None:
        """
        記錄下載失敗

        [FIX 2026-01-23] SSL/network 連續失敗達到閾值時自動加入黑名單

        Args:
            node_name: 節點名稱
            error_type: 錯誤類型（SSL, timeout, network 等）
        """
        if not node_name:
            return

        if node_name not in self.node_stats:
            self.node_stats[node_name] = {
                "success": 0,
                "failure": 0,
                "errors": {},
                "consecutive_failures": 0,
            }

        stats = self.node_stats[node_name]
        stats["failure"] = stats.get("failure", 0) + 1
        stats["last_failure"] = time.time()

        # 記錄錯誤類型
        errors = stats.setdefault("errors", {})
        errors[error_type] = errors.get(error_type, 0) + 1

        # [FIX 2026-01-23] 追蹤連續失敗次數
        error_type_lower = error_type.lower()
        if error_type_lower in ["ssl", "network", "timeout"]:
            stats["consecutive_failures"] = stats.get("consecutive_failures", 0) + 1

            # 連續失敗達到閾值（3次）時自動加入黑名單
            blacklist_threshold = self.verified_pool_config.get(
                "blacklist_threshold", 3
            )
            if stats["consecutive_failures"] >= blacklist_threshold:
                self.add_to_blacklist(
                    node_name, f"consecutive_{error_type_lower}_failures"
                )
                logger.warning(
                    f"[NodePool] Node auto-blacklisted after {stats['consecutive_failures']} "
                    f"consecutive {error_type_lower} failures: {node_name}"
                )
        else:
            # 非嚴重錯誤不計入連續失敗
            pass

        self._update_success_rate(node_name)
        self._save_node_stats()

        logger.warning(
            f"[NodePool] Recorded failure for {node_name} ({error_type}), "
            f"rate: {stats.get('success_rate', 1):.1%}, "
            f"consecutive: {stats.get('consecutive_failures', 0)}"
        )

    def get_node_stats(self, node_name: str) -> Dict[str, Any]:
        """
        獲取節點統計數據

        Args:
            node_name: 節點名稱

        Returns:
            統計數據字典
        """
        return self.node_stats.get(
            node_name, {"success": 0, "failure": 0, "success_rate": 1.0}
        )

    # ============================================================
    # 區塊 L：黑名單管理
    # ============================================================

    def _load_blacklist(self) -> None:
        """從文件載入節點黑名單"""
        if self.blacklist_file.exists():
            try:
                with open(self.blacklist_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    self.blacklist = data.get("blacklist", {})

                # 清理過期的黑名單記錄（超過24小時）
                self._cleanup_expired_blacklist()
                logger.info(
                    f"[NodePool] Loaded {len(self.blacklist)} blacklisted nodes"
                )
            except Exception as e:
                logger.error(f"[NodePool] Load blacklist failed: {e}")
                self.blacklist = {}

    def _save_blacklist(self) -> None:
        """保存節點黑名單到文件"""
        try:
            self.blacklist_file.parent.mkdir(parents=True, exist_ok=True)
            with open(self.blacklist_file, "w", encoding="utf-8") as f:
                json.dump(
                    {
                        "blacklist": self.blacklist,
                        "updated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                    },
                    f,
                    ensure_ascii=False,
                    indent=2,
                )
            logger.debug(f"[NodePool] Saved {len(self.blacklist)} blacklisted nodes")
        except Exception as e:
            logger.error(f"[NodePool] Save blacklist failed: {e}")

    def _cleanup_expired_blacklist(self) -> None:
        """清理過期的黑名單記錄（超過24小時自動移除）"""
        current_time = time.time()
        expire_seconds = 24 * 3600  # 24小時

        expired_nodes = [
            node_key
            for node_key, info in self.blacklist.items()
            if current_time - info.get("blacklisted_at", 0) > expire_seconds
        ]

        for node_key in expired_nodes:
            del self.blacklist[node_key]
            logger.info(f"[NodePool] Removed expired blacklist entry: {node_key}")

        if expired_nodes:
            self._save_blacklist()

    def add_to_blacklist(self, node_name: str, reason: str = "ssl_failure") -> None:
        """
        將節點加入黑名單

        Args:
            node_name: 節點名稱
            reason: 加入原因（ssl_failure, consecutive_timeout 等）
        """
        if not node_name:
            return

        # 使用 server:port 作為 key（如果是節點對象）
        node_key = node_name

        self.blacklist[node_key] = {
            "reason": reason,
            "blacklisted_at": time.time(),
            "blacklisted_time": time.strftime("%Y-%m-%d %H:%M:%S"),
        }

        self._save_blacklist()
        logger.warning(f"[NodePool] Node blacklisted: {node_key} (reason: {reason})")

    def is_blacklisted(self, node_name: str) -> bool:
        """
        檢查節點是否在黑名單中

        Args:
            node_name: 節點名稱

        Returns:
            是否被加入黑名單
        """
        if not node_name:
            return False

        # 先清理過期記錄
        if node_name in self.blacklist:
            info = self.blacklist[node_name]
            # 檢查是否過期（24小時）
            if time.time() - info.get("blacklisted_at", 0) > 24 * 3600:
                del self.blacklist[node_name]
                self._save_blacklist()
                return False
            return True
        return False

    def remove_from_blacklist(self, node_name: str) -> bool:
        """
        從黑名單中移除節點

        Args:
            node_name: 節點名稱

        Returns:
            是否成功移除
        """
        if node_name in self.blacklist:
            del self.blacklist[node_name]
            self._save_blacklist()
            logger.info(f"[NodePool] Node removed from blacklist: {node_name}")
            return True
        return False

    def get_blacklist_info(self) -> Dict[str, Any]:
        """
        獲取黑名單資訊

        Returns:
            黑名單統計資訊
        """
        self._cleanup_expired_blacklist()
        return {
            "count": len(self.blacklist),
            "nodes": list(self.blacklist.keys()),
            "details": self.blacklist,
        }

    # ============================================================
    # 區塊 M：Clash 同步
    # ============================================================

    def sync_with_clash(self, clash_api: "ClashAPIClient") -> int:
        """
        與 Clash 同步節點列表，移除不存在的節點

        定期調用此方法可確保節點池與 Clash 配置保持一致，
        避免嘗試切換到已從 Clash 中移除的節點。

        Args:
            clash_api: Clash API 客戶端實例

        Returns:
            移除的節點數量

        Example:
            >>> removed = node_pool.sync_with_clash(clash_api)
            >>> print(f"Removed {removed} invalid nodes")
        """
        try:
            # 1. 從 Clash API 獲取實際可用的節點列表
            clash_nodes = clash_api.get_available_proxies("PROXY")

            if not clash_nodes:
                logger.warning("[NodePool] Failed to get Clash nodes, skipping sync")
                return 0

            logger.info(f"[NodePool] Clash has {len(clash_nodes)} nodes")

            # 🔥 修正: 轉換為小寫集合，實現大小寫不敏感比對
            # 避免因大小寫不一致導致誤刪有效節點
            clash_nodes_lower = {node.lower() for node in clash_nodes}

            # 2. 找出節點池中不存在於 Clash 的節點
            removed_count = 0
            nodes_to_remove = []

            for node in self.nodes:
                node_name = node.get("name")

                # 跳過沒有名稱的節點
                if not node_name:
                    continue

                # 🔥 修正: 使用小寫比對
                if node_name.lower() not in clash_nodes_lower:
                    nodes_to_remove.append(node)
                    logger.info(f"[NodePool] Marking for removal: {node_name}")

            # 3. 從節點池中移除這些節點
            for node in nodes_to_remove:
                self.nodes.remove(node)
                removed_count += 1

            # 4. 如果有移除，保存更新後的節點池
            if removed_count > 0:
                self.save_pool()
                logger.info(
                    f"[NodePool] Synced with Clash, removed {removed_count} invalid nodes"
                )
            else:
                logger.info("[NodePool] All nodes are valid, no sync needed")

            return removed_count

        except Exception as e:
            logger.error(f"[NodePool] Failed to sync with Clash: {e}", exc_info=True)
            return 0

    def remove_node(self, node_name: str) -> bool:
        """
        從節點池中移除指定節點

        此方法會永久移除節點（保存到文件），
        適用於發現節點失效時立即清理。

        Args:
            node_name: 要移除的節點名稱

        Returns:
            是否成功移除（True: 找到並移除, False: 未找到）

        Example:
            >>> if node_pool.remove_node('失效節點'):
            ...     print("節點已移除")
        """
        if not node_name:
            logger.warning("[NodePool] Cannot remove node: empty name")
            return False

        # 記錄移除前的節點數量
        before_count = len(self.nodes)

        # 從節點池中移除該節點
        self.nodes = [n for n in self.nodes if n.get("name") != node_name]

        # 檢查是否成功移除
        after_count = len(self.nodes)
        removed = before_count - after_count

        if removed > 0:
            # 保存到文件，確保持久化
            self.save_pool()
            logger.info(
                f"[NodePool] Removed node from pool: {node_name} (removed {removed} instance(s))"
            )
            return True
        else:
            logger.debug(f"[NodePool] Node not found in pool: {node_name}")
            return False

    # ============================================================
    # 區塊 N：配置重生成
    # ============================================================

    def regenerate_clash_config(self, routing_rules, config_path: str) -> bool:
        """
        重新生成 Clash 配置文件

        當節點池更新後，必須調用此方法同步 Clash 配置，
        確保 clash_config.yaml 與 nodes_pool.json 一致。

        Args:
            routing_rules: RoutingRules 實例
            config_path: clash_config.yaml 路徑

        Returns:
            是否成功生成配置

        Example:
            >>> from src.network.routing_rules import RoutingRules
            >>> routing_rules = RoutingRules(config)
            >>> node_pool.update_pool()
            >>> node_pool.regenerate_clash_config(routing_rules, "data/network/clash_config.yaml")
        """
        if not self.nodes:
            logger.warning("[NodePool] No nodes available to generate config")
            return False

        try:
            success = routing_rules.generate_and_save(config_path, self.nodes)
            if success:
                logger.info(
                    f"[NodePool] Regenerated Clash config with {len(self.nodes)} nodes: {config_path}"
                )
            else:
                logger.error("[NodePool] Failed to regenerate Clash config")
            return success
        except Exception as e:
            logger.error(f"[NodePool] Regenerate config error: {e}", exc_info=True)
            return False

    def full_update(self, routing_rules, config_path: str, clash_api=None) -> dict:
        """
        完整更新流程：更新節點池 + 重生配置 + 熱重載 Clash

        這是推薦的更新方法，確保所有步驟正確執行。

        Args:
            routing_rules: RoutingRules 實例
            config_path: clash_config.yaml 路徑
            clash_api: ClashAPIClient 實例（可選，用於熱重載）

        Returns:
            結果字典，包含各步驟狀態

        Example:
            >>> result = node_pool.full_update(routing_rules, config_path, clash_api)
            >>> print(f"New nodes: {result['new_nodes']}, Config: {result['config_generated']}")
        """
        result = {
            "new_nodes": 0,
            "total_nodes": 0,
            "config_generated": False,
            "clash_reloaded": False,
            "errors": [],
        }

        try:
            # Step 1: 更新節點池（從 GitHub 源獲取）
            logger.info("[NodePool] Starting full update...")
            new_count = self.update_pool()
            result["new_nodes"] = new_count
            result["total_nodes"] = len(self.nodes)
            logger.info(
                f"[NodePool] Step 1/3: Pool updated, {len(self.nodes)} nodes available"
            )

            # Step 2: 重新生成 Clash 配置
            if self.nodes:
                if self.regenerate_clash_config(routing_rules, config_path):
                    result["config_generated"] = True
                    logger.info("[NodePool] Step 2/3: Clash config regenerated")
                else:
                    result["errors"].append("Failed to generate Clash config")
            else:
                result["errors"].append("No nodes available after update")

            # Step 3: 熱重載 Clash（如果提供了 API）
            if clash_api and result["config_generated"]:
                try:
                    if clash_api.reload_config(config_path):
                        result["clash_reloaded"] = True
                        logger.info("[NodePool] Step 3/3: Clash config reloaded")
                    else:
                        result["errors"].append("Clash reload returned False")
                except Exception as e:
                    result["errors"].append(f"Clash reload error: {e}")
                    logger.warning(f"[NodePool] Clash reload failed: {e}")
            elif not clash_api:
                logger.info("[NodePool] Step 3/3: Skipped (no clash_api provided)")

            logger.info(f"[NodePool] Full update completed: {result}")
            return result

        except Exception as e:
            result["errors"].append(f"Full update error: {e}")
            logger.error(f"[NodePool] Full update failed: {e}", exc_info=True)
            return result

"""
[SPEC 02] Routing Rules - 分流規則管理
管理 Clash 的路由分流規則

區塊結構：
    A. 常量定義 - 預設規則模板
    B. 初始化 - 配置載入與規則設置
    C. 規則 CRUD - 查詢/新增/刪除/重置規則
    D. 規則查詢與驗證 - 生成 Clash 規則、YouTube 規則、格式驗證
    E. 節點驗證 - 節點有效性檢查、過濾、去重
    F. Clash 配置生成 - 完整配置生成、代理組配置
    G. 配置持久化 - 保存 YAML、便捷方法
"""

import logging
import yaml
from pathlib import Path
from typing import List, Dict, Any, Optional

logger = logging.getLogger(__name__)


class RoutingRules:
    """分流規則管理器"""

    # ============================================================
    # 區塊 A：常量定義
    # ============================================================

    # 預設規則模板
    DEFAULT_RULES = [
        # YouTube 流量（必須代理）
        "DOMAIN-SUFFIX,youtube.com,PROXY",
        "DOMAIN-SUFFIX,googlevideo.com,PROXY",
        "DOMAIN-SUFFIX,ytimg.com,PROXY",
        "DOMAIN-SUFFIX,ggpht.com,PROXY",
        # Google API 流量（必須代理）
        "DOMAIN-SUFFIX,googleapis.com,PROXY",
        "DOMAIN-SUFFIX,gstatic.com,PROXY",
        "DOMAIN-SUFFIX,googleusercontent.com,PROXY",
        # 內網流量（直連）
        "IP-CIDR,192.168.0.0/16,DIRECT",
        "IP-CIDR,10.0.0.0/8,DIRECT",
        "IP-CIDR,172.16.0.0/12,DIRECT",
        "IP-CIDR,127.0.0.0/8,DIRECT",
        # NAS 流量（直連）
        "DOMAIN-SUFFIX,local,DIRECT",
        "DOMAIN-SUFFIX,lan,DIRECT",
        # 中國大陸流量（直連）
        "GEOIP,CN,DIRECT",
        # 其他流量（直連）
        "MATCH,DIRECT",
    ]

    # ============================================================
    # 區塊 B：初始化
    # ============================================================

    def __init__(self, config: Dict[str, Any]):
        """
        初始化分流規則管理器

        Args:
            config: 配置字典
        """
        self.config = config
        self.routing_config = config.get("network", {}).get("routing", {})

        self.mode = self.routing_config.get("mode", "rule")

        # 載入配置中的規則，如果沒有則使用預設規則
        config_rules = self.routing_config.get("rules", [])
        self.rules = config_rules if config_rules else self.DEFAULT_RULES.copy()

        logger.info(f"[RoutingRules] Loaded {len(self.rules)} rules")

    # ============================================================
    # 區塊 C：規則 CRUD
    # ============================================================

    def get_rules(self) -> List[str]:
        """
        獲取分流規則列表

        Returns:
            規則列表
        """
        return self.rules

    def add_rule(self, rule: str, position: int = -1) -> None:
        """
        添加規則

        Args:
            rule: 規則字符串
            position: 插入位置（-1 表示末尾）
        """
        if rule not in self.rules:
            if position == -1:
                self.rules.append(rule)
            else:
                self.rules.insert(position, rule)
            logger.info(f"[RoutingRules] Rule added: {rule}")

    def remove_rule(self, rule: str) -> None:
        """
        移除規則

        Args:
            rule: 規則字符串
        """
        if rule in self.rules:
            self.rules.remove(rule)
            logger.info(f"[RoutingRules] Rule removed: {rule}")

    # ============================================================
    # 區塊 D：規則查詢與驗證
    # ============================================================

    def generate_clash_rules(self) -> List[str]:
        """
        生成 Clash 格式的規則

        Returns:
            Clash 規則列表
        """
        return self.rules.copy()

    def get_youtube_rules(self) -> List[str]:
        """
        獲取 YouTube 相關規則

        Returns:
            YouTube 規則列表
        """
        youtube_keywords = ["youtube", "googlevideo", "ytimg", "ggpht"]
        return [
            rule
            for rule in self.rules
            if any(keyword in rule.lower() for keyword in youtube_keywords)
        ]

    def validate_rule(self, rule: str) -> bool:
        """
        驗證規則格式

        Args:
            rule: 規則字符串

        Returns:
            是否有效
        """
        # 基本格式檢查
        parts = rule.split(",")
        if len(parts) < 2:
            return False

        # 檢查規則類型
        valid_types = [
            "DOMAIN",
            "DOMAIN-SUFFIX",
            "DOMAIN-KEYWORD",
            "IP-CIDR",
            "IP-CIDR6",
            "GEOIP",
            "SRC-IP-CIDR",
            "SRC-PORT",
            "DST-PORT",
            "PROCESS-NAME",
            "MATCH",
        ]

        rule_type = parts[0].strip()
        return rule_type in valid_types

    def reset_to_default(self) -> None:
        """重置為預設規則"""
        self.rules = self.DEFAULT_RULES.copy()
        logger.info("[RoutingRules] Reset to default rules")

    # ============================================================
    # 區塊 E：節點驗證
    # ============================================================

    def _validate_node(self, node: Dict[str, Any]) -> bool:
        """
        [V2 FIX] 驗證節點是否有效

        檢查節點是否包含必要的字段，避免無效節點進入 Clash 配置

        Args:
            node: 節點字典

        Returns:
            是否為有效節點
        """
        if not node or not isinstance(node, dict):
            return False

        # 必須有 name
        name = node.get("name", "")
        if not name or not str(name).strip():
            return False

        # 必須有 type
        node_type = node.get("type", "")
        if not node_type:
            return False

        # 必須有 server
        server = node.get("server", "")
        if not server or not str(server).strip():
            return False

        # 必須有 port (且為有效數字)
        port = node.get("port")
        if port is None:
            return False
        try:
            port_int = int(port)
            if port_int <= 0 or port_int > 65535:
                return False
        except (ValueError, TypeError):
            return False

        # 類型特定驗證
        valid_types = [
            "ss",
            "ssr",
            "vmess",
            "vless",
            "trojan",
            "hysteria",
            "hysteria2",
            "tuic",
            "wireguard",
            "http",
            "socks5",
        ]
        if node_type.lower() not in valid_types:
            logger.debug(f"[RoutingRules] Unknown node type: {node_type}")
            # 仍然允許，可能是新類型

        return True

    def _filter_valid_nodes(self, nodes: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        [V2 FIX] 過濾出有效節點

        Args:
            nodes: 原始節點列表

        Returns:
            有效節點列表
        """
        if not nodes:
            return []

        valid_nodes = []
        invalid_count = 0

        for node in nodes:
            if self._validate_node(node):
                valid_nodes.append(node)
            else:
                invalid_count += 1
                name = (
                    node.get("name", "Unknown") if isinstance(node, dict) else "Invalid"
                )
                logger.debug(f"[RoutingRules] Filtered invalid node: {name}")

        if invalid_count > 0:
            logger.info(
                f"[RoutingRules] Filtered {invalid_count} invalid nodes, {len(valid_nodes)} remaining"
            )

        return valid_nodes

    def _deduplicate_nodes(self, nodes: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        節點去重處理

        1. 先用 server:port 去重（避免同一節點重複）
        2. 再處理名稱重複（不同節點但名稱相同時加後綴）

        Args:
            nodes: 原始節點列表

        Returns:
            去重後的節點列表
        """
        if not nodes:
            return []

        # Step 1: 用 server:port 去重
        seen_servers = set()
        unique_nodes = []
        for node in nodes:
            server = node.get("server", "")
            port = node.get("port", "")
            key = f"{server}:{port}"

            if key and key not in seen_servers:
                seen_servers.add(key)
                unique_nodes.append(node.copy())  # 複製避免修改原始數據

        removed_by_server = len(nodes) - len(unique_nodes)
        if removed_by_server > 0:
            logger.debug(
                f"[RoutingRules] Removed {removed_by_server} duplicate nodes by server:port"
            )

        # Step 2: 處理名稱重複
        seen_names = {}
        for node in unique_nodes:
            name = node.get("name", "Unknown")

            if name in seen_names:
                # 名稱已存在，加後綴
                seen_names[name] += 1
                new_name = f"{name}_{seen_names[name]}"
                logger.debug(f"[RoutingRules] Renamed duplicate: {name} -> {new_name}")
                node["name"] = new_name
            else:
                seen_names[name] = 1

        return unique_nodes

    # ============================================================
    # 區塊 F：Clash 配置生成
    # ============================================================

    def generate_clash_config(
        self, nodes: Optional[List[Dict[str, Any]]] = None, clash_config: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        生成完整的 Clash 配置

        Args:
            nodes: 節點列表（可選）
            clash_config: Clash 配置（可選）

        Returns:
            Clash 配置字典
        """
        if clash_config is None:
            clash_config = self.config.get("clash", {})

        # 基本配置
        config = {
            "port": clash_config.get("proxy", {}).get("http_port", 7890),
            "socks-port": clash_config.get("proxy", {}).get("socks_port", 7891),
            "allow-lan": False,
            "mode": self.mode,
            "log-level": clash_config.get("log_level", "info"),
            "external-controller": f"{clash_config.get('api', {}).get('host', '127.0.0.1')}:{clash_config.get('api', {}).get('port', 9090)}",
        }

        # 代理節點: [V2 FIX] 先過濾無效節點，再去重
        filtered_nodes = self._filter_valid_nodes(nodes) if nodes else []
        deduplicated_nodes = (
            self._deduplicate_nodes(filtered_nodes) if filtered_nodes else []
        )
        config["proxies"] = deduplicated_nodes

        # 代理組
        config["proxy-groups"] = self.generate_proxy_groups(deduplicated_nodes)

        # 分流規則
        config["rules"] = self.generate_clash_rules()

        logger.info(
            f"[RoutingRules] Generated Clash config ({len(deduplicated_nodes)} nodes, {len(config['rules'])} rules)"
        )

        return config

    def generate_proxy_groups(
        self, nodes: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """
        生成代理組配置（使用 fallback 自動切換）

        Args:
            nodes: 節點列表（名稱已在 node_pool_manager._fix_node_config 中清理）

        Returns:
            代理組列表
        """
        # 收集所有節點名稱（直接使用已清理的名稱，不再重複清理）
        node_names = []
        if nodes:
            for i, node in enumerate(nodes):
                name = node.get("name", f"Node-{i}")
                # 名稱已在 node_pool_manager._fix_node_config() 中清理
                # 這裡只做空值檢查
                if not name or not name.strip():
                    name = f"Node-{i}"
                    node["name"] = name
                node_names.append(name)

        # 添加 DIRECT 作為最後的備援
        node_names.append("DIRECT")

        # 主代理組（fallback 自動切換）
        proxy_group = {
            "name": "PROXY",
            "type": "fallback",  # 自動切換到可用節點
            "proxies": node_names,
            "url": "http://www.gstatic.com/generate_204",
            "interval": 60,  # 60 秒健康檢查
            "timeout": 5000,  # 5 秒超時（毫秒）
        }

        return [proxy_group]

    # ============================================================
    # 區塊 G：配置持久化
    # ============================================================

    def save_clash_config(self, config: Dict[str, Any], output_path: str) -> bool:
        """
        保存 Clash 配置到 YAML 文件

        Args:
            config: Clash 配置字典
            output_path: 輸出文件路徑

        Returns:
            是否保存成功
        """
        try:
            output_file = Path(output_path)

            # 確保目錄存在
            output_file.parent.mkdir(parents=True, exist_ok=True)

            # 保存為 YAML
            with open(output_file, "w", encoding="utf-8") as f:
                yaml.safe_dump(
                    config,
                    f,
                    allow_unicode=True,
                    default_flow_style=False,
                    sort_keys=False,
                )

            logger.info(f"[RoutingRules] Clash config saved: {output_path}")
            return True

        except Exception as e:
            logger.error(f"[RoutingRules] Failed to save Clash config: {e}")
            return False

    def generate_and_save(
        self, output_path: str, nodes: Optional[List[Dict[str, Any]]] = None
    ) -> bool:
        """
        生成並保存 Clash 配置（便捷方法）

        Args:
            output_path: 輸出文件路徑
            nodes: 節點列表（可選）

        Returns:
            是否成功
        """
        config = self.generate_clash_config(nodes)
        return self.save_clash_config(config, output_path)

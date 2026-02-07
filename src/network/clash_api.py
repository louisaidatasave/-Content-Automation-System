"""
[SPEC 02] Clash API Client - Clash RESTful API 客戶端
與 Clash 核心進行 API 通信

[FIX 2026-01-23] 增加超時優化與重試機制

區塊結構：
    A. 初始化 - 連線參數與超時配置
    B. 代理查詢 - 獲取代理列表、當前代理、可用節點
    C. 代理切換 - 切換代理（含重試機制）
    D. 監控與測試 - 流量統計、延遲測試、版本查詢
    E. 配置管理 - 重新載入配置
    F. 健康檢查 - API 可用性檢查
"""

import logging
import time
import requests
from typing import Dict, Any, List, Optional

logger = logging.getLogger(__name__)


class ClashAPIClient:
    """Clash API 客戶端"""

    # ============================================================
    # 區塊 A：初始化
    # ============================================================

    def __init__(self, host: str = "127.0.0.1", port: int = 9090, secret: str = ""):
        """
        初始化 Clash API 客戶端

        Args:
            host: API 主機地址
            port: API 端口
            secret: API 密鑰
        """
        self.base_url = f"http://{host}:{port}"
        self.secret = secret
        self.headers: Dict[str, str] = {}

        if secret:
            self.headers["Authorization"] = f"Bearer {secret}"

        # [FIX 2026-01-23] 可配置超時和重試參數
        self.default_timeout = 5
        self.switch_timeout = 10  # 切換操作需要更長時間
        self.max_retries = 2

    # ============================================================
    # 區塊 B：代理查詢
    # ============================================================

    def get_proxies(self) -> Optional[Dict[str, Any]]:
        """
        獲取代理列表

        Returns:
            代理信息字典
        """
        try:
            response = requests.get(
                f"{self.base_url}/proxies", headers=self.headers, timeout=5
            )
            response.raise_for_status()
            return response.json()
        except Exception as e:
            logger.error(f"[ClashAPI] Failed to get proxy list: {e}")
            return None

    # ============================================================
    # 區塊 C：代理切換
    # ============================================================

    def switch_proxy(self, group: str, proxy: str) -> bool:
        """
        切換代理（含重試機制）

        [FIX 2026-01-23] 增加重試機制，處理偶發的超時問題

        Args:
            group: 代理組名稱
            proxy: 代理名稱

        Returns:
            是否切換成功
        """
        for attempt in range(self.max_retries + 1):
            try:
                response = requests.put(
                    f"{self.base_url}/proxies/{group}",
                    headers=self.headers,
                    json={"name": proxy},
                    timeout=self.switch_timeout,  # 使用較長的切換超時
                )
                response.raise_for_status()
                logger.info(f"[ClashAPI] Proxy switched: {group} -> {proxy}")
                return True
            except requests.exceptions.Timeout:
                if attempt < self.max_retries:
                    logger.warning(
                        f"[ClashAPI] Switch timeout, retry {attempt + 1}/{self.max_retries}"
                    )
                    time.sleep(1)
                    continue
                logger.error(
                    f"[ClashAPI] Switch timeout after {self.max_retries} retries: {group} -> {proxy}"
                )
                return False
            except requests.exceptions.RequestException as e:
                # 網絡錯誤也嘗試重試
                if attempt < self.max_retries:
                    logger.warning(
                        f"[ClashAPI] Switch failed, retry {attempt + 1}/{self.max_retries}: {e}"
                    )
                    time.sleep(1)
                    continue
                logger.error(f"[ClashAPI] Failed to switch proxy after retries: {e}")
                return False
            except Exception as e:
                logger.error(f"[ClashAPI] Unexpected error switching proxy: {e}")
                return False
        return False

    # ============================================================
    # 區塊 D：監控與測試
    # ============================================================

    def get_traffic(self) -> Optional[Dict[str, int]]:
        """
        獲取流量統計

        Returns:
            流量統計字典
        """
        try:
            response = requests.get(
                f"{self.base_url}/traffic", headers=self.headers, timeout=5
            )
            response.raise_for_status()
            return response.json()
        except Exception as e:
            logger.error(f"[ClashAPI] Failed to get traffic stats: {e}")
            return None

    def test_proxy_delay(
        self, proxy: str, test_url: str = "http://www.gstatic.com/generate_204"
    ) -> Optional[int]:
        """
        測試代理延遲

        Args:
            proxy: 代理名稱
            test_url: 測試 URL

        Returns:
            延遲（毫秒）
        """
        try:
            response = requests.get(
                f"{self.base_url}/proxies/{proxy}/delay",
                headers=self.headers,
                params={"url": test_url, "timeout": 5000},
                timeout=10,
            )
            response.raise_for_status()
            data = response.json()
            return data.get("delay")
        except Exception as e:
            logger.debug(f"[ClashAPI] Delay test failed {proxy}: {e}")
            return None

    def get_version(self) -> Optional[str]:
        """
        獲取 Clash 版本

        Returns:
            版本字串
        """
        try:
            response = requests.get(
                f"{self.base_url}/version", headers=self.headers, timeout=5
            )
            response.raise_for_status()
            data = response.json()
            return data.get("version")
        except Exception as e:
            logger.debug(f"[ClashAPI] Failed to get version: {e}")
            return None

    # ============================================================
    # 區塊 E：配置管理
    # ============================================================

    def reload_config(self, config_path: str = "") -> bool:
        """
        重新載入配置

        Args:
            config_path: 配置文件路徑（可選）

        Returns:
            是否成功
        """
        try:
            payload: Dict[str, str] = {}
            if config_path:
                payload["path"] = config_path

            response = requests.put(
                f"{self.base_url}/configs",
                headers=self.headers,
                json=payload,
                timeout=10,
            )
            response.raise_for_status()
            logger.info("[ClashAPI] Config reloaded")
            return True
        except Exception as e:
            logger.error(f"[ClashAPI] Failed to reload config: {e}")
            return False

    # ============================================================
    # 區塊 B（續）：代理查詢
    # ============================================================

    def get_current_proxy(self, group: str = "PROXY") -> Optional[str]:
        """
        獲取當前使用的代理

        Args:
            group: 代理組名稱

        Returns:
            當前代理名稱
        """
        try:
            response = requests.get(
                f"{self.base_url}/proxies/{group}", headers=self.headers, timeout=5
            )
            response.raise_for_status()
            data = response.json()
            return data.get("now")
        except Exception as e:
            logger.debug(f"[ClashAPI] Failed to get current proxy: {e}")
            return None

    # ============================================================
    # 區塊 F：健康檢查
    # ============================================================

    def health_check(self) -> bool:
        """
        健康檢查

        Returns:
            API 是否正常
        """
        try:
            response = requests.get(
                f"{self.base_url}/version", headers=self.headers, timeout=3
            )
            return response.status_code == 200
        except:
            return False

    def get_available_proxies(self, group: str = "PROXY") -> List[str]:
        """
        獲取 Clash 中實際可用的節點列表

        Args:
            group: 代理組名稱，默認為 'PROXY'

        Returns:
            節點名稱列表（已過濾特殊節點），如果失敗返回空列表

        Example:
            >>> clash_api.get_available_proxies('PROXY')
            ['節點1', '節點2', '節點3', ...]
        """
        try:
            response = requests.get(
                f"{self.base_url}/proxies/{group}", headers=self.headers, timeout=5
            )
            response.raise_for_status()
            data = response.json()

            # Clash API 返回格式:
            # {
            #   "all": ["節點1", "節點2", "DIRECT", "REJECT", ...],
            #   "now": "當前使用的節點",
            #   "type": "Selector",
            #   "history": [...]
            # }
            all_proxies = data.get("all", [])

            # 🔥 修正: 過濾掉特殊節點 (DIRECT, REJECT, GLOBAL)
            # 這些不是真正的 VPN 節點，避免誤判
            filtered_proxies = [
                proxy
                for proxy in all_proxies
                if proxy not in ["DIRECT", "REJECT", "GLOBAL"]
            ]

            logger.debug(
                f"[ClashAPI] Got {len(filtered_proxies)} proxies from group '{group}' "
                f"(filtered from {len(all_proxies)} total)"
            )
            return filtered_proxies

        except requests.exceptions.Timeout:
            logger.error(f"[ClashAPI] Timeout getting proxies from group '{group}'")
            return []
        except requests.exceptions.RequestException as e:
            logger.error(f"[ClashAPI] Failed to get proxies from group '{group}': {e}")
            return []
        except Exception as e:
            logger.error(f"[ClashAPI] Unexpected error getting proxies: {e}")
            return []

"""
[SPEC 02] Network Health Checker - 網路健康檢查器
定期檢查網路服務健康狀態
"""

import logging
import threading
import time
import requests
from typing import Dict, Any, Optional

logger = logging.getLogger(__name__)


class NetworkHealthChecker:
    """網路健康檢查器"""

    def __init__(self, config: Dict[str, Any], daemon, clash_api=None):
        """
        Initialize health checker

        Args:
            config: Configuration dictionary
            daemon: Clash daemon instance
            clash_api: Clash API client (optional)
        """
        self.config = config
        # FIX: health_check config is at top level after merge
        self.health_config = config.get("health_check", {})
        self.daemon = daemon
        self.clash_api = clash_api

        self.interval = self.health_config.get("interval", 60)
        # FIX: test_url is in network config at top level
        self.test_url = config.get("network", {}).get(
            "test_url", "https://www.youtube.com"
        )

        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._last_status: Dict[str, Any] = {}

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
        if self._thread:
            self._thread.join(timeout=5)

        logger.info("[NetworkHealth] Health checker stopped")

    def _check_loop(self) -> None:
        """檢查循環"""
        # 首次啟動時先等待，避免與初始測試衝突
        logger.info(
            f"[NetworkHealth] Will start periodic checks in {self.interval} seconds"
        )
        time.sleep(self.interval)

        while self._running:
            try:
                self.check_health()
                time.sleep(self.interval)
            except Exception as e:
                logger.error(f"[NetworkHealth] Check failed: {e}", exc_info=True)
                time.sleep(60)

    def check_health(self) -> Dict[str, bool]:
        """
        執行健康檢查

        Returns:
            檢查結果字典
        """
        results = {}

        # 檢查 Clash 進程
        results["clash_process"] = self.daemon.is_running()

        # 檢查 Clash API 響應
        results["clash_api"] = self._check_clash_api()

        # 檢查代理連通性
        results["proxy_connectivity"] = self._check_proxy()

        # 檢查 YouTube 訪問
        results["youtube_access"] = self._check_youtube()

        self._last_status = results

        # 記錄結果
        if all(results.values()):
            logger.debug("[NetworkHealth] All checks passed")
        else:
            failed = [k for k, v in results.items() if not v]
            logger.warning(f"[NetworkHealth] Checks failed: {', '.join(failed)}")

            # 自動恢復
            if self.health_config.get("auto_recovery", True):
                self._auto_recover(failed)

        return results

    def _check_clash_api(self) -> bool:
        """檢查 Clash API 是否響應"""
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
        """檢查代理連通性（使用 HTTPS 確保準確測試）"""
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

        [FIX 2026-01-23] 必須通過代理檢查 YouTube，否則無法準確反映 VPN 狀態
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

    def _auto_recover(self, failed_checks: list) -> None:
        """
        自動恢復

        Args:
            failed_checks: 失敗的檢查項目列表
        """
        logger.info(
            f"[NetworkHealth] Attempting auto recovery: {', '.join(failed_checks)}"
        )

        # Clash 進程或 API 異常 → 重啟
        if "clash_process" in failed_checks or "clash_api" in failed_checks:
            logger.info("[NetworkHealth] Restarting Clash process...")
            self.daemon.restart()

    def get_status(self) -> Dict[str, Any]:
        """
        獲取健康狀態

        Returns:
            狀態字典
        """
        return {
            "running": self._running,
            "last_check": self._last_status,
            "healthy": all(self._last_status.values()) if self._last_status else None,
        }

"""
[SPEC 03] Scheduled Health Checks - 定期健康檢查
定期執行系統健康檢查和維護任務
"""

import logging
import subprocess
import sys
import requests
import re
from pathlib import Path
from typing import Dict, Any, Optional
from apscheduler.schedulers.background import BackgroundScheduler
from packaging import version

logger = logging.getLogger(__name__)


class ScheduledHealthChecks:
    """定期健康檢查排程器"""

    def __init__(
        self,
        config: Dict[str, Any],
        database=None,
        api_key_checker=None,  # Callable[[], Tuple[bool, Optional[str]]] - returns (has_keys, api_key)
        cleanup_handler=None,  # Callable[[], None] - runs cleanup tasks
        recovery_handler=None,  # Callable[[], int] - retries failed downloads, returns count
    ):
        """
        初始化排程器

        Args:
            config: 系統配置
            database: 資料庫實例（用於清理和重試任務）
            api_key_checker: API Key 檢查函數，返回 (是否有key, key值)
            cleanup_handler: 清理任務處理函數
            recovery_handler: 失敗重試處理函數，返回重試數量
        """
        self.config = config
        self.db = database
        self.scheduler = BackgroundScheduler()

        # 依賴注入的處理器（Block 1 不再直接依賴 modules/*）
        self._api_key_checker = api_key_checker
        self._cleanup_handler = cleanup_handler
        self._recovery_handler = recovery_handler

    def start(self):
        """啟動所有定期檢查"""
        logger.info("[ScheduledCheck] Starting scheduled health checks...")

        # 每 24 小時執行一次日常檢查
        self.scheduler.add_job(
            self.daily_health_check,
            "cron",
            hour=3,
            minute=0,
            id="daily_health_check",
            name="Daily Health Check",
        )
        logger.info("[ScheduledCheck] ✓ Daily health check scheduled (03:00)")

        # 每 3 天檢查 yt-dlp 版本
        self.scheduler.add_job(
            self.check_ytdlp_version,
            "interval",
            days=3,
            id="ytdlp_version_check",
            name="yt-dlp Version Check",
        )
        logger.info("[ScheduledCheck] ✓ yt-dlp version check scheduled (every 3 days)")

        # 每 7 天檢查 ffmpeg 版本（僅通知，不自動更新）- V3.1
        self.scheduler.add_job(
            self.check_ffmpeg_version,
            "interval",
            days=7,
            id="ffmpeg_version_check",
            name="ffmpeg Version Check",
        )
        logger.info("[ScheduledCheck] ✓ ffmpeg version check scheduled (every 7 days)")

        # 每 6 小時執行清理任務（臨時檔案、舊任務、資料庫維護）
        self.scheduler.add_job(
            self.run_cleanup_tasks,
            "interval",
            hours=6,
            id="cleanup_tasks",
            name="Cleanup Tasks",
        )
        logger.info("[ScheduledCheck] ✓ Cleanup tasks scheduled (every 6 hours)")

        # 每 12 小時重試失敗任務
        self.scheduler.add_job(
            self.retry_failed_downloads,
            "interval",
            hours=12,
            id="retry_failed",
            name="Retry Failed Downloads",
        )
        logger.info("[ScheduledCheck] ✓ Retry failed tasks scheduled (every 12 hours)")

        self.scheduler.start()
        logger.info("[ScheduledCheck] ✓ Scheduler started")

    def stop(self):
        """停止排程器"""
        if self.scheduler.running:
            self.scheduler.shutdown(wait=True)
            logger.info("[ScheduledCheck] ✓ Scheduler stopped")

    def daily_health_check(self):
        """每日健康檢查"""
        logger.info("[ScheduledCheck] Running daily health check...")

        checks = {
            "network": self._check_network_connectivity(),
            "oauth": self._check_oauth_token(),
            "youtube_api": self._check_youtube_api(),
        }

        # 記錄結果
        for name, result in checks.items():
            status = "✓" if result else "✗"
            logger.info(f"[ScheduledCheck]   {status} {name}")

        # 如果有失敗項目，發送通知
        if not all(checks.values()):
            logger.warning(
                "[ScheduledCheck] ⚠ Some checks failed, please check system status"
            )
        else:
            logger.info("[ScheduledCheck] ✓ All checks passed")

    def _check_network_connectivity(self) -> bool:
        """檢查網路連線"""
        try:
            response = requests.get("https://www.youtube.com", timeout=10)
            if response.status_code == 200:
                logger.debug("[ScheduledCheck] Network connectivity OK")
                return True
            else:
                logger.warning(
                    f"[ScheduledCheck] Network connectivity error | status={response.status_code}"
                )
                return False
        except Exception as e:
            logger.error(f"[ScheduledCheck] ✗ Network connectivity failed | error={e}")
            return False

    def _check_oauth_token(self) -> bool:
        """驗證 OAuth Token（非互動式，不會觸發授權流程）"""
        # [V2.1] 使用 config 中的 subscription.token_file 路徑
        token_file = Path(
            self.config.get("subscription", {}).get(
                "token_file", "data/youtube_token.pickle"
            )
        )

        if not token_file.exists():
            logger.warning("[ScheduledCheck] OAuth token file not found")
            return False

        try:
            import pickle
            from google.auth.transport.requests import Request

            with open(token_file, "rb") as f:
                credentials = pickle.load(f)

            # 檢查 credentials 是否存在
            if not credentials:
                logger.warning("[ScheduledCheck] OAuth credentials empty")
                return False

            # 檢查是否有 refresh_token（最重要）
            if not credentials.refresh_token:
                logger.warning("[ScheduledCheck] No refresh token available")
                return False

            # 如果 token 有效，直接通過
            if credentials.valid:
                logger.debug("[ScheduledCheck] OAuth token valid")
                return True

            # 如果過期，嘗試 refresh（但不觸發 OAuth flow）
            if credentials.expired:
                try:
                    credentials.refresh(Request())
                    # 更新 pickle 檔案
                    with open(token_file, "wb") as f:
                        pickle.dump(credentials, f)
                    logger.debug("[ScheduledCheck] OAuth token refreshed")
                    return True
                except Exception as e:
                    error_str = str(e).lower()
                    if "invalid_grant" in error_str or "revoked" in error_str:
                        logger.error(
                            f"[ScheduledCheck] ✗ OAuth token invalid | error={e}"
                        )
                        return False
                    else:
                        # 網路問題：有 refresh_token 就算通過
                        logger.warning(
                            f"[ScheduledCheck] ⚠ Token refresh failed (network?), but refresh_token exists | error={e}"
                        )
                        return True

            return True

        except Exception as e:
            logger.error(f"[ScheduledCheck] ✗ OAuth check error | error={e}")
            return False

    def _check_youtube_api(self) -> bool:
        """檢查 YouTube Data API 可用性（使用注入的 API Key checker）"""
        try:
            # 使用注入的 api_key_checker
            if not self._api_key_checker:
                logger.warning(
                    "[ScheduledCheck] API key checker not configured, skipping YouTube API check"
                )
                return True  # 沒有設定 checker 時跳過檢查（視為通過）

            has_keys, api_key = self._api_key_checker()

            if not has_keys or not api_key:
                logger.warning("[ScheduledCheck] No API keys available")
                return False

            # 簡單的 API 測試請求
            response = requests.get(
                "https://www.googleapis.com/youtube/v3/videos",
                params={"part": "id", "id": "dQw4w9WgXcQ", "key": api_key},
                timeout=10,
            )

            if response.status_code == 200:
                logger.debug("[ScheduledCheck] YouTube API accessible")
                return True
            else:
                logger.warning(
                    f"[ScheduledCheck] YouTube API error | status={response.status_code}"
                )
                return False

        except Exception as e:
            logger.error(f"[ScheduledCheck] ✗ YouTube API check failed | error={e}")
            return False

    def check_ytdlp_version(self):
        """檢查並更新 yt-dlp（僅在有新版本時）- V3.1"""
        logger.info("[ScheduledCheck] Checking yt-dlp version...")

        try:
            # 步驟 1: 取得本地版本
            current_version = self._get_local_ytdlp_version()
            if not current_version:
                logger.error("[ScheduledCheck] ✗ Cannot get local yt-dlp version")
                return

            logger.info(
                f"[ScheduledCheck] Current yt-dlp version | version={current_version}"
            )

            # 步驟 2: 取得遠端最新版本
            latest_version = self._get_remote_ytdlp_version()
            if not latest_version:
                logger.warning(
                    "[ScheduledCheck] ⚠ Cannot get remote yt-dlp version, skipping update"
                )
                return

            logger.info(
                f"[ScheduledCheck] Latest yt-dlp version | version={latest_version}"
            )

            # 步驟 3: 比較版本
            comparison = self._compare_versions(latest_version, current_version)

            if comparison > 0:
                # 有新版本，執行更新
                logger.info(
                    f"[ScheduledCheck] New version available | current={current_version} latest={latest_version}"
                )
                self._update_ytdlp(current_version, latest_version)
            elif comparison == 0:
                # 已是最新版本
                logger.info(
                    f"[ScheduledCheck] ✓ yt-dlp is up to date | version={current_version}"
                )
            else:
                # 本地版本較新（不常見）
                logger.info(
                    f"[ScheduledCheck] ⚠ Local version is newer | local={current_version} remote={latest_version}"
                )

        except Exception as e:
            logger.error(f"[ScheduledCheck] ✗ yt-dlp version check failed | error={e}")

    def run_cleanup_tasks(self):
        """
        執行清理任務（使用注入的 cleanup handler）

        包含：臨時檔案清理、下載佇列清理、資料庫維護
        """
        if not self.db:
            logger.warning("[ScheduledCheck] Database not available, skipping cleanup")
            return

        logger.info("[ScheduledCheck] Running cleanup tasks...")

        try:
            # 使用注入的 cleanup_handler
            if not self._cleanup_handler:
                logger.warning(
                    "[ScheduledCheck] Cleanup handler not configured, skipping cleanup"
                )
                return

            self._cleanup_handler()
            logger.info("[ScheduledCheck] ✓ Cleanup tasks completed")
        except Exception as e:
            logger.error(f"[ScheduledCheck] ✗ Cleanup tasks failed: {e}")

    def retry_failed_downloads(self):
        """
        重試失敗的下載任務（使用注入的 recovery handler）

        將 status='failed' 且 retry_count < 3 的任務重置為 pending
        """
        if not self.db:
            logger.warning("[ScheduledCheck] Database not available, skipping retry")
            return

        logger.info("[ScheduledCheck] Retrying failed downloads...")

        try:
            # 使用注入的 recovery_handler
            if not self._recovery_handler:
                logger.warning(
                    "[ScheduledCheck] Recovery handler not configured, skipping retry"
                )
                return

            count = self._recovery_handler()

            if count > 0:
                logger.info(f"[ScheduledCheck] ✓ Queued {count} failed tasks for retry")
            else:
                logger.info("[ScheduledCheck] ✓ No failed tasks to retry")
        except Exception as e:
            logger.error(f"[ScheduledCheck] ✗ Retry failed tasks error: {e}")

    def check_ffmpeg_version(self):
        """
        檢查 ffmpeg 版本（僅通知，不自動更新）- V3.1

        ffmpeg 採用保守策略：只檢查版本並記錄，由人工決定是否更新
        原因：基礎建設工具，語法改變可能導致系統癱瘓
        """
        logger.info("[ScheduledCheck] Checking ffmpeg version...")

        try:
            # 步驟 1: 取得本地版本
            current_version = self._get_local_ffmpeg_version()
            if not current_version:
                logger.error("[ScheduledCheck] ✗ Cannot get local ffmpeg version")
                return

            logger.info(
                f"[ScheduledCheck] Current ffmpeg version | version={current_version}"
            )

            # 步驟 2: 取得遠端最新版本
            latest_version = self._get_remote_ffmpeg_version()
            if not latest_version:
                logger.warning(
                    "[ScheduledCheck] ⚠ Cannot get remote ffmpeg version, skipping check"
                )
                return

            logger.info(
                f"[ScheduledCheck] Latest ffmpeg version | version={latest_version}"
            )

            # 步驟 3: 比較版本並通知（不自動更新）
            comparison = self._compare_versions(latest_version, current_version)

            if comparison > 0:
                # 有新版本，記錄警告
                logger.warning(
                    f"[ScheduledCheck] ⚠ ffmpeg update available | current={current_version} latest={latest_version}"
                )
                logger.warning(
                    "[ScheduledCheck] ⚠ Please manually update ffmpeg if needed (not auto-updated for stability)"
                )
            elif comparison == 0:
                # 已是最新版本
                logger.info(
                    f"[ScheduledCheck] ✓ ffmpeg is up to date | version={current_version}"
                )
            else:
                # 本地版本較新（可能是自定義編譯版本）
                logger.info(
                    f"[ScheduledCheck] ⚠ Local ffmpeg version is newer | local={current_version} remote={latest_version}"
                )

        except Exception as e:
            logger.error(f"[ScheduledCheck] ✗ ffmpeg version check failed | error={e}")

    # ============================================================
    # V3.1: Tool Version Management Helper Methods
    # ============================================================

    def _get_local_ytdlp_version(self) -> Optional[str]:
        """
        取得本地 yt-dlp 版本

        Returns:
            版本號字串（例如 "2025.11.12"），失敗時返回 None
        """
        try:
            ytdlp_path = self.config.get("paths", {}).get("ytdlp", "yt-dlp")

            result = subprocess.run(
                [ytdlp_path, "--version"],
                capture_output=True,
                timeout=5,
                text=True,
            )

            if result.returncode == 0:
                version_str = result.stdout.strip()
                logger.debug(f"[ScheduledCheck] Local yt-dlp version: {version_str}")
                return version_str
            else:
                logger.error(
                    f"[ScheduledCheck] Failed to get local yt-dlp version | stderr={result.stderr}"
                )
                return None

        except subprocess.TimeoutExpired:
            logger.error("[ScheduledCheck] Timeout getting local yt-dlp version")
            return None
        except Exception as e:
            logger.error(
                f"[ScheduledCheck] Error getting local yt-dlp version | error={e}"
            )
            return None

    def _get_remote_ytdlp_version(self) -> Optional[str]:
        """
        從 PyPI 獲取 yt-dlp 最新版本（包含 pre-release）

        Returns:
            最新版本號（例如 "2025.11.12"），失敗時返回 None
        """
        try:
            response = requests.get("https://pypi.org/pypi/yt-dlp/json", timeout=10)

            if response.status_code == 200:
                data = response.json()
                latest_version = data["info"]["version"]
                logger.debug(
                    f"[ScheduledCheck] Remote yt-dlp version: {latest_version}"
                )
                return latest_version
            else:
                logger.error(
                    f"[ScheduledCheck] Failed to get remote yt-dlp version | status={response.status_code}"
                )
                return None

        except Exception as e:
            logger.error(
                f"[ScheduledCheck] Error getting remote yt-dlp version | error={e}"
            )
            return None

    def _compare_versions(self, ver1: str, ver2: str) -> int:
        """
        比較兩個版本號

        Args:
            ver1: 第一個版本號
            ver2: 第二個版本號

        Returns:
            1 if ver1 > ver2
            0 if ver1 == ver2
            -1 if ver1 < ver2
        """
        try:
            v1 = version.parse(ver1)
            v2 = version.parse(ver2)

            if v1 > v2:
                return 1
            elif v1 < v2:
                return -1
            else:
                return 0

        except Exception as e:
            logger.error(f"[ScheduledCheck] Error comparing versions | error={e}")
            # 發生錯誤時視為相同版本（不更新）
            return 0

    def _update_ytdlp(self, current_version: str, latest_version: str):
        """
        執行 yt-dlp 更新並驗證結果

        Args:
            current_version: 當前版本
            latest_version: 目標版本
        """
        try:
            logger.info("[ScheduledCheck] Updating yt-dlp to latest version...")

            # 執行 pip install 更新（包含 --pre 以獲取 nightly 版本）
            update_result = subprocess.run(
                [sys.executable, "-m", "pip", "install", "-U", "yt-dlp", "--pre"],
                capture_output=True,
                timeout=60,
                text=True,
            )

            if update_result.returncode == 0:
                # 驗證更新結果
                new_version = self._get_local_ytdlp_version()

                if new_version:
                    if new_version == latest_version:
                        logger.info(
                            f"[ScheduledCheck] ✓ yt-dlp updated successfully | from={current_version} to={new_version}"
                        )
                    elif self._compare_versions(new_version, current_version) > 0:
                        logger.info(
                            f"[ScheduledCheck] ✓ yt-dlp updated | from={current_version} to={new_version} (expected {latest_version})"
                        )
                    else:
                        logger.warning(
                            f"[ScheduledCheck] ⚠ Update completed but version unchanged | version={new_version}"
                        )
                else:
                    logger.warning(
                        "[ScheduledCheck] ⚠ Update completed but cannot verify new version"
                    )
            else:
                logger.error(
                    f"[ScheduledCheck] ✗ yt-dlp update failed | stderr={update_result.stderr}"
                )

        except subprocess.TimeoutExpired:
            logger.error("[ScheduledCheck] ✗ yt-dlp update timeout")
        except Exception as e:
            logger.error(f"[ScheduledCheck] ✗ yt-dlp update error | error={e}")

    def _get_local_ffmpeg_version(self) -> Optional[str]:
        """
        取得本地 ffmpeg 版本

        Returns:
            版本號字串（例如 "6.1.1" 或 "N-121722"），失敗時返回 None
        """
        try:
            ffmpeg_path = self.config.get("paths", {}).get("ffmpeg", "ffmpeg")

            result = subprocess.run(
                [ffmpeg_path, "-version"],
                capture_output=True,
                timeout=5,
                text=True,
            )

            if result.returncode == 0:
                # ffmpeg 輸出格式:
                # 1. Release: "ffmpeg version 6.1.1 Copyright (c) ..."
                # 2. Build:   "ffmpeg version N-121722-gf2b9b1923d-20251109 Copyright (c) ..."

                # 優先嘗試提取 semantic version (x.y.z)
                match = re.search(r"ffmpeg version (\d+\.\d+(?:\.\d+)?)", result.stdout)
                if match:
                    version_str = match.group(1)
                    logger.debug(
                        f"[ScheduledCheck] Local ffmpeg version: {version_str}"
                    )
                    return version_str

                # 如果是 build 版本（N-xxxxx），提取整個版本字串
                match = re.search(r"ffmpeg version (N-\d+)", result.stdout)
                if match:
                    version_str = match.group(1)
                    logger.debug(
                        f"[ScheduledCheck] Local ffmpeg version (build): {version_str}"
                    )
                    # Build 版本無法比較，返回 None 表示跳過檢查
                    logger.info(
                        "[ScheduledCheck] Local ffmpeg is development build, skipping version check"
                    )
                    return None

                logger.error("[ScheduledCheck] Cannot parse ffmpeg version output")
                return None
            else:
                logger.error(
                    f"[ScheduledCheck] Failed to get local ffmpeg version | stderr={result.stderr}"
                )
                return None

        except subprocess.TimeoutExpired:
            logger.error("[ScheduledCheck] Timeout getting local ffmpeg version")
            return None
        except Exception as e:
            logger.error(
                f"[ScheduledCheck] Error getting local ffmpeg version | error={e}"
            )
            return None

    def _get_remote_ffmpeg_version(self) -> Optional[str]:
        """
        從 GitHub API 獲取 ffmpeg 最新版本標籤

        Returns:
            最新版本號（例如 "7.1"），失敗時返回 None
        """
        try:
            # 使用 GitHub Tags API 獲取最新版本
            response = requests.get(
                "https://api.github.com/repos/FFmpeg/FFmpeg/tags?per_page=100",
                timeout=10,
                headers={"Accept": "application/vnd.github.v3+json"},
            )

            if response.status_code == 200:
                tags = response.json()

                # 過濾並解析版本號（只保留 n 開頭的正式版本）
                versions = []
                for tag in tags:
                    tag_name = tag.get("name", "")
                    # ffmpeg 正式版本格式: n7.1, n7.0.2, n6.1.1 等
                    if tag_name.startswith("n"):
                        match = re.search(r"n(\d+\.\d+(?:\.\d+)?)", tag_name)
                        if match:
                            versions.append(match.group(1))

                if versions:
                    # 使用 packaging.version 排序並取最新版本
                    latest_version = max(versions, key=lambda v: version.parse(v))
                    logger.debug(
                        f"[ScheduledCheck] Remote ffmpeg version: {latest_version}"
                    )
                    return latest_version
                else:
                    logger.error("[ScheduledCheck] No valid version tags found")
                    return None
            else:
                logger.error(
                    f"[ScheduledCheck] Failed to get remote ffmpeg version | status={response.status_code}"
                )
                return None

        except Exception as e:
            logger.error(
                f"[ScheduledCheck] Error getting remote ffmpeg version | error={e}"
            )
            return None

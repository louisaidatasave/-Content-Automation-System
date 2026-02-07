"""
Error Handler - 錯誤處理與分類
分類和處理下載錯誤

優化：
- 新增 RATE_LIMITED 錯誤類型（HTTP 429）
- 指數退避策略，針對限流有更長的等待時間
- 可配置的重試參數
"""

import logging
import time
import random
from typing import Dict, Any, Optional
from enum import Enum

from core.repositories import QueueRepository

logger = logging.getLogger(__name__)


class ErrorType(Enum):
    """錯誤類型"""

    NETWORK = "network"  # 網路錯誤（可重試）
    TIMEOUT = "timeout"  # 超時（可重試）
    RATE_LIMITED = "rate_limited"  # HTTP 429 被限流（需要長時間等待）
    VIDEO_UNAVAILABLE = "unavailable"  # 影片不可用（不可重試）
    PRIVATE = "private"  # 私人影片（不可重試）
    AGE_RESTRICTED = "age_restricted"  # 年齡限制（需要 cookies）
    FORMAT = "format"  # 格式錯誤（可降級）
    DISK_SPACE = "disk_space"  # 磁碟空間不足（系統錯誤）
    PERMISSION = "permission"  # 權限問題（系統錯誤）
    MEMBERSHIP = "membership"  # 會員專屬（永久失敗）
    COPYRIGHT = "copyright"  # 版權下架（永久失敗）
    BOT_CHECK = "bot_check"  # 需要登入驗證（可用 cookies）
    PREMIERES = "premieres"  # 預告片（等待後重試）
    CLIENT_FALLBACK = (
        "client_fallback"  # [2026-02-07] Android client 失敗，需降級到 web client
    )
    UNKNOWN = "unknown"  # 未知錯誤


class ErrorHandler:
    """錯誤處理器"""

    # 格式降級序列（類變數）
    FORMAT_FALLBACKS = [
        "bv*[ext=mp4]+ba[ext=m4a]/bv*+ba/b[ext=mp4]/b",  # Level 0 - 與 presets.yaml 一致
        "bv*+ba/b[ext=mp4]/b",  # Level 1 - 放寬格式限制
        "bv*+ba/b",  # Level 2 - 任意 video+audio
        "b[ext=mp4]",  # Level 3 - 合併 mp4
        "b",  # Level 4 - 任意格式
        "18",  # Level 5 - Android client 常見的 360p mp4
    ]

    def __init__(self, config: Dict[str, Any], database, on_network_error=None):
        """
        初始化錯誤處理器

        Args:
            config: 配置字典
            database: 資料庫實例
            on_network_error: 網路錯誤回調函數（V2 優化）
        """
        self.config = config
        self.db = database
        self.on_network_error = on_network_error  # V2: 網路錯誤回調

        # D9: AuthManager 單例化（延遲初始化）
        self._auth_manager = None

        # D11: 使用 DAO 層
        self._queue_repo = QueueRepository(database)

        download_config = config.get("download", {})
        rate_control = download_config.get("rate_control", {})

        # 一般錯誤重試配置（給 Clash 足夠時間切換節點）
        self.max_retries = download_config.get("retries", 5)
        self.retry_delays = [5, 15, 30, 60, 120]  # 逐步增加等待時間

        # 429 限流專用配置
        self.rate_limit_base_delay = rate_control.get("rate_limit_base_delay", 60)
        self.rate_limit_max_delay = rate_control.get("rate_limit_max_delay", 600)
        self.rate_limit_max_retries = rate_control.get("rate_limit_max_retries", 5)

    def _get_format_level(self, format_str: str) -> int:
        """
        獲取格式級別

        Args:
            format_str: 格式字串

        Returns:
            格式級別 (0-7)，如果未找到返回 -1
        """
        for i, fmt in enumerate(self.FORMAT_FALLBACKS):
            if format_str == fmt:
                return i
        return -1

    def classify_error(self, error_message: str) -> ErrorType:
        """
        分類錯誤（分層匹配：具體優先，寬泛在後）

        Args:
            error_message: 錯誤消息

        Returns:
            錯誤類型
        """
        error_lower = error_message.lower()

        # ========== 第一層：HTTP 狀態碼匹配（最具體）==========
        # HTTP 404 - 資源不存在，不應重試
        if "http error 404" in error_lower or "404: not found" in error_lower:
            return ErrorType.VIDEO_UNAVAILABLE

        # HTTP 429 - 限流，需要等待後重試
        if "http error 429" in error_lower or "429" in error_lower:
            return ErrorType.RATE_LIMITED

        # HTTP 403 - 禁止訪問（可能需要認證）
        if "http error 403" in error_lower:
            return ErrorType.AGE_RESTRICTED

        # ========== 第二層：完整短語匹配 ==========

        # 【新增】需要登入驗證（必須在 AGE_RESTRICTED 之前！）
        bot_check_phrases = [
            "sign in to confirm you're not a bot",
            "confirm you're not a bot",
        ]
        if any(phrase in error_lower for phrase in bot_check_phrases):
            return ErrorType.BOT_CHECK

        # 【新增】會員專屬（永久失敗）
        membership_phrases = [
            "join this channel to get access",
            "members-only content",
            "available to this channel's members",
        ]
        if any(phrase in error_lower for phrase in membership_phrases):
            return ErrorType.MEMBERSHIP

        # 【新增】版權下架（永久失敗）
        copyright_phrases = [
            "blocked it in your country on copyright grounds",
            "due to a copyright claim",
            "blocked it on copyright grounds",
        ]
        if any(phrase in error_lower for phrase in copyright_phrases):
            return ErrorType.COPYRIGHT

        # 【新增】Premieres 預告片（等待後重試）
        premieres_phrases = [
            "premieres in",
            "premiere will begin",
            "scheduled for",
        ]
        if any(phrase in error_lower for phrase in premieres_phrases):
            return ErrorType.PREMIERES

        # [2026-02-07] Android client 需降級到 web client 的情況
        # 兒童影片、UNPLAYABLE 狀態、某些格式錯誤
        client_fallback_phrases = [
            "unplayable",
            "made for kids",
            "content is not available",
            "player_client=android",  # 明確 Android client 錯誤
            "android player api",
            "android client",
        ]
        if any(phrase in error_lower for phrase in client_fallback_phrases):
            return ErrorType.CLIENT_FALLBACK

        # 限流相關
        rate_limit_phrases = [
            "too many requests",
            "rate limit",
            "rate-limit",
            "ratelimit",
            "throttle",
            "quota exceeded",
            "temporarily blocked",
            "please wait",
            "try again later",
        ]
        if any(phrase in error_lower for phrase in rate_limit_phrases):
            return ErrorType.RATE_LIMITED

        # Windows 權限錯誤
        permission_phrases = [
            "winerror 5",
            "winerror 32",
            "access denied",
            "access is denied",
            "存取被拒",
            "程序無法存取檔案",
            "拒絕存取",
            "being used by another process",
            "file is locked",
        ]
        if any(phrase in error_lower for phrase in permission_phrases):
            return ErrorType.PERMISSION

        # 格式錯誤（完整短語）
        format_phrases = [
            "requested format is not available",
            "no video formats found",
            "format is not available",
            "unsupported format",
        ]
        if any(phrase in error_lower for phrase in format_phrases):
            return ErrorType.FORMAT

        # HLS 串流錯誤（完整短語）
        hls_phrases = [
            "fragment 1 not found",
            "fragment not found",
            "did not get any data blocks",
        ]
        if any(phrase in error_lower for phrase in hls_phrases):
            return ErrorType.NETWORK

        # 私人影片
        if "video is private" in error_lower or "this video is private" in error_lower:
            return ErrorType.PRIVATE

        # ========== 第三層：關鍵字匹配（較寬泛）==========
        # 網路錯誤
        network_keywords = [
            "network",
            "connection",
            "connect error",
            "ssl:",
            "wrong_version_number",
            "eof occurred",
            "unable to connect",
            "unable to download",
            "context deadline exceeded",
            "proxy",
        ]
        if any(keyword in error_lower for keyword in network_keywords):
            return ErrorType.NETWORK

        # 超時錯誤
        if "timeout" in error_lower or "timed out" in error_lower:
            return ErrorType.TIMEOUT

        # 私人影片（寬泛匹配）
        if "private" in error_lower:
            return ErrorType.PRIVATE

        # 影片不可用
        unavailable_keywords = ["unavailable", "removed", "deleted", "does not exist"]
        if any(keyword in error_lower for keyword in unavailable_keywords):
            if "format" not in error_lower:  # 排除格式錯誤
                return ErrorType.VIDEO_UNAVAILABLE

        # 年齡限制
        if any(
            keyword in error_lower for keyword in ["age", "sign in", "login required"]
        ):
            return ErrorType.AGE_RESTRICTED

        # 權限問題（寬泛匹配）
        if "permission" in error_lower:
            return ErrorType.PERMISSION

        # 磁碟空間
        if any(keyword in error_lower for keyword in ["disk", "space", "no space"]):
            return ErrorType.DISK_SPACE

        # 編解碼器問題
        if "codec" in error_lower:
            return ErrorType.FORMAT

        return ErrorType.UNKNOWN

    def handle_error(
        self,
        video_id: str,
        error: str,
        retry_count: int = 0,
        task: Dict[str, Any] = None,
    ) -> Dict[str, Any]:
        """
        處理錯誤

        Args:
            video_id: 影片 ID
            error: 錯誤消息
            retry_count: 當前重試次數
            task: 任務配置（用於格式降級）

        Returns:
            處理結果
        """
        error_type = self.classify_error(error)

        logger.warning(f"[ErrorHandler] {video_id}: {error_type.value} - {error}")

        # 記錄錯誤到資料庫
        self._log_error(video_id, error, error_type.value)

        # 根據錯誤類型決定處理方式

        # ========== HTTP 429 限流錯誤（特殊處理）==========
        if error_type == ErrorType.RATE_LIMITED:
            if retry_count < self.rate_limit_max_retries:
                # 指數退避：60s, 120s, 240s, 480s, 600s (最大)
                delay = min(
                    self.rate_limit_base_delay * (2**retry_count),
                    self.rate_limit_max_delay,
                )
                # 添加隨機抖動（±20%）避免同時重試
                jitter = delay * 0.2 * (2 * random.random() - 1)
                delay = int(delay + jitter)

                logger.warning(
                    f"[ErrorHandler] ⚠️ RATE LIMITED! {video_id} - "
                    f"Waiting {delay}s before retry ({retry_count + 1}/{self.rate_limit_max_retries})"
                )
                time.sleep(delay)

                return {
                    "should_retry": True,
                    "retry_count": retry_count + 1,
                    "error_type": error_type.value,
                    "rate_limited": True,
                    "wait_time": delay,
                }
            else:
                logger.error(
                    f"[ErrorHandler] ❌ Rate limit max retries reached: {video_id}"
                )
                return {
                    "should_retry": False,
                    "error_type": error_type.value,
                    "reason": "rate_limit_max_retries_exceeded",
                    "rate_limited": True,
                }

        # ========== 網路/超時錯誤（V2 優化：觸發節點切換）==========
        elif error_type in [ErrorType.NETWORK, ErrorType.TIMEOUT]:
            # V2: 通知網路層切換節點
            if self.on_network_error:
                self.on_network_error(error_type.value)

            if retry_count < self.max_retries:
                delay = self.retry_delays[min(retry_count, len(self.retry_delays) - 1)]

                logger.info(
                    f"[ErrorHandler] Network error, switching node and retry. "
                    f"Retry in {delay}s ({retry_count + 1}/{self.max_retries})"
                )

                time.sleep(delay)

                return {
                    "should_retry": True,
                    "retry_count": retry_count + 1,
                    "error_type": error_type.value,
                }
            else:
                logger.error(f"[ErrorHandler] Max retries reached: {video_id}")
                return {
                    "should_retry": False,
                    "error_type": error_type.value,
                    "reason": "max_retries_exceeded",
                }

        # ========== 格式錯誤（嘗試降級）==========
        elif error_type == ErrorType.FORMAT:
            # [2026-02-07] 如果正在用 Android client，先 fallback 到 web client
            # Android client 格式較少，web client 有更多格式可用
            if task and not task.get("ytdlp_options", {}).get("use_web_client"):
                logger.info(
                    f"[ErrorHandler] Format error with Android client, trying web client first: {video_id}"
                )
                return {
                    "should_retry": True,
                    "client_fallback": True,
                    "error_type": error_type.value,
                }

            # 已經是 web client，進行格式降級
            current_format = ""
            if task:
                current_format = task.get("ytdlp_options", {}).get("format", "")

            # 獲取當前級別
            current_index = self._get_format_level(current_format)

            # 檢查是否已達最大降級級別
            if current_index >= len(self.FORMAT_FALLBACKS) - 1:
                logger.error(
                    f"[ErrorHandler] Max format downgrade reached: {video_id} (Level {current_index})"
                )
                return {
                    "should_retry": False,
                    "error_type": error_type.value,
                    "reason": "max_format_downgrade_reached",
                }

            logger.info(
                f"[ErrorHandler] Trying format downgrade: {video_id} (Level {current_index} → {current_index + 1})"
            )
            return {
                "should_retry": True,
                "downgrade_format": True,
                "error_type": error_type.value,
            }

        # ========== 不可重試錯誤（永久失敗）==========
        elif error_type in [
            ErrorType.VIDEO_UNAVAILABLE,
            ErrorType.PRIVATE,
            ErrorType.MEMBERSHIP,
            ErrorType.COPYRIGHT,
        ]:
            logger.warning(
                f"[ErrorHandler] Permanent failure ({error_type.value}): {video_id}"
            )
            return {
                "should_retry": False,
                "error_type": error_type.value,
                "reason": "permanent_failure",
            }

        # ========== 年齡限制 / Auth 錯誤（嘗試用 cookies 重試）==========
        elif error_type in [ErrorType.AGE_RESTRICTED, ErrorType.BOT_CHECK]:
            # D9 修復：使用單例化的 AuthManager
            if self._auth_manager is None:
                from .auth.manager import AuthManager

                self._auth_manager = AuthManager(self.config)

            max_auth_retries = self._auth_manager.get_max_auth_retries()

            if (
                self._auth_manager.should_retry_with_auth(error)
                and retry_count < max_auth_retries
            ):
                logger.info(
                    f"[ErrorHandler] Auth error, retrying: {video_id} ({retry_count + 1}/{max_auth_retries})"
                )
                return {
                    "should_retry": True,
                    "retry_count": retry_count + 1,
                    "error_type": error_type.value,
                }
            else:
                logger.warning(
                    f"[ErrorHandler] Auth failed or max retries reached: {video_id}"
                )
                return {
                    "should_retry": False,
                    "error_type": error_type.value,
                    "reason": "auth_failed",
                }

        # ========== 磁碟空間不足（不可重試）==========
        elif error_type == ErrorType.DISK_SPACE:
            logger.error(f"[ErrorHandler] Disk space error: {error_type.value}")
            return {
                "should_retry": False,
                "error_type": error_type.value,
                "reason": "disk_space_error",
                "critical": True,
            }

        # ========== Premieres 預告片（等待後重試）==========
        elif error_type == ErrorType.PREMIERES:
            logger.info(
                f"[ErrorHandler] Premieres not ready, will retry after 24h: {video_id}"
            )
            return {
                "should_retry": False,
                "error_type": error_type.value,
                "reason": "premieres_not_ready",
            }

        # ========== Client 降級（Android -> Web）[2026-02-07] ==========
        elif error_type == ErrorType.CLIENT_FALLBACK:
            # 檢查是否已經在使用 web client
            if task and task.get("ytdlp_options", {}).get("use_web_client"):
                logger.warning(
                    f"[ErrorHandler] Already using web client, cannot fallback: {video_id}"
                )
                return {
                    "should_retry": False,
                    "error_type": error_type.value,
                    "reason": "client_fallback_exhausted",
                }

            logger.info(
                f"[ErrorHandler] Android client failed, falling back to web client: {video_id}"
            )
            return {
                "should_retry": True,
                "client_fallback": True,
                "error_type": error_type.value,
            }

        # ========== 權限錯誤（WinError 5 是暫時性問題，可重試）==========
        elif error_type == ErrorType.PERMISSION:
            if retry_count < self.max_retries:
                delay = self.retry_delays[min(retry_count, len(self.retry_delays) - 1)]
                logger.warning(
                    f"[ErrorHandler] Permission error (may be temporary file lock), "
                    f"retry in {delay}s ({retry_count + 1}/{self.max_retries})"
                )
                time.sleep(delay)
                return {
                    "should_retry": True,
                    "retry_count": retry_count + 1,
                    "error_type": error_type.value,
                }
            else:
                logger.error(
                    f"[ErrorHandler] Permission error, max retries reached: {video_id}"
                )
                return {
                    "should_retry": False,
                    "error_type": error_type.value,
                    "reason": "permission_error_max_retries",
                }

        # ========== 未知錯誤 ==========
        else:
            if retry_count < self.max_retries:
                delay = self.retry_delays[min(retry_count, len(self.retry_delays) - 1)]
                logger.warning(
                    f"[ErrorHandler] Unknown error, will retry in {delay}s ({retry_count + 1}/{self.max_retries})"
                )
                time.sleep(delay)

                return {
                    "should_retry": True,
                    "retry_count": retry_count + 1,
                    "error_type": error_type.value,
                }
            else:
                logger.error(
                    f"[ErrorHandler] Unknown error, max retries reached: {video_id}"
                )
                return {
                    "should_retry": False,
                    "retry_count": retry_count,
                    "error_type": error_type.value,
                    "reason": "max_retries_exceeded",
                }

    def downgrade_format(self, task: Dict[str, Any]) -> Dict[str, Any]:
        """
        降級影片格式

        Args:
            task: 任務配置

        Returns:
            新的任務配置
        """
        current_format = task.get("ytdlp_options", {}).get("format", "")
        current_index = self._get_format_level(current_format)

        # 降級到下一個格式
        if current_index < len(self.FORMAT_FALLBACKS) - 1:
            new_format = self.FORMAT_FALLBACKS[current_index + 1]
            logger.info(
                f"[ErrorHandler] Format downgrade: Level {current_index} → {current_index + 1}"
            )
            logger.debug(f"[ErrorHandler] New format: {new_format}")
            task["ytdlp_options"]["format"] = new_format
        else:
            # 已達最低格式，不再降級
            logger.error(
                f"[ErrorHandler] Already at lowest format (Level {current_index}), cannot downgrade"
            )

        return task

    def _log_error(self, video_id: str, error: str, error_type: str) -> None:
        """
        記錄錯誤到資料庫

        Args:
            video_id: 影片 ID
            error: 錯誤消息
            error_type: 錯誤類型
        """
        try:
            # D11 修復：使用 DAO 層
            self._queue_repo.log_error(video_id, error_type, error)
        except Exception as e:
            logger.debug(f"[ErrorHandler] Failed to log error: {e}")

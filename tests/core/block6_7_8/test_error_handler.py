"""
ErrorHandler 單元測試

測試目標：
- D9: AuthManager 單例化（延遲初始化）
- D11: DAO 層使用（log_error 方法）
- ErrorType 枚舉與分類
- 重試策略與格式降級
"""

import pytest
import sys
import os
from unittest.mock import MagicMock, patch, call

# 添加 src 到路徑 (從 tests/core/block6_7_8/ 往上 3 層到專案根目錄)
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "..", "src"))

from modules.downloader.error_handler import ErrorHandler, ErrorType


# ============================================================================
# D9: AuthManager 單例化測試
# ============================================================================
class TestD9AuthManagerSingleton:
    """D9 修復驗證：AuthManager 單例化（延遲初始化）"""

    def test_auth_manager_not_initialized_on_construction(self, mock_db, sample_config):
        """測試：初始化時不應建立 AuthManager"""
        handler = ErrorHandler(sample_config, mock_db)

        # 應該為 None（延遲初始化）
        assert handler._auth_manager is None

    def test_auth_manager_lazy_initialization(self, mock_db, sample_config):
        """測試：只有處理 AUTH 錯誤時才初始化 AuthManager"""
        handler = ErrorHandler(sample_config, mock_db)

        # 處理網路錯誤時不應初始化
        with patch.object(handler, "_log_error"):
            with patch("time.sleep"):
                handler.handle_error(
                    "VID001", "network connection error", retry_count=0
                )

        assert handler._auth_manager is None

    def test_auth_manager_initialized_on_age_restricted_error(
        self, mock_db, sample_config
    ):
        """測試：處理年齡限制錯誤時初始化 AuthManager"""
        handler = ErrorHandler(sample_config, mock_db)

        with patch.object(handler, "_log_error"):
            # Patch AuthManager 在 auth.manager 模組
            with patch(
                "modules.downloader.auth.manager.AuthManager"
            ) as MockAuthManager:
                mock_auth = MagicMock()
                mock_auth.should_retry_with_auth.return_value = False
                mock_auth.get_max_auth_retries.return_value = 3
                MockAuthManager.return_value = mock_auth

                handler.handle_error("VID001", "sign in to confirm age", retry_count=0)

                # 應該建立 AuthManager
                MockAuthManager.assert_called_once_with(sample_config)

    def test_auth_manager_singleton_on_multiple_auth_errors(
        self, mock_db, sample_config
    ):
        """測試：多次 AUTH 錯誤只建立一個 AuthManager"""
        handler = ErrorHandler(sample_config, mock_db)

        with patch.object(handler, "_log_error"):
            with patch(
                "modules.downloader.auth.manager.AuthManager"
            ) as MockAuthManager:
                mock_auth = MagicMock()
                mock_auth.should_retry_with_auth.return_value = False
                mock_auth.get_max_auth_retries.return_value = 3
                MockAuthManager.return_value = mock_auth

                # 多次處理 AUTH 錯誤
                handler.handle_error("VID001", "sign in to confirm age", retry_count=0)
                handler.handle_error(
                    "VID002", "sign in to confirm you're not a bot", retry_count=0
                )

                # 只應建立一次
                assert MockAuthManager.call_count == 1

    def test_auth_manager_initialized_on_bot_check_error(self, mock_db, sample_config):
        """測試：處理 BOT_CHECK 錯誤時初始化 AuthManager"""
        handler = ErrorHandler(sample_config, mock_db)

        with patch.object(handler, "_log_error"):
            with patch(
                "modules.downloader.auth.manager.AuthManager"
            ) as MockAuthManager:
                mock_auth = MagicMock()
                mock_auth.should_retry_with_auth.return_value = False
                mock_auth.get_max_auth_retries.return_value = 3
                MockAuthManager.return_value = mock_auth

                handler.handle_error(
                    "VID001", "Sign in to confirm you're not a bot", retry_count=0
                )

                MockAuthManager.assert_called_once()


# ============================================================================
# D11: DAO 層使用測試
# ============================================================================
class TestD11DAOUsage:
    """D11 修復驗證：使用 DAO 層 log_error"""

    def test_queue_repo_initialized(self, mock_db, sample_config):
        """測試：初始化時建立 QueueRepository"""
        handler = ErrorHandler(sample_config, mock_db)

        assert handler._queue_repo is not None

    def test_log_error_uses_dao(self, mock_db, sample_config):
        """測試：_log_error 使用 DAO 層"""
        handler = ErrorHandler(sample_config, mock_db)

        # Mock DAO 方法
        with patch.object(handler._queue_repo, "log_error") as mock_log:
            mock_log.return_value = True

            handler._log_error("VID001", "test error", "network")

            mock_log.assert_called_once_with("VID001", "network", "test error")

    def test_log_error_called_during_handle_error(self, mock_db, sample_config):
        """測試：handle_error 會調用 _log_error"""
        handler = ErrorHandler(sample_config, mock_db)

        with patch.object(handler._queue_repo, "log_error") as mock_log:
            mock_log.return_value = True

            with patch("time.sleep"):
                handler.handle_error("VID001", "network error", retry_count=0)

            # 應該調用 log_error
            mock_log.assert_called_once()
            args = mock_log.call_args[0]
            assert args[0] == "VID001"
            assert args[1] == "network"

    def test_log_error_handles_exception(self, mock_db, sample_config):
        """測試：log_error 異常不會中斷流程"""
        handler = ErrorHandler(sample_config, mock_db)

        # Mock DAO 拋出異常
        with patch.object(
            handler._queue_repo, "log_error", side_effect=Exception("DB error")
        ):
            with patch("time.sleep"):
                # 不應拋出異常
                result = handler.handle_error("VID001", "network error", retry_count=0)

            # 應該返回正常結果
            assert result is not None


# ============================================================================
# 錯誤分類測試
# ============================================================================
class TestErrorClassification:
    """錯誤分類測試"""

    def test_classify_http_429_rate_limited(self, mock_db, sample_config):
        """測試：HTTP 429 分類為 RATE_LIMITED"""
        handler = ErrorHandler(sample_config, mock_db)

        assert (
            handler.classify_error("HTTP Error 429: Too Many Requests")
            == ErrorType.RATE_LIMITED
        )
        assert handler.classify_error("429") == ErrorType.RATE_LIMITED

    def test_classify_http_404_unavailable(self, mock_db, sample_config):
        """測試：HTTP 404 分類為 VIDEO_UNAVAILABLE"""
        handler = ErrorHandler(sample_config, mock_db)

        assert (
            handler.classify_error("HTTP Error 404: Not Found")
            == ErrorType.VIDEO_UNAVAILABLE
        )
        assert handler.classify_error("404: Not Found") == ErrorType.VIDEO_UNAVAILABLE

    def test_classify_http_403_age_restricted(self, mock_db, sample_config):
        """測試：HTTP 403 分類為 AGE_RESTRICTED"""
        handler = ErrorHandler(sample_config, mock_db)

        assert (
            handler.classify_error("HTTP Error 403: Forbidden")
            == ErrorType.AGE_RESTRICTED
        )

    def test_classify_bot_check(self, mock_db, sample_config):
        """測試：BOT_CHECK 錯誤分類"""
        handler = ErrorHandler(sample_config, mock_db)

        assert (
            handler.classify_error("Sign in to confirm you're not a bot")
            == ErrorType.BOT_CHECK
        )
        assert handler.classify_error("Confirm you're not a bot") == ErrorType.BOT_CHECK

    def test_classify_membership(self, mock_db, sample_config):
        """測試：MEMBERSHIP 錯誤分類"""
        handler = ErrorHandler(sample_config, mock_db)

        assert (
            handler.classify_error("Join this channel to get access")
            == ErrorType.MEMBERSHIP
        )
        assert handler.classify_error("members-only content") == ErrorType.MEMBERSHIP

    def test_classify_copyright(self, mock_db, sample_config):
        """測試：COPYRIGHT 錯誤分類"""
        handler = ErrorHandler(sample_config, mock_db)

        assert (
            handler.classify_error("blocked it in your country on copyright grounds")
            == ErrorType.COPYRIGHT
        )
        assert handler.classify_error("due to a copyright claim") == ErrorType.COPYRIGHT

    def test_classify_premieres(self, mock_db, sample_config):
        """測試：PREMIERES 錯誤分類"""
        handler = ErrorHandler(sample_config, mock_db)

        assert handler.classify_error("Premieres in 3 hours") == ErrorType.PREMIERES
        assert (
            handler.classify_error("Premiere will begin shortly") == ErrorType.PREMIERES
        )

    def test_classify_private(self, mock_db, sample_config):
        """測試：PRIVATE 錯誤分類"""
        handler = ErrorHandler(sample_config, mock_db)

        assert handler.classify_error("Video is private") == ErrorType.PRIVATE
        assert handler.classify_error("This video is private") == ErrorType.PRIVATE

    def test_classify_network(self, mock_db, sample_config):
        """測試：NETWORK 錯誤分類"""
        handler = ErrorHandler(sample_config, mock_db)

        assert handler.classify_error("network connection error") == ErrorType.NETWORK
        assert handler.classify_error("Unable to connect") == ErrorType.NETWORK
        assert handler.classify_error("SSL: wrong_version_number") == ErrorType.NETWORK

    def test_classify_timeout(self, mock_db, sample_config):
        """測試：TIMEOUT 錯誤分類"""
        handler = ErrorHandler(sample_config, mock_db)

        # "Connection timed out" 會先匹配 "connection"（網路），這是預期行為
        # 直接的 timeout 錯誤才會被分類為 TIMEOUT
        assert handler.classify_error("Request timeout") == ErrorType.TIMEOUT
        assert handler.classify_error("Operation timed out") == ErrorType.TIMEOUT

    def test_classify_format(self, mock_db, sample_config):
        """測試：FORMAT 錯誤分類"""
        handler = ErrorHandler(sample_config, mock_db)

        assert (
            handler.classify_error("Requested format is not available")
            == ErrorType.FORMAT
        )
        assert handler.classify_error("No video formats found") == ErrorType.FORMAT

    def test_classify_permission(self, mock_db, sample_config):
        """測試：PERMISSION 錯誤分類"""
        handler = ErrorHandler(sample_config, mock_db)

        assert (
            handler.classify_error("WinError 5: Access denied") == ErrorType.PERMISSION
        )
        assert (
            handler.classify_error("WinError 32: file is locked")
            == ErrorType.PERMISSION
        )

    def test_classify_disk_space(self, mock_db, sample_config):
        """測試：DISK_SPACE 錯誤分類"""
        handler = ErrorHandler(sample_config, mock_db)

        assert handler.classify_error("No space left on disk") == ErrorType.DISK_SPACE

    def test_classify_unknown(self, mock_db, sample_config):
        """測試：UNKNOWN 錯誤分類"""
        handler = ErrorHandler(sample_config, mock_db)

        # 使用不包含任何關鍵字的錯誤訊息
        assert handler.classify_error("xyz123 unexpected failure") == ErrorType.UNKNOWN


# ============================================================================
# 重試策略測試
# ============================================================================
class TestRetryStrategy:
    """重試策略測試"""

    def test_network_error_should_retry(self, mock_db, sample_config):
        """測試：網路錯誤應重試"""
        handler = ErrorHandler(sample_config, mock_db)

        with patch.object(handler, "_log_error"):
            with patch("time.sleep"):
                result = handler.handle_error("VID001", "network error", retry_count=0)

        assert result["should_retry"] is True
        assert result["error_type"] == "network"
        assert result["retry_count"] == 1

    def test_network_error_max_retries(self, mock_db, sample_config):
        """測試：網路錯誤達到最大重試"""
        handler = ErrorHandler(sample_config, mock_db)

        with patch.object(handler, "_log_error"):
            result = handler.handle_error("VID001", "network error", retry_count=5)

        assert result["should_retry"] is False
        assert result["reason"] == "max_retries_exceeded"

    def test_rate_limited_should_retry(self, mock_db, sample_config):
        """測試：限流錯誤應重試"""
        handler = ErrorHandler(sample_config, mock_db)

        with patch.object(handler, "_log_error"):
            with patch("time.sleep"):
                result = handler.handle_error("VID001", "HTTP Error 429", retry_count=0)

        assert result["should_retry"] is True
        assert result["error_type"] == "rate_limited"
        assert result["rate_limited"] is True

    def test_permanent_failure_no_retry(self, mock_db, sample_config):
        """測試：永久失敗不重試"""
        handler = ErrorHandler(sample_config, mock_db)

        with patch.object(handler, "_log_error"):
            # 私人影片
            result = handler.handle_error("VID001", "Video is private", retry_count=0)
            assert result["should_retry"] is False
            assert result["reason"] == "permanent_failure"

            # 會員專屬
            result = handler.handle_error(
                "VID002", "members-only content", retry_count=0
            )
            assert result["should_retry"] is False

            # 版權下架
            result = handler.handle_error(
                "VID003", "due to a copyright claim", retry_count=0
            )
            assert result["should_retry"] is False

    def test_disk_space_critical_error(self, mock_db, sample_config):
        """測試：磁碟空間錯誤是 critical"""
        handler = ErrorHandler(sample_config, mock_db)

        with patch.object(handler, "_log_error"):
            result = handler.handle_error("VID001", "No space on disk", retry_count=0)

        assert result["should_retry"] is False
        assert result["critical"] is True

    def test_network_error_callback(self, mock_db, sample_config):
        """測試：網路錯誤觸發回調"""
        callback = MagicMock()
        handler = ErrorHandler(sample_config, mock_db, on_network_error=callback)

        with patch.object(handler, "_log_error"):
            with patch("time.sleep"):
                handler.handle_error("VID001", "network error", retry_count=0)

        callback.assert_called_once_with("network")


# ============================================================================
# 格式降級測試
# ============================================================================
class TestFormatDowngrade:
    """格式降級測試"""

    def test_format_error_triggers_downgrade(self, mock_db, sample_config):
        """測試：格式錯誤觸發降級"""
        handler = ErrorHandler(sample_config, mock_db)

        task = {"ytdlp_options": {"format": "bv*[ext=mp4]+ba[ext=m4a]/bv*+ba/b"}}

        with patch.object(handler, "_log_error"):
            result = handler.handle_error(
                "VID001", "Requested format is not available", retry_count=0, task=task
            )

        assert result["should_retry"] is True
        assert result["downgrade_format"] is True

    def test_downgrade_format_sequence(self, mock_db, sample_config):
        """測試：格式降級順序"""
        handler = ErrorHandler(sample_config, mock_db)

        task = {
            "ytdlp_options": {
                "format": "bv*[ext=mp4]+ba[ext=m4a]/bv*+ba/b"  # Level 0
            }
        }

        new_task = handler.downgrade_format(task)
        assert new_task["ytdlp_options"]["format"] == "bv*+ba/b"  # Level 1

        new_task = handler.downgrade_format(new_task)
        assert (
            new_task["ytdlp_options"]["format"]
            == "bv*[height<=1080]+ba/b[height<=1080]"
        )  # Level 2

    def test_downgrade_at_lowest_format(self, mock_db, sample_config):
        """測試：已達最低格式時不再降級"""
        handler = ErrorHandler(sample_config, mock_db)

        task = {
            "ytdlp_options": {
                "format": "worst"  # Level 7（最低）
            }
        }

        with patch.object(handler, "_log_error"):
            result = handler.handle_error(
                "VID001", "Requested format is not available", retry_count=0, task=task
            )

        assert result["should_retry"] is False
        assert result["reason"] == "max_format_downgrade_reached"

    def test_get_format_level(self, mock_db, sample_config):
        """測試：獲取格式級別"""
        handler = ErrorHandler(sample_config, mock_db)

        assert handler._get_format_level("bv*[ext=mp4]+ba[ext=m4a]/bv*+ba/b") == 0
        assert handler._get_format_level("bv*+ba/b") == 1
        assert handler._get_format_level("best") == 6
        assert handler._get_format_level("worst") == 7
        assert handler._get_format_level("unknown_format") == -1


# ============================================================================
# 配置測試
# ============================================================================
class TestConfiguration:
    """配置測試"""

    def test_default_retry_config(self, mock_db, sample_config):
        """測試：預設重試配置"""
        handler = ErrorHandler(sample_config, mock_db)

        assert handler.max_retries == 3  # from sample_config
        assert len(handler.retry_delays) == 5

    def test_rate_limit_config(self, mock_db, sample_config):
        """測試：限流配置"""
        handler = ErrorHandler(sample_config, mock_db)

        assert handler.rate_limit_base_delay == 60
        assert handler.rate_limit_max_delay == 600
        assert handler.rate_limit_max_retries == 5

    def test_custom_config(self, mock_db):
        """測試：自定義配置"""
        custom_config = {
            "download": {
                "retries": 10,
                "rate_control": {
                    "rate_limit_base_delay": 30,
                    "rate_limit_max_delay": 300,
                    "rate_limit_max_retries": 3,
                },
            }
        }

        handler = ErrorHandler(custom_config, mock_db)

        assert handler.max_retries == 10
        assert handler.rate_limit_base_delay == 30
        assert handler.rate_limit_max_delay == 300
        assert handler.rate_limit_max_retries == 3

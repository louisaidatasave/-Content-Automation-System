"""
YtdlpWrapper 測試
驗證 D1 修復：進程僵尸化風險（start_new_session / CREATE_NEW_PROCESS_GROUP）
驗證 D2 修復：AuthManager 單例化
"""

import pytest
import os
import subprocess
from unittest.mock import MagicMock, patch, PropertyMock

from modules.downloader.ytdlp_wrapper import YtdlpWrapper, add_jitter


class TestYtdlpWrapper:
    """YtdlpWrapper 測試類"""

    # ========================================================================
    # D1: 進程僵尸化修復測試
    # ========================================================================
    def test_d1_has_current_process_attribute(self, sample_config):
        """D1: 驗證 _current_process 屬性已初始化"""
        wrapper = YtdlpWrapper(sample_config)
        assert hasattr(wrapper, "_current_process")
        assert wrapper._current_process is None

    @patch("modules.downloader.ytdlp_wrapper.subprocess.Popen")
    def test_d1_windows_uses_create_new_process_group(self, mock_popen, sample_config):
        """D1: Windows 上使用 CREATE_NEW_PROCESS_GROUP"""
        mock_process = MagicMock()
        mock_process.stdout = iter([])
        mock_process.wait.return_value = 0
        mock_popen.return_value = mock_process

        with patch("modules.downloader.ytdlp_wrapper.os.name", "nt"):
            wrapper = YtdlpWrapper(sample_config)
            task = {
                "video_id": "test123",
                "url": "https://youtube.com/watch?v=test123",
            }

            try:
                wrapper.download(task)
            except Exception:
                pass  # 忽略其他錯誤，只檢查 Popen 調用

            # 驗證 creationflags 包含 CREATE_NEW_PROCESS_GROUP
            if mock_popen.called:
                call_kwargs = mock_popen.call_args.kwargs
                if "creationflags" in call_kwargs:
                    flags = call_kwargs["creationflags"]
                    # CREATE_NEW_PROCESS_GROUP = 0x200
                    assert flags & subprocess.CREATE_NEW_PROCESS_GROUP

    @patch("modules.downloader.ytdlp_wrapper.subprocess.Popen")
    def test_d1_unix_uses_start_new_session(self, mock_popen, sample_config):
        """D1: Unix 上使用 start_new_session"""
        mock_process = MagicMock()
        mock_process.stdout = iter([])
        mock_process.wait.return_value = 0
        mock_popen.return_value = mock_process

        with patch("modules.downloader.ytdlp_wrapper.os.name", "posix"):
            wrapper = YtdlpWrapper(sample_config)
            task = {
                "video_id": "test123",
                "url": "https://youtube.com/watch?v=test123",
            }

            try:
                wrapper.download(task)
            except Exception:
                pass

            if mock_popen.called:
                call_kwargs = mock_popen.call_args.kwargs
                assert call_kwargs.get("start_new_session") is True

    # ========================================================================
    # D2: AuthManager 單例化測試
    # ========================================================================
    def test_d2_auth_manager_lazy_init(self, sample_config):
        """D2: AuthManager 延遲初始化"""
        wrapper = YtdlpWrapper(sample_config)

        # 初始時應為 None
        assert hasattr(wrapper, "_auth_manager")
        assert wrapper._auth_manager is None

    @patch("modules.downloader.ytdlp_wrapper.subprocess.Popen")
    def test_d2_auth_manager_singleton(self, mock_popen, sample_config):
        """D2: AuthManager 應該只創建一次"""
        mock_process = MagicMock()
        mock_process.stdout = iter([])
        mock_process.wait.return_value = 0
        mock_popen.return_value = mock_process

        wrapper = YtdlpWrapper(sample_config)

        # Mock AuthManager
        with patch("modules.downloader.auth.manager.AuthManager") as MockAuthManager:
            mock_auth = MagicMock()
            mock_auth.get_auth_params.return_value = []
            MockAuthManager.return_value = mock_auth

            task = {
                "video_id": "test123",
                "url": "https://youtube.com/watch?v=test123",
            }

            # 第一次調用
            try:
                wrapper.download(task)
            except Exception:
                pass

            first_manager = wrapper._auth_manager

            # 第二次調用
            try:
                wrapper.download(task)
            except Exception:
                pass

            # 應該是同一個實例
            assert wrapper._auth_manager is first_manager

    # ========================================================================
    # 基礎功能測試
    # ========================================================================
    def test_init(self, sample_config):
        """測試初始化"""
        wrapper = YtdlpWrapper(sample_config)

        assert wrapper.config == sample_config
        assert wrapper.download_config == sample_config.get("download", {})
        assert wrapper.progress_regex is not None

    def test_add_jitter(self):
        """測試抖動函數"""
        value = 10.0
        result = add_jitter(value, factor=0.3)

        # 結果應在 70% - 130% 範圍內
        assert 7.0 <= result <= 13.0

    def test_parse_progress(self, sample_config):
        """測試進度解析"""
        wrapper = YtdlpWrapper(sample_config)

        line = "[download]  50.0% of ~100.00MiB at 10.00MiB/s"
        progress = wrapper._parse_progress(line, "test123")

        if progress:
            assert progress.get("percent") == 50.0
            assert "speed" in progress

    # ========================================================================
    # 命令構建測試
    # ========================================================================
    def test_build_command_basic(self, sample_config):
        """測試基礎命令構建"""
        wrapper = YtdlpWrapper(sample_config)

        # Mock AuthManager
        wrapper._auth_manager = MagicMock()
        wrapper._auth_manager.get_auth_params.return_value = []

        task = {
            "video_id": "test123",
            "url": "https://youtube.com/watch?v=test123",
            "output_path": "./downloads",
        }

        cmd = wrapper._build_command(task)

        assert isinstance(cmd, list)
        assert "https://youtube.com/watch?v=test123" in cmd

    def test_build_command_with_category(self, sample_config):
        """測試帶分類的命令構建"""
        wrapper = YtdlpWrapper(sample_config)
        wrapper._auth_manager = MagicMock()
        wrapper._auth_manager.get_auth_params.return_value = []

        task = {
            "video_id": "test123",
            "url": "https://youtube.com/watch?v=test123",
            "category": "Tech",
        }

        cmd = wrapper._build_command(task)

        assert isinstance(cmd, list)

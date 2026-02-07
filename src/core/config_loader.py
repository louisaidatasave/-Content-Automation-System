"""
[SPEC 01] Config Loader - 配置載入與驗證
負責載入和合併多層級 YAML 配置文件
"""

import yaml
from pathlib import Path
from typing import Dict, Any, Optional
import logging
import tempfile
import shutil
# [V2.1] 移除 re import - 不再需要解析 channels_vX.yaml 版本號

logger = logging.getLogger(__name__)


class ConfigLoader:
    """配置載入器 - 支援多層級配置合併"""

    def __init__(self, config_dir: str = "config"):
        """
        初始化配置載入器

        Args:
            config_dir: 配置文件目錄路徑
        """
        self.config_dir = Path(config_dir)
        self.config: Dict[str, Any] = {}

    def load_all(self) -> Dict[str, Any]:
        """
        載入所有配置文件並合併

        Returns:
            合併後的完整配置字典
        """
        logger.info("[Config] Loading config files...")

        # 載入順序：config.yaml -> network.yaml -> channels_vX.yaml -> rules.yaml -> presets.yaml -> auto_categorize.yaml
        config_files = [
            "config.yaml",
            "network.yaml",
            "node_sources.yaml",
            "rules.yaml",
            "presets.yaml",
            "auto_categorize.yaml",  # [2.4.1] 自動分類配置
        ]

        for filename in config_files:
            file_path = self.config_dir / filename
            if file_path.exists():
                self._load_file(file_path)
            else:
                logger.warning(f"[Config] Config file not found | file={filename}")

        # [V2.1] channels 已遷移至 DB，不再載入 YAML
        # 詳見: .docs/技術文件/20260123/02.1_Thread Manager + Health Checks _FIX_V2.md

        logger.info("[Config] ✓ Config loading completed")
        return self.config

    def _load_file(self, file_path: Path) -> None:
        """
        載入單個 YAML 文件

        Args:
            file_path: 文件路徑
        """
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f)
                if data:
                    self._merge_config(data)
                    logger.info(f"[Config] ✓ Loaded | file={file_path.name}")
        except Exception as e:
            logger.error(f"[Config] ✗ Load failed | file={file_path.name} error={e}")
            raise

    # [V2.1] _load_latest_channels() 已刪除 - channels 資料現從 DB 載入

    def _merge_config(self, new_config: Dict[str, Any]) -> None:
        """
        深度合併配置字典

        Args:
            new_config: 新配置數據
        """
        self._deep_merge(self.config, new_config)

    def _deep_merge(self, base: Dict, update: Dict) -> None:
        """
        遞迴深度合併字典

        Args:
            base: 基礎字典
            update: 更新字典
        """
        for key, value in update.items():
            if key in base and isinstance(base[key], dict) and isinstance(value, dict):
                self._deep_merge(base[key], value)
            else:
                base[key] = value

    def get(self, key_path: str, default: Any = None) -> Any:
        """
        使用點號路徑獲取配置值

        Args:
            key_path: 配置路徑，例如 "system.name"
            default: 默認值

        Returns:
            配置值
        """
        keys = key_path.split(".")
        value = self.config

        for key in keys:
            if isinstance(value, dict) and key in value:
                value = value[key]
            else:
                return default

        return value

    def validate(self) -> bool:
        """
        驗證配置完整性

        Returns:
            驗證是否通過
        """
        logger.info("[Config] Validating config...")

        # 1. 檢查必填欄位
        if not self._validate_required_fields():
            return False

        # 2. 檢查資料類型
        if not self._validate_data_types():
            return False

        # 3. 檢查路徑存在性
        if not self._validate_paths():
            return False

        # 4. 檢查數值範圍
        if not self._validate_ranges():
            return False

        logger.info("[Config] ✓ Config validation passed")
        return True

    def _validate_required_fields(self) -> bool:
        """驗證必填欄位"""
        required_keys = [
            "system.name",
            "system.version",
            "system.mode",
            "database.path",
            "download.output_path",
            "download.temp_path",
            "download.max_concurrent",
            "logging.level",
            "logging.path",
            # [V2.2] subscription 相關必填
            "subscription.token_file",
            "subscription.credentials_file",
            # [V2.2] paths 相關必填（外部工具）
            "paths.ytdlp",
            "paths.ffmpeg",
        ]

        for key_path in required_keys:
            if self.get(key_path) is None:
                logger.error(f"[Config] ✗ Missing required config | key={key_path}")
                return False

        logger.debug("[Config] Required fields check passed")
        return True

    def _validate_data_types(self) -> bool:
        """驗證資料類型"""
        type_checks = {
            "system.name": str,
            "system.version": str,
            "system.mode": str,
            "database.path": str,
            "database.wal_mode": bool,
            "download.max_concurrent": int,
            "download.retries": int,
            "logging.level": str,
            "scheduler.vip_check_interval": (int, float),
            # [V2.2] subscription 相關類型
            "subscription.enabled": bool,
            "subscription.token_file": str,
            "subscription.credentials_file": str,
            # [V2.2] network 相關類型
            "network.enabled": bool,
            "network.proxy_port": int,
            "network.socks_port": int,
            "network.api_port": int,
            # [V2.2] paths 相關類型
            "paths.ytdlp": str,
            "paths.ffmpeg": str,
            "paths.ffprobe": str,
        }

        for key_path, expected_type in type_checks.items():
            value = self.get(key_path)
            if value is not None and not isinstance(value, expected_type):
                logger.error(
                    f"[Config] ✗ Type error | key={key_path} "
                    f"expected={expected_type} actual={type(value)}"
                )
                return False

        logger.debug("[Config] Data type check passed")
        return True

    def _validate_paths(self) -> bool:
        """驗證路徑存在性（創建不存在的目錄）"""
        path_keys = [
            "download.output_path",
            "download.temp_path",
            "logging.path",
        ]

        for key_path in path_keys:
            path_str = self.get(key_path)
            if path_str:
                path = Path(path_str)
                try:
                    # 如果是目錄路徑，確保目錄存在
                    if not path.suffix:  # 沒有副檔名，視為目錄
                        path.mkdir(parents=True, exist_ok=True)
                        logger.debug(
                            f"[Config] Ensuring directory exists | path={path}"
                        )
                    else:
                        # 如果是文件路徑，確保父目錄存在
                        path.parent.mkdir(parents=True, exist_ok=True)
                        logger.debug(
                            f"[Config] Ensuring parent directory exists | path={path.parent}"
                        )
                except Exception as e:
                    logger.error(
                        f"[Config] ✗ Cannot create path | path={path} error={e}"
                    )
                    return False

        # [V2.2] 驗證外部工具路徑（必須存在的可執行檔）
        executable_keys = [
            "paths.ytdlp",
            "paths.ffmpeg",
        ]

        for key_path in executable_keys:
            path_str = self.get(key_path)
            if path_str:
                path = Path(path_str)
                if not path.exists():
                    logger.warning(
                        f"[Config] ⚠ Executable not found | key={key_path} path={path}"
                    )
                    # 不直接 return False，只警告（允許稍後安裝）
                else:
                    logger.debug(f"[Config] ✓ Executable found | path={path}")

        logger.debug("[Config] Path check passed")
        return True

    def _validate_ranges(self) -> bool:
        """驗證數值範圍"""
        range_checks = {
            "download.max_concurrent": (1, 20),
            "download.retries": (0, 10),
            "scheduler.vip_check_interval": (1, 3600),
            "scheduler.health_check_interval": (10, 600),
            # [V2.2] network port 範圍
            "network.proxy_port": (1, 65535),
            "network.socks_port": (1, 65535),
            "network.api_port": (1, 65535),
        }

        for key_path, (min_val, max_val) in range_checks.items():
            value = self.get(key_path)
            if value is not None:
                if not (min_val <= value <= max_val):
                    logger.error(
                        f"[Config] ✗ Value out of range | key={key_path} "
                        f"value={value} range={min_val}-{max_val}"
                    )
                    return False

        logger.debug("[Config] Value range check passed")
        return True

    def reload(self) -> Dict[str, Any]:
        """
        重新載入配置

        Returns:
            新的配置字典
        """
        logger.info("[Config] Reloading config...")
        self.config = {}
        return self.load_all()

    def save_config(self, filename: str, data: Dict[str, Any]) -> bool:
        """
        原子性寫入配置文件

        Args:
            filename: 配置文件名
            data: 配置數據

        Returns:
            是否成功
        """
        file_path = self.config_dir / filename

        try:
            # 1. 寫入臨時文件
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                suffix=".tmp",
                dir=self.config_dir,
                delete=False,
            ) as tmp_file:
                yaml.safe_dump(
                    data,
                    tmp_file,
                    allow_unicode=True,
                    default_flow_style=False,
                    sort_keys=False,
                )
                tmp_path = Path(tmp_file.name)

            # 2. 原子性重命名
            shutil.move(str(tmp_path), str(file_path))

            logger.info(f"[Config] ✓ Config saved | file={filename}")
            return True

        except Exception as e:
            logger.error(f"[Config] ✗ Save failed | file={filename} error={e}")
            # 清理臨時文件
            if "tmp_path" in locals() and tmp_path.exists():
                tmp_path.unlink()
            return False

    # ==========================================================================
    # [V2.1] 以下方法已刪除 - channels 資料已遷移至 DB
    #
    # 已刪除的方法:
    # - get_latest_channels_version()
    # - create_new_channels_version()
    # - merge_channel_config()
    # - get_channel_config()
    # - get_enabled_channels()
    #
    # 詳見: .docs/技術文件/20260123/02.1_Thread Manager + Health Checks _FIX_V2.md
    # ==========================================================================

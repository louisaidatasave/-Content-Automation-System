"""
[SPEC 01] Health Check - 系統健康檢查
負責檢查系統依賴和資源狀態
"""

import logging
import subprocess
import shutil
from pathlib import Path
from typing import Dict, Any, Optional

logger = logging.getLogger(__name__)


class HealthChecker:
    """系統健康檢查器"""

    def __init__(self, config: Dict[str, Any]):
        """
        初始化健康檢查器

        Args:
            config: 配置字典
        """
        self.config = config
        self.download_path = Path(
            config.get("download", {}).get("output_path", "downloads")
        )
        self.min_disk_space_gb = config.get("system", {}).get("min_disk_space_gb", 10)

    def check_all(self) -> Dict[str, bool]:
        """
        執行所有健康檢查

        Returns:
            檢查結果字典
        """
        logger.info("[HealthCheck] Starting system health check...")

        results = {
            "ffmpeg": self.check_ffmpeg(),
            "disk_space": self.check_disk_space(),
        }

        # 記錄結果
        if all(results.values()):
            logger.info("[HealthCheck] ✓ All checks passed")
        else:
            failed = [k for k, v in results.items() if not v]
            logger.error(f"[HealthCheck] ✗ Checks failed | failed={', '.join(failed)}")

        return results

    def check_ffmpeg(self) -> bool:
        """
        檢查 FFmpeg 是否可用

        Returns:
            是否可用
        """
        try:
            # 從配置獲取 FFmpeg 路徑
            ffmpeg_path = self.config.get("paths", {}).get("ffmpeg", "ffmpeg")

            # 執行 ffmpeg -version
            result = subprocess.run(
                [ffmpeg_path, "-version"], capture_output=True, text=True, timeout=5
            )

            if result.returncode == 0:
                # 解析版本號
                version_line = result.stdout.split("\n")[0]
                logger.info(
                    f"[HealthCheck] ✓ FFmpeg available | version={version_line}"
                )
                return True
            else:
                logger.error("[HealthCheck] ✗ FFmpeg execution failed")
                return False

        except FileNotFoundError:
            logger.error("[HealthCheck] ✗ FFmpeg not installed")
            logger.error(
                "[HealthCheck]   Please install FFmpeg: https://ffmpeg.org/download.html"
            )
            return False

        except subprocess.TimeoutExpired:
            logger.error("[HealthCheck] ✗ FFmpeg check timeout")
            return False

        except Exception as e:
            logger.error(f"[HealthCheck] ✗ FFmpeg check failed | error={e}")
            return False

    def check_disk_space(self) -> bool:
        """
        檢查磁碟空間是否充足

        Returns:
            是否充足
        """
        try:
            # 確保下載目錄存在
            self.download_path.mkdir(parents=True, exist_ok=True)

            # 獲取磁碟使用情況
            usage = shutil.disk_usage(self.download_path)

            # 計算可用空間（GB）
            free_gb = usage.free / (1024**3)
            total_gb = usage.total / (1024**3)
            used_percent = (usage.used / usage.total) * 100

            logger.info(
                f"[HealthCheck] Disk space | free={free_gb:.2f}GB total={total_gb:.2f}GB used={used_percent:.1f}%"
            )

            # 檢查是否低於最小要求
            if free_gb < self.min_disk_space_gb:
                logger.error(
                    f"[HealthCheck] ✗ Insufficient disk space | free={free_gb:.2f}GB min={self.min_disk_space_gb}GB"
                )
                logger.error(f"[HealthCheck]   Download path: {self.download_path}")
                return False

            logger.info(f"[HealthCheck] ✓ Disk space sufficient | free={free_gb:.2f}GB")
            return True

        except Exception as e:
            logger.error(f"[HealthCheck] ✗ Disk space check failed | error={e}")
            return False

    def get_disk_info(self) -> Dict[str, Any]:
        """
        獲取磁碟詳細資訊

        Returns:
            磁碟資訊字典
        """
        try:
            usage = shutil.disk_usage(self.download_path)

            return {
                "path": str(self.download_path),
                "total_gb": usage.total / (1024**3),
                "used_gb": usage.used / (1024**3),
                "free_gb": usage.free / (1024**3),
                "used_percent": (usage.used / usage.total) * 100,
            }
        except Exception as e:
            logger.error(f"[HealthCheck] ✗ Failed to get disk info | error={e}")
            return {}

    def get_ffmpeg_version(self) -> Optional[str]:
        """
        獲取 FFmpeg 版本

        Returns:
            版本字串或 None
        """
        try:
            # [V2.1] 使用配置的 ffmpeg 路徑，與 check_ffmpeg() 保持一致
            ffmpeg_path = self.config.get("paths", {}).get("ffmpeg", "ffmpeg")
            result = subprocess.run(
                [ffmpeg_path, "-version"], capture_output=True, text=True, timeout=5
            )

            if result.returncode == 0:
                # 提取版本號
                version_line = result.stdout.split("\n")[0]
                return version_line

            return None

        except Exception:
            return None

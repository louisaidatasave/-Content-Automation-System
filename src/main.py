"""
[SPEC 03] System Init - Main Entry Point
Responsible for system initialization and startup

重構日期: 2026-01-24
結構: 內部區塊化設計，保持單一編排器角色
"""

import sys
import argparse
import logging
import threading
import time
from pathlib import Path
from typing import Dict, Any, Optional, Tuple, Callable

from core import ConfigLoader, Database, setup_logger, EventBus, HealthChecker
from core.event_bus import EventType
from core.thread_manager import SystemThreads
from core.scheduled_checks import ScheduledHealthChecks


# ============================================================
# SECTION 1: CLI Arguments
# ============================================================


def parse_arguments():
    """Parse command line arguments"""
    parser = argparse.ArgumentParser(
        description="YTAUTO V2 - YouTube Automated Download Management System"
    )

    parser.add_argument(
        "--mode", choices=["AUTO", "VIP", "HYBRID", "ONCE"], help="Execution mode"
    )

    parser.add_argument("--config-dir", default="config", help="Config file directory")

    parser.add_argument(
        "--log-level",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        default="INFO",
        help="Log level",
    )

    parser.add_argument(
        "--init-db", action="store_true", help="Initialize database only and exit"
    )

    parser.add_argument(
        "--init-network",
        action="store_true",
        help="Initialize network service only and exit",
    )

    parser.add_argument(
        "--cleanup",
        action="store_true",
        help="Cleanup residual mihomo processes and exit",
    )

    parser.add_argument(
        "--headless",
        action="store_true",
        help="Run in headless mode (no UI, console output only)",
    )

    return parser.parse_args()


# ============================================================
# SECTION 2: System Initialization (Block 0-1)
# ============================================================


class SystemInitializer:
    """
    系統初始化器 - 負責 Block 0-1 的初始化

    職責:
    - 設置 Logger
    - 載入配置
    - 初始化資料庫
    - 初始化 EventBus
    - 初始化 ThreadManager
    - 初始化 ScheduledChecks
    """

    def __init__(self, args):
        self.args = args
        self.logger = None
        self.config = None
        self.db = None
        self.event_bus = None
        self.thread_manager = None
        self.scheduled_checks = None

    def initialize(
        self,
    ) -> Tuple[Dict, Database, EventBus, SystemThreads, ScheduledHealthChecks]:
        """
        執行完整的系統初始化

        Returns:
            tuple: (config, db, event_bus, thread_manager, scheduled_checks)
        """
        self._setup_logger()
        self._load_config()
        self._run_health_check()
        self._init_database()
        self._init_event_bus()
        self._init_thread_manager()
        self._init_scheduled_checks()
        self._publish_system_started()

        self.logger.info("[Main] System initialized")
        return (
            self.config,
            self.db,
            self.event_bus,
            self.thread_manager,
            self.scheduled_checks,
        )

    def _setup_logger(self) -> None:
        """設置日誌系統"""
        self.logger = setup_logger(level=self.args.log_level)
        self.logger.info("=" * 60)
        self.logger.info("YTAUTO V2 - YouTube Automated Download Management System")
        self.logger.info("=" * 60)

    def _load_config(self) -> None:
        """載入配置文件"""
        self.logger.info("[Main] Loading config...")
        config_loader = ConfigLoader(self.args.config_dir)
        self.config = config_loader.load_all()

        if not config_loader.validate():
            self.logger.error("[Main] Config validation failed")
            sys.exit(1)

    def _run_health_check(self) -> None:
        """執行系統健康檢查"""
        self.logger.info("[Main] Executing system health check...")
        health_checker = HealthChecker(self.config)
        health_results = health_checker.check_all()

        if not all(health_results.values()):
            self.logger.error("[Main] System health check failed, please fix and retry")
            sys.exit(1)

    def _init_database(self) -> None:
        """初始化資料庫"""
        self.logger.info("[Main] Initializing database...")
        db_path = self.config.get("database", {}).get("path", "data/ytauto.db")
        self.db = Database(db_path)
        self.db.initialize_schema()

    def _init_event_bus(self) -> None:
        """初始化事件總線"""
        self.logger.info("[Main] Initializing event bus...")
        self.event_bus = EventBus()

    def _init_thread_manager(self) -> None:
        """初始化線程管理器"""
        self.logger.info("[Main] Initializing thread manager...")
        self.thread_manager = SystemThreads(self.config)

    def _init_scheduled_checks(self) -> None:
        """初始化定時健康檢查（使用依賴注入）"""
        self.logger.info("[Main] Initializing periodic health check...")

        # 創建依賴注入的處理器（lazy import - 只在需要時才導入模組）
        api_key_checker = self._create_api_key_checker()
        cleanup_handler = self._create_cleanup_handler()
        recovery_handler = self._create_recovery_handler()

        self.scheduled_checks = ScheduledHealthChecks(
            config=self.config,
            database=self.db,
            api_key_checker=api_key_checker,
            cleanup_handler=cleanup_handler,
            recovery_handler=recovery_handler,
        )

    def _create_api_key_checker(self) -> Optional[Callable]:
        """創建 API Key 檢查器（Block 2 - subscription）"""
        try:
            from modules.subscription.api_key_manager import APIKeyManager

            _api_key_manager = APIKeyManager()
            checker = lambda: (
                _api_key_manager.has_keys(),
                _api_key_manager.get_current_key()
                if _api_key_manager.has_keys()
                else None,
            )
            self.logger.debug("[Main] ✓ API key checker injected")
            return checker
        except ImportError as e:
            self.logger.warning(f"[Main] ⚠ API key checker not available: {e}")
            return None

    def _create_cleanup_handler(self) -> Optional[Callable]:
        """創建清理處理器（Block 8 - reporter）"""
        try:
            from modules.reporter.cleaner import Cleaner

            _cleaner = Cleaner(self.config, self.db)
            self.logger.debug("[Main] ✓ Cleanup handler injected")
            return _cleaner.run_cleanup
        except ImportError as e:
            self.logger.warning(f"[Main] ⚠ Cleanup handler not available: {e}")
            return None

    def _create_recovery_handler(self) -> Optional[Callable]:
        """創建失敗重試處理器（Block 6+7+8 - scheduler/recovery）"""
        try:
            from modules.scheduler.recovery import RecoveryManager

            _recovery = RecoveryManager(self.config, self.db)
            self.logger.debug("[Main] ✓ Recovery handler injected")
            return _recovery.retry_failed_tasks
        except ImportError as e:
            self.logger.warning(f"[Main] ⚠ Recovery handler not available: {e}")
            return None

    def _publish_system_started(self) -> None:
        """發布系統啟動事件"""
        self.event_bus.publish(
            EventType.SYSTEM_STARTED,
            {
                "mode": self.args.mode
                or self.config.get("system", {}).get("mode", "AUTO"),
                "version": self.config.get("system", {}).get("version", "2.0.0"),
            },
        )


# ============================================================
# SECTION 3: Service Orchestration (Block 0.5 ~ 8)
# ============================================================


class ServiceOrchestrator:
    """
    服務編排器 - 負責啟動/停止所有區塊服務

    職責:
    - 按順序啟動 Block 0.5 ~ 8 的服務
    - 優雅關閉所有服務
    - 管理服務間的依賴關係
    """

    def __init__(
        self,
        config: Dict[str, Any],
        db: Database,
        event_bus: EventBus,
        thread_manager: SystemThreads,
        scheduled_checks: ScheduledHealthChecks,
    ):
        self.config = config
        self.db = db
        self.event_bus = event_bus
        self.thread_manager = thread_manager
        self.scheduled_checks = scheduled_checks
        self.services: Dict[str, Any] = {}
        self.logger = logging.getLogger(__name__)

    def start_all(self) -> Dict[str, Any]:
        """
        啟動所有服務 [0.5] ~ [8]

        Returns:
            服務字典 {name: service_instance}
        """
        # [BLOCK 1] Start thread manager
        self._start_thread_manager()

        # [BLOCK 1] Start scheduled health checks
        self._start_scheduled_checks()

        # [BLOCK 0.5] Network service
        self._start_network_service()

        # [BLOCK 2] Subscription sync service
        self._start_subscription_service()

        # [BLOCK 3] Watch folder service
        self._start_watcher_service()

        # [BLOCK 4+5] Indexing service
        self._start_indexing_service()

        # [BLOCK 6+7+8] Download service
        self._start_download_service()

        # 顯示啟動摘要
        self._log_startup_summary()

        return self.services

    def _start_thread_manager(self) -> None:
        """啟動線程管理器"""
        self.logger.info("[Main] Starting thread manager...")
        if not self.thread_manager.start_all():
            self.logger.error("[Main] Thread manager startup failed")
            raise RuntimeError("Thread manager startup failed")

    def _start_scheduled_checks(self) -> None:
        """啟動定時健康檢查"""
        self.logger.info("[Main] Starting scheduled health checks...")
        try:
            self.scheduled_checks.start()
            self.logger.info("[Main] ✓ Scheduled health checks started successfully")
        except Exception as e:
            self.logger.warning(f"[Main] ⚠ Scheduled health checks startup failed: {e}")
            self.logger.warning("[Main] Continuing without scheduled health checks...")

    def _start_network_service(self) -> None:
        """[BLOCK 0.5] 啟動網路服務"""
        if not self.config.get("network", {}).get("enabled", True):
            self.logger.info("[Main] [0.5] Network service is disabled")
            return

        self.logger.info(
            "[Main] [0.5] Starting network service in background thread..."
        )

        network_result_holder = {"network_service": None}

        network_thread = threading.Thread(
            target=self._start_network_service_async,
            args=(network_result_holder,),
            daemon=True,
            name="NetworkService",
        )
        network_thread.start()
        self.services["network_thread"] = network_thread

        # [2026-02-07] 移除等待邏輯：VPN 區塊獨立運作，不阻塞下載
        # 下載模塊會先用本地網路，VPN 準備好後自動切換
        self.logger.info(
            "[Main] [0.5] Network service running in background (non-blocking)"
        )

    def _start_network_service_async(self, result_holder: dict) -> None:
        """在背景線程中啟動網路服務"""
        try:
            from network.service import NetworkService

            self.logger.info(
                "[NetworkService-Thread] Initializing network service in background..."
            )

            # 檢查殘留的 mihomo 進程
            self._check_residual_mihomo()

            network_service = NetworkService(self.config)

            if network_service.start():
                self.logger.info(
                    "[NetworkService-Thread] ✓ Network service started successfully"
                )
                result_holder["network_service"] = network_service
            else:
                self.logger.warning(
                    "[NetworkService-Thread] ⚠ Network service startup failed"
                )
                result_holder["network_service"] = None

        except Exception as e:
            self.logger.error(
                f"[NetworkService-Thread] Network service error: {e}", exc_info=True
            )
            result_holder["network_service"] = None

    def _check_residual_mihomo(self) -> None:
        """檢查殘留的 mihomo 進程"""
        try:
            import psutil

            mihomo_count = sum(
                1
                for proc in psutil.process_iter(["name"])
                if proc.info["name"] in ["mihomo.exe", "mihomo"]
            )
            if mihomo_count > 1:
                self.logger.warning(
                    f"[NetworkService-Thread] Found {mihomo_count} mihomo processes, may have residuals"
                )
                self.logger.warning(
                    "[NetworkService-Thread] Recommend manual cleanup or use --cleanup parameter"
                )
        except Exception as e:
            self.logger.debug(f"[NetworkService-Thread] Process check failed: {e}")

    def _wait_for_network_service(self, result_holder: dict) -> None:
        """等待網路服務初始化完成"""
        wait_time = 0
        max_wait = 120

        while result_holder.get("network_service") is None and wait_time < max_wait:
            time.sleep(1)
            wait_time += 1
            if wait_time % 10 == 0:
                self.logger.info(
                    f"[Main] [0.5] Waiting for network service... ({wait_time}s/{max_wait}s)"
                )

        if result_holder.get("network_service"):
            self.services["network_service"] = result_holder["network_service"]
            self.logger.info("[Main] ✓ [0.5] Network service started and ready")
        else:
            self.logger.warning(
                "[Main] ⚠ [0.5] Network service not ready after timeout, download will work without node switching"
            )

        self.logger.info("[Main] ✓ [0.5] Network service thread started")

    def _start_subscription_service(self) -> None:
        """[BLOCK 2] 啟動訂閱同步服務"""
        if not self.config.get("subscription", {}).get("enabled", True):
            self.logger.info("[Main] [2] Subscription sync service is disabled")
            return

        self.logger.info("[Main] [2] Starting subscription sync service...")
        from modules.subscription.daemon import SubscriptionSyncService

        subscription_service = SubscriptionSyncService(self.config, self.db)
        subscription_service.start()
        self.services["subscription"] = subscription_service

        self.logger.info("[Main] ✓ [2] Subscription sync service started")

    def _start_watcher_service(self) -> None:
        """[BLOCK 3] 啟動監視資料夾服務"""
        if not self.config.get("watch_folder", {}).get("enabled", True):
            self.logger.info("[Main] [3] Watch folder service is disabled")
            return

        self.logger.info("[Main] [3] Starting watch folder service...")
        from modules.watcher.service import WatchFolderService

        watch_service = WatchFolderService(self.config, self.db)
        watch_service.start()
        self.services["watch_folder"] = watch_service

        self.logger.info("[Main] ✓ [3] Watch folder service started")

    def _start_indexing_service(self) -> None:
        """[BLOCK 4+5] 啟動索引服務"""
        if not self.config.get("indexer", {}).get("enabled", True):
            self.logger.info("[Main] [4+5] Indexing service is disabled")
            return

        self.logger.info("[Main] [4+5] Starting indexing service...")
        from modules.indexer.service import IndexingService
        from modules.subscription.youtube_api import YouTubeAPIClient

        # 創建 YouTube API 客戶端
        youtube_api = self._create_youtube_api_client()

        indexing_service = IndexingService(self.config, self.db, youtube_api)
        indexing_service.start()
        self.services["indexing"] = indexing_service

        self.logger.info("[Main] ✓ [4+5] Indexing service started")

    def _create_youtube_api_client(self):
        """創建 YouTube API 客戶端"""
        try:
            from modules.subscription.youtube_api import YouTubeAPIClient

            youtube_api = YouTubeAPIClient()
            if youtube_api.authenticate():
                self.logger.info("[Main] [4+5] YouTube API client initialized")
                return youtube_api
            else:
                self.logger.warning(
                    "[Main] [4+5] YouTube API authentication failed, will use RSS/yt-dlp only"
                )
                return None
        except Exception as e:
            self.logger.warning(f"[Main] [4+5] YouTube API client init failed: {e}")
            return None

    def _start_download_service(self) -> None:
        """[BLOCK 6+7+8] 啟動下載服務"""
        if not self.config.get("download", {}).get("enabled", True):
            self.logger.info("[Main] [6+7+8] Download service is disabled")
            return

        self.logger.info("[Main] [6+7+8] Starting download service...")
        from modules.downloader.service import DownloadService

        network_service = self.services.get("network_service")
        download_service = DownloadService(self.config, self.db, network_service)
        download_service.start()
        self.services["download"] = download_service

        if network_service:
            self.logger.info(
                "[Main] ✓ [6+7+8] Download service started (with network integration)"
            )
        else:
            self.logger.info(
                "[Main] ✓ [6+7+8] Download service started (without network integration)"
            )

    def _log_startup_summary(self) -> None:
        """顯示啟動摘要"""
        self.logger.info("=" * 60)
        self.logger.info("[Main] Services started:")
        self.logger.info(
            f"  [0.5] NetworkService: {'✓' if 'network_thread' in self.services else '✗'}"
        )
        self.logger.info(
            f"  [2] SubscriptionSync: {'✓' if 'subscription' in self.services else '✗'}"
        )
        self.logger.info(
            f"  [3] WatchFolder: {'✓' if 'watch_folder' in self.services else '✗'}"
        )
        self.logger.info(
            f"  [4+5] Indexing: {'✓' if 'indexing' in self.services else '✗'}"
        )
        self.logger.info(
            f"  [6+7+8] Download: {'✓' if 'download' in self.services else '✗'}"
        )
        self.logger.info("=" * 60)

    def shutdown_all(self) -> None:
        """優雅關閉所有服務"""
        self.logger.info("\n[Main] Received stop signal, shutting down...")
        self.event_bus.publish(EventType.SYSTEM_STOPPING, {})

        # [0.5] 切換到本地網路
        self._shutdown_network_service()

        # [1] Stop scheduled checks
        self._shutdown_scheduled_checks()

        # [2] Stop subscription sync service
        self._shutdown_service("subscription", "[2] Subscription sync service")

        # [3] Stop watch folder service
        self._shutdown_service("watch_folder", "[3] Watch folder service")

        # [4+5] Stop indexing service
        self._shutdown_service("indexing", "[4+5] Indexing service")

        # [6+7+8] Stop download service (Critical - 需要特殊處理)
        self._shutdown_download_service()

        # Shutdown thread manager
        self.thread_manager.shutdown_all()

        # Safe shutdown database
        self.db.safe_shutdown()

        self.logger.info("[Main] ✓ System shutdown completed")

    def _shutdown_network_service(self) -> None:
        """關閉網路服務"""
        if "network_service" not in self.services:
            return

        try:
            self.logger.info("[Main] [0.5] Switching to local network...")
            self.services["network_service"].switch_to_local()
            self.logger.info("[Main] ✓ [0.5] Switched to local network")
        except Exception as e:
            self.logger.warning(f"[Main] ⚠ [0.5] Network switch failed: {e}")

    def _shutdown_scheduled_checks(self) -> None:
        """關閉定時健康檢查"""
        try:
            self.scheduled_checks.stop()
            self.logger.info("[Main] ✓ [1] Scheduled health checks stopped")
        except Exception as e:
            self.logger.warning(f"[Main] ⚠ [1] Error stopping scheduled checks: {e}")

    def _shutdown_service(self, service_name: str, display_name: str) -> None:
        """通用服務關閉方法"""
        if service_name not in self.services:
            return

        try:
            self.services[service_name].stop()
            self.logger.info(f"[Main] ✓ {display_name} stopped")
        except Exception as e:
            self.logger.warning(f"[Main] ⚠ Error stopping {display_name}: {e}")

    def _shutdown_download_service(self) -> None:
        """關閉下載服務（需要特殊處理）"""
        if "download" not in self.services:
            return

        try:
            download_service = self.services["download"]
            self.logger.info("[Main] [6+7+8] Stopping download service...")

            # 1. 先設置關閉標誌
            if download_service._executor:
                executor = download_service._executor
                with executor._shutdown_lock:
                    executor._shutdown_flag = True
                self.logger.info(
                    "[Main] [6+7+8] Set shutdown flag to prevent callbacks"
                )

            # 2. 停止接受新任務
            download_service._stop_polling.set()
            self.logger.info("[Main] [6+7+8] Stopped accepting new tasks")

            # 3. 等待回調完成
            time.sleep(0.5)
            self.logger.info("[Main] [6+7+8] Waited for callbacks to complete")

            # 4. 處理活躍下載
            if download_service._executor:
                executor = download_service._executor
                active_downloads = list(executor.active_downloads.keys())

                if active_downloads:
                    self.logger.info(
                        f"[Main] [6+7+8] Cancelling {len(active_downloads)} active downloads..."
                    )

                    for video_id in active_downloads:
                        try:
                            DownloadCleanup.cleanup_partial_files(video_id, self.db)
                            with self.db.transaction():
                                self.db.execute(
                                    "UPDATE download_queue SET status = 'pending' WHERE video_id = ?",
                                    (video_id,),
                                )
                            self.logger.info(f"[Main] [6+7+8] Cleaned up: {video_id}")
                        except Exception as e:
                            self.logger.warning(
                                f"[Main] [6+7+8] Cleanup failed for {video_id}: {e}"
                            )

                # 5. 強制關閉執行器
                self.logger.info("[Main] [6+7+8] Forcing executor shutdown...")
                executor.executor.shutdown(wait=False, cancel_futures=True)
                self.logger.info("[Main] [6+7+8] Executor shutdown completed")

                # 6. 終止所有 yt-dlp 子進程
                DownloadCleanup.kill_ytdlp_processes()

            # 7. 停止服務
            download_service._stop_polling.set()
            if (
                download_service._poll_thread
                and download_service._poll_thread.is_alive()
            ):
                download_service._poll_thread.join(timeout=2)

            # 停止排程器
            if download_service.scheduler.running:
                download_service.scheduler.shutdown(wait=False)

            self.logger.info("[Main] ✓ [6+7+8] Download service stopped")

        except Exception as e:
            self.logger.warning(
                f"[Main] ⚠ [6+7+8] Error stopping download service: {e}"
            )


# ============================================================
# SECTION 4: Cleanup Utilities (Block 6+7+8 專用)
# ============================================================


class DownloadCleanup:
    """
    下載清理器 - shutdown 時使用

    靜態方法集合，專門處理下載相關的清理任務
    """

    @staticmethod
    def cleanup_partial_files(video_id: str, db: Database) -> None:
        """
        清理部分下載的檔案

        Args:
            video_id: 影片 ID
            db: 資料庫實例
        """
        logger = logging.getLogger(__name__)

        try:
            result = db.execute(
                "SELECT file_path FROM download_queue WHERE video_id = ?", (video_id,)
            ).fetchone()

            if result and result[0]:
                file_path = Path(result[0])

                # 刪除主檔案
                if file_path.exists():
                    try:
                        file_path.unlink()
                        logger.info(f"[Cleanup] Deleted: {file_path}")
                    except Exception as e:
                        logger.warning(f"[Cleanup] Failed to delete {file_path}: {e}")

                # 刪除部分檔案
                if file_path.parent.exists():
                    base_name = file_path.stem
                    for pattern in [
                        f"{base_name}.part*",
                        f"{base_name}.ytdl*",
                        f"{base_name}.temp*",
                    ]:
                        for partial_file in file_path.parent.glob(pattern):
                            try:
                                partial_file.unlink()
                                logger.info(
                                    f"[Cleanup] Deleted partial: {partial_file}"
                                )
                            except Exception as e:
                                logger.debug(
                                    f"[Cleanup] Failed to delete {partial_file}: {e}"
                                )

        except Exception as e:
            logger.warning(f"[Cleanup] Error cleaning up {video_id}: {e}")

    @staticmethod
    def kill_ytdlp_processes() -> None:
        """強制終止所有 yt-dlp 子進程"""
        logger = logging.getLogger(__name__)

        try:
            import psutil

            killed_count = 0
            for proc in psutil.process_iter(["name", "pid", "cmdline"]):
                try:
                    if "yt-dlp" in proc.info["name"].lower():
                        proc.kill()
                        killed_count += 1
                        logger.info(
                            f"[Cleanup] Killed yt-dlp process: PID={proc.info['pid']}"
                        )
                        continue

                    cmdline = proc.info.get("cmdline", [])
                    if cmdline and any("yt-dlp" in str(arg).lower() for arg in cmdline):
                        proc.kill()
                        killed_count += 1
                        logger.info(
                            f"[Cleanup] Killed yt-dlp process: PID={proc.info['pid']}"
                        )

                except (
                    psutil.NoSuchProcess,
                    psutil.AccessDenied,
                    psutil.ZombieProcess,
                ):
                    pass

            if killed_count > 0:
                logger.info(f"[Cleanup] ✓ Killed {killed_count} yt-dlp process(es)")
            else:
                logger.debug("[Cleanup] No yt-dlp processes found")

        except ImportError:
            DownloadCleanup._kill_ytdlp_fallback()

        except Exception as e:
            logger.warning(f"[Cleanup] Failed to kill yt-dlp processes: {e}")

    @staticmethod
    def _kill_ytdlp_fallback() -> None:
        """使用系統命令終止 yt-dlp（當 psutil 不可用時）"""
        logger = logging.getLogger(__name__)
        logger.warning("[Cleanup] psutil not available, using system command fallback")

        try:
            import subprocess
            import platform

            if platform.system() == "Windows":
                result = subprocess.run(
                    ["taskkill", "/F", "/IM", "yt-dlp.exe"],
                    capture_output=True,
                    text=True,
                    timeout=5,
                )
                if result.returncode == 0:
                    logger.info("[Cleanup] ✓ Killed yt-dlp processes using taskkill")
                else:
                    logger.debug("[Cleanup] No yt-dlp processes found (taskkill)")
            else:
                result = subprocess.run(
                    ["pkill", "-9", "-f", "yt-dlp"],
                    capture_output=True,
                    text=True,
                    timeout=5,
                )
                if result.returncode == 0:
                    logger.info("[Cleanup] ✓ Killed yt-dlp processes using pkill")
                else:
                    logger.debug("[Cleanup] No yt-dlp processes found (pkill)")

        except Exception as e:
            logger.warning(f"[Cleanup] Failed to kill yt-dlp processes (fallback): {e}")

    @staticmethod
    def cleanup_mihomo_processes() -> int:
        """清理殘留的 mihomo/clash 進程"""
        logger = logging.getLogger(__name__)
        logger.info("[System] Starting cleanup of residual mihomo processes...")

        try:
            import psutil

            killed_count = 0
            for proc in psutil.process_iter(["name", "pid"]):
                if proc.info["name"] in ["mihomo.exe", "mihomo", "clash.exe", "clash"]:
                    try:
                        proc.kill()
                        killed_count += 1
                        logger.info(
                            f"[System] ✓ Killed process: {proc.info['name']} (PID: {proc.info['pid']})"
                        )
                    except Exception as e:
                        logger.error(
                            f"[System] ✗ Failed to kill PID {proc.info['pid']}: {e}"
                        )

            if killed_count > 0:
                logger.info(
                    f"[System] ✓ Cleanup completed: {killed_count} process(es) killed"
                )
            else:
                logger.info("[System] No residual processes found")

            return killed_count

        except ImportError:
            logger.error("[System] psutil not available for cleanup")
            return 0


# ============================================================
# SECTION 5: Special Modes
# ============================================================


def handle_cleanup_mode() -> int:
    """處理清理模式 - 清理殘留的 mihomo/clash 進程"""
    DownloadCleanup.cleanup_mihomo_processes()
    return 0


def handle_init_network_mode(config: dict) -> int:
    """處理網路服務初始化模式"""
    logger = logging.getLogger(__name__)
    logger.info("[System] Starting network service initialization...")

    from network.service import NetworkService

    network_service = NetworkService(config)
    if network_service.initialize():
        logger.info("[System] ✓ Network service initialized successfully")

        checks = network_service.check_initialization()
        logger.info("[System] Initialization check results:")
        for key, value in checks.items():
            status = "✓" if value else "✗"
            logger.info(f"[System]   {status} {key}")

        return 0
    else:
        logger.error("[System] ✗ Network service initialization failed")
        return 1


# ============================================================
# SECTION 6: Terminal UI & Main Entry
# ============================================================


def run_headless_mode(orchestrator: ServiceOrchestrator) -> None:
    """
    純終端模式 - 無 UI，直接在 console 顯示 log

    適用於:
    - 調試時查看詳細日誌
    - 無頭伺服器運行
    - 開發測試
    """
    import signal

    logger = logging.getLogger(__name__)

    # 啟動所有服務
    logger.info("[Headless] Starting all services...")
    orchestrator.start_all()

    logger.info("=" * 60)
    logger.info("[Headless] System running in headless mode")
    logger.info("[Headless] All logs will be printed to console")
    logger.info("[Headless] Press Ctrl+C to stop")
    logger.info("=" * 60)

    # 設置 Ctrl+C 處理
    stop_event = threading.Event()

    def signal_handler(sig, frame):
        logger.info("\n[Headless] Received stop signal (Ctrl+C)...")
        stop_event.set()

    signal.signal(signal.SIGINT, signal_handler)

    # 主循環 - 保持運行直到收到停止信號
    try:
        while not stop_event.is_set():
            time.sleep(1)
    except KeyboardInterrupt:
        logger.info("\n[Headless] KeyboardInterrupt received...")

    # 關閉服務
    logger.info("[Headless] Shutting down all services...")
    orchestrator.shutdown_all()
    logger.info("[Headless] Goodbye!")


def run_terminal_ui(
    config: Dict,
    db: Database,
    event_bus: EventBus,
    thread_manager: SystemThreads,
    scheduled_checks: ScheduledHealthChecks,
    orchestrator: ServiceOrchestrator,
) -> None:
    """運行四區塊終端介面"""
    from ui.terminal_app import YTAUTOApp

    # 創建包裝函數以匹配 YTAUTOApp 預期的簽名
    # YTAUTOApp 調用: start_services_func(config, db, thread_manager, scheduled_checks)
    # YTAUTOApp 調用: shutdown_func(event_bus, scheduled_checks, services, thread_manager, db)
    def start_services_wrapper(config, db, thread_manager, scheduled_checks):
        """包裝 orchestrator.start_all() 以匹配 UI 預期的簽名"""
        return orchestrator.start_all()

    def shutdown_wrapper(event_bus, scheduled_checks, services, thread_manager, db):
        """包裝 orchestrator.shutdown_all() 以匹配 UI 預期的簽名"""
        # 更新 orchestrator.services 以確保關閉正確的服務
        orchestrator.services = services
        return orchestrator.shutdown_all()

    app = YTAUTOApp(
        config=config,
        db=db,
        event_bus=event_bus,
        thread_manager=thread_manager,
        scheduled_checks=scheduled_checks,
        start_services_func=start_services_wrapper,
        shutdown_func=shutdown_wrapper,
    )

    app.run()


def main() -> int:
    """Main entry point for YTAUTO V2 system"""
    args = parse_arguments()

    try:
        # [SECTION 2] Initialize core system components
        initializer = SystemInitializer(args)
        config, db, event_bus, thread_manager, scheduled_checks = (
            initializer.initialize()
        )

        # [SECTION 5] Handle special modes
        if args.cleanup:
            return handle_cleanup_mode()

        if args.init_db:
            logging.info("[System] Database initialization completed, exiting")
            return 0

        if args.init_network:
            return handle_init_network_mode(config)

        # [SECTION 3] Create service orchestrator
        orchestrator = ServiceOrchestrator(
            config=config,
            db=db,
            event_bus=event_bus,
            thread_manager=thread_manager,
            scheduled_checks=scheduled_checks,
        )

        # [SECTION 6] Run in selected mode
        if args.headless:
            # 純終端模式 - 無 UI，直接顯示 log
            run_headless_mode(orchestrator)
        else:
            # Textual 四區塊 UI 模式
            run_terminal_ui(
                config=config,
                db=db,
                event_bus=event_bus,
                thread_manager=thread_manager,
                scheduled_checks=scheduled_checks,
                orchestrator=orchestrator,
            )

        return 0

    except KeyboardInterrupt:
        logging.info("[Main] Keyboard interrupt received")
        return 0

    except Exception as e:
        logging.error(f"[System] Fatal error occurred: {e}", exc_info=True)

        # Attempt graceful cleanup
        try:
            if "orchestrator" in locals() and hasattr(orchestrator, "services"):
                for name, service in orchestrator.services.items():
                    if hasattr(service, "stop"):
                        service.stop()
            if "thread_manager" in locals():
                thread_manager.shutdown_all()
            if "db" in locals():
                db.close()
        except:
            pass

        return 1


if __name__ == "__main__":
    sys.exit(main())

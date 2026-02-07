"""
Completion Handler - 完成處理與清理
處理下載完成後的驗證和清理

優化整合：
- PostProcessor: 後處理主控
- 檔案驗證、資料庫更新、暫存清理
"""

import logging
from pathlib import Path
from typing import Dict, Any, Optional
import subprocess

from core.event_bus import event_bus, EventType

logger = logging.getLogger(__name__)


class CompletionHandler:
    """完成處理器"""

    def __init__(self, config: Dict[str, Any], database):
        """
        初始化完成處理器

        Args:
            config: 配置字典
            database: 資料庫實例
        """
        self.config = config
        self.db = database

        # 延遲載入後處理器
        self._post_processor = None

    def handle_completion(
        self,
        video_id: str,
        result: Dict[str, Any],
        task_info: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        處理下載完成

        Args:
            video_id: 影片 ID
            result: 下載結果
            task_info: 任務資訊（用於後處理）

        Returns:
            處理結果
        """
        logger.info(f"[Completion] Processing completed: {video_id}")

        file_path = Path(result.get("file_path", ""))

        # 1. 驗證文件
        if not self.verify_file(file_path):
            logger.error(f"[Completion] File verification failed: {file_path}")
            return {"success": False, "error": "File verification failed"}

        # 2. 更新資料庫
        self.update_database_completed(video_id, result)

        # 3. 臨時檔案清理：由 yt-dlp 自動處理，殘留檔案由 cleaner.py 定期清理
        # 不在此處清理，避免影響並行下載任務

        # 4. 執行後處理（如果有任務資訊）
        post_result = None
        if task_info:
            post_result = self._run_post_processing(video_id, str(file_path), task_info)

        # 5. 發送完成事件
        self.send_completion_event(video_id, result)

        logger.info(f"[Completion] Processing done: {video_id}")

        return {
            "success": True,
            "video_id": video_id,
            "file_path": str(file_path),
            "post_processing": post_result,
        }

    def _run_post_processing(
        self, video_id: str, file_path: str, task_info: Dict[str, Any]
    ) -> Optional[Dict[str, Any]]:
        """
        執行後處理

        Args:
            video_id: 影片 ID
            file_path: 檔案路徑
            task_info: 任務資訊

        Returns:
            後處理結果
        """
        try:
            # 延遲載入 PostProcessor
            if not self._post_processor:
                from .processor import PostProcessor

                self._post_processor = PostProcessor(self.config, self.db)

            return self._post_processor.process_completed_download(
                video_id, file_path, task_info
            )

        except ImportError:
            logger.warning(
                "[Completion] PostProcessor not available, skipping post-processing"
            )
            return None
        except Exception as e:
            logger.error(f"[Completion] Post-processing failed: {e}")
            return {"success": False, "error": str(e)}

    def verify_file(self, file_path: Path) -> bool:
        """
        驗證媒體檔案完整性

        基於 TubeArchivist 和 Pinchflat 最佳實踐優化：
        - 動態超時（根據檔案大小調整）
        - Duration 驗證 + Stream 備用檢查
        - 優雅降級（無 FFprobe 時仍可運作）

        Args:
            file_path: 文件路徑

        Returns:
            是否有效
        """
        # 1. 檔案存在檢查
        if not file_path.exists():
            logger.error(f"[Completion] File not found: {file_path}")
            return False

        # 2. 基本大小檢查（過濾明顯損壞的檔案）
        file_size = file_path.stat().st_size
        if file_size < 10240:  # 10KB
            logger.error(f"[Completion] File too small: {file_size} bytes")
            return False

        # 3. FFprobe 驗證
        try:
            ffprobe_path = self.config.get("paths", {}).get("ffprobe", "ffprobe")

            # 動態超時：基礎 20 秒 + 每 GB 額外 5 秒，最多 120 秒
            # 適應 NAS 儲存和超大檔案場景
            file_size_gb = file_size / (1024**3)
            timeout = min(20 + int(file_size_gb * 5), 120)

            # 第一步：檢查 duration
            result = subprocess.run(
                [
                    ffprobe_path,
                    "-v",
                    "error",
                    "-show_entries",
                    "format=duration",
                    "-of",
                    "default=noprint_wrappers=1:nokey=1",
                    str(file_path),
                ],
                capture_output=True,
                text=True,
                check=False,
                timeout=timeout,
            )

            if result.returncode != 0:
                logger.warning(
                    f"[Completion] FFprobe failed (code {result.returncode}): {file_path}"
                )
                return False

            duration = result.stdout.strip()

            # Duration 有效性檢查
            if duration and duration != "N/A":
                try:
                    duration_float = float(duration)
                    if duration_float > 0:
                        logger.debug(
                            f"[Completion] Verified: {file_path} ({duration_float:.1f}s)"
                        )
                        return True
                except ValueError:
                    pass

            # Duration 無效時，備用檢查：是否有有效的 stream
            # 處理直播錄製等沒有 duration 的情況
            logger.debug(
                f"[Completion] No valid duration, checking streams: {file_path}"
            )
            result2 = subprocess.run(
                [
                    ffprobe_path,
                    "-v",
                    "error",
                    "-show_entries",
                    "stream=codec_type",
                    "-of",
                    "csv=p=0",
                    str(file_path),
                ],
                capture_output=True,
                text=True,
                check=False,
                timeout=timeout,
            )

            if "video" in result2.stdout or "audio" in result2.stdout:
                logger.debug(f"[Completion] Valid stream found: {file_path}")
                return True

            logger.warning(f"[Completion] No valid stream found: {file_path}")
            return False

        except FileNotFoundError:
            # FFprobe 不存在，使用更嚴格的檔案大小檢查作為降級方案
            logger.warning(
                "[Completion] FFprobe not found, using size-only verification"
            )
            if (
                file_size < 512 * 1024
            ):  # 沒有 FFprobe 時要求至少 512KB（考慮極短 Shorts）
                logger.warning(
                    f"[Completion] File too small without FFprobe: {file_size} bytes"
                )
                return False
            return True

        except subprocess.TimeoutExpired:
            logger.warning(f"[Completion] FFprobe timeout ({timeout}s): {file_path}")
            return False

    def update_database_completed(self, video_id: str, result: Dict[str, Any]) -> None:
        """
        更新資料庫狀態為已完成

        同步更新 download_queue 和 videos 兩張表

        Args:
            video_id: 影片 ID
            result: 下載結果
        """
        try:
            file_path = result.get("file_path", "")
            file_size = result.get("file_size", 0)

            # 驗證 file_path 中包含正確的 video_id
            # 修復 5: 不清空路徑，只記錄警告（可能是舊檔案或特殊命名）
            if file_path and f"[{video_id}]" not in file_path:
                logger.warning(
                    f"[Completion] file_path 不包含 video_id: {video_id}, "
                    f"path={file_path}，但仍保留路徑"
                )
                # 不再清空，保留原始路徑

            with self.db.transaction():
                # 1. 更新 download_queue
                self.db.execute(
                    """UPDATE download_queue 
                       SET status = 'completed', 
                           file_path = ?, 
                           file_size = ?,
                           completed_at = CURRENT_TIMESTAMP
                       WHERE video_id = ?""",
                    (file_path if file_path else None, file_size, video_id),
                )

                # 2. 同步更新 videos 表（修復 4）
                self.db.execute(
                    """UPDATE videos 
                       SET status = 'downloaded',
                           file_path = ?,
                           file_size = ?,
                           updated_at = CURRENT_TIMESTAMP
                       WHERE video_id = ?""",
                    (file_path if file_path else None, file_size, video_id),
                )

            logger.info(
                f"[Completion] Database updated (queue + videos): {video_id}, path={file_path}"
            )

        except Exception as e:
            logger.error(f"[Completion] Failed to update database: {e}")

    def cleanup_temp_files(self, directory: Path) -> None:
        """
        清理暫存檔（帶重試機制）

        Args:
            directory: 目錄路徑
        """
        import time

        temp_patterns = ["*.part", "*.ytdl", "*.temp", "*.tmp"]
        max_retries = 3
        retry_delay = 1  # 秒

        for pattern in temp_patterns:
            for temp_file in directory.glob(pattern):
                for attempt in range(max_retries):
                    try:
                        temp_file.unlink()
                        logger.debug(
                            f"[Completion] Deleted temp file: {temp_file.name}"
                        )
                        break
                    except PermissionError as e:
                        if attempt < max_retries - 1:
                            time.sleep(retry_delay)
                            continue
                        # 最後一次嘗試失敗，記錄但不阻塞
                        logger.debug(
                            f"[Completion] Temp file locked, will clean later: {temp_file.name}"
                        )
                    except Exception as e:
                        logger.debug(f"[Completion] Failed to delete temp file: {e}")
                        break

    def send_completion_event(self, video_id: str, result: Dict[str, Any]) -> None:
        """
        發送完成事件

        Args:
            video_id: 影片 ID
            result: 下載結果
        """
        event_bus.publish(
            EventType.PROCESS_COMPLETED,
            {
                "video_id": video_id,
                "file_path": result.get("file_path"),
                "file_size": result.get("file_size"),
            },
        )

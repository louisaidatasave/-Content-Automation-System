"""
後處理主控模組
統一管理所有後處理流程：檔案命名、元數據、字幕、整理、NFO、縮圖

區塊 [7] 後處理的核心控制器
"""

import logging
import os
import re
import shutil
import time
from pathlib import Path
from typing import Dict, Any, Optional, List

from core.event_bus import event_bus, EventType
from core.repositories import QueueRepository

logger = logging.getLogger(__name__)


# ============================================================================
# D5 修復：安全移動函數（帶重試機制）
# ============================================================================
def safe_move(
    src: str, dst: str, max_retries: int = 5, base_delay: float = 1.0
) -> bool:
    """
    帶重試的安全移動（處理 WinError 5/32）

    Args:
        src: 來源路徑
        dst: 目標路徑
        max_retries: 最大重試次數
        base_delay: 基礎延遲秒數

    Returns:
        是否成功

    Raises:
        PermissionError: 重試後仍失敗
    """
    for attempt in range(max_retries):
        try:
            shutil.move(src, dst)
            return True
        except PermissionError as e:
            if attempt < max_retries - 1:
                delay = base_delay * (attempt + 1)  # 指數退避
                logger.warning(
                    f"[Processor] 移動失敗 (嘗試 {attempt + 1}/{max_retries}): {e}, "
                    f"等待 {delay:.1f}s 後重試"
                )
                time.sleep(delay)
            else:
                logger.error(f"[Processor] 移動最終失敗: {src} -> {dst}")
                raise
    return False


class PostProcessor:
    """後處理主控器 - 統一管理所有後處理流程"""

    def __init__(self, config: Dict[str, Any], database):
        """
        初始化後處理器

        Args:
            config: 配置字典
            database: 資料庫實例
        """
        self.config = config
        self.db = database

        # D10: 使用 DAO 層
        self._queue_repo = QueueRepository(database)

        # 後處理配置
        self.post_config = config.get("post_processing", {})
        self.output_base = Path(
            config.get("download", {}).get("output_path", "./downloads")
        )

        # 延遲載入子處理器（避免循環依賴）
        self._nfo_generator = None

        logger.info("[PostProcessor] Initialized")

    def process_completed_download(
        self, video_id: str, file_path: str, task_info: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        處理完成的下載

        Args:
            video_id: 影片ID
            file_path: 下載檔案路徑
            task_info: 任務資訊

        Returns:
            處理結果
        """
        try:
            logger.info(f"[PostProcessor] 開始後處理: {video_id}")

            # 驗證檔案存在
            if not os.path.exists(file_path):
                return {"success": False, "error": f"檔案不存在: {file_path}"}

            # 獲取處理配置
            preset_name = task_info.get("preset_name", "default")
            post_config = task_info.get("post_process", {})

            # 處理結果收集
            results = {
                "success": True,
                "video_id": video_id,
                "original_file": file_path,
                "processed_files": [],
                "warnings": [],
            }

            # 1. 檔案命名標準化
            standardized_path = self._standardize_filename(file_path, task_info)
            if standardized_path != file_path:
                results["processed_files"].append(standardized_path)
                file_path = standardized_path

            # 2. NFO 生成（如果啟用）
            if post_config.get("generate_nfo", False):
                nfo_result = self._generate_nfo(file_path, task_info)
                if nfo_result.get("nfo_file"):
                    results["processed_files"].append(nfo_result["nfo_file"])
                elif nfo_result.get("error"):
                    results["warnings"].append(f"NFO 生成失敗: {nfo_result['error']}")

            # 3. 檔案整理（預設啟用，將檔案從 .temp 移動到正式目錄）
            # 修復：即使未配置 organize_by，也預設按頻道整理
            organize_by = post_config.get("organize_by", "channel")
            if organize_by:
                organize_result = self._organize_files(
                    file_path, results["processed_files"], task_info
                )
                if organize_result["success"]:
                    results["final_location"] = organize_result["final_location"]
                    logger.info(
                        f"[PostProcessor] ✓ 檔案已移動: {organize_result['final_location']}"
                    )
                else:
                    results["warnings"].append(
                        f"檔案整理失敗: {organize_result.get('error')}"
                    )
                    results["final_location"] = file_path  # 保留原路徑
            else:
                results["final_location"] = file_path

            # 4. 更新資料庫
            self._update_database(video_id, results)

            # 5. 發送完成事件
            event_bus.publish(
                EventType.POST_PROCESS_COMPLETE,
                {"video_id": video_id, "results": results},
            )

            logger.info(f"[PostProcessor] ✓ 後處理完成: {video_id}")
            return results

        except Exception as e:
            error_msg = f"後處理失敗: {str(e)}"
            logger.error(f"[PostProcessor] {error_msg}", exc_info=True)
            return {"success": False, "error": error_msg}

    def _standardize_filename(self, file_path: str, task_info: Dict[str, Any]) -> str:
        """
        標準化檔案名稱

        Args:
            file_path: 原始檔案路徑
            task_info: 任務資訊

        Returns:
            標準化後的檔案路徑
        """
        try:
            path = Path(file_path)

            # 清理檔案名稱中的非法字符
            clean_name = self._sanitize_filename(path.stem)

            # 構建新檔案名
            new_name = f"{clean_name}{path.suffix}"
            new_path = path.parent / new_name

            # 如果名稱有變化，重命名檔案
            if new_path != path and not new_path.exists():
                safe_move(str(path), str(new_path))  # D5: 使用安全移動
                logger.info(
                    f"[PostProcessor] 檔案重命名: {path.name} -> {new_path.name}"
                )
                return str(new_path)

            return file_path

        except Exception as e:
            logger.warning(f"[PostProcessor] 檔案名標準化失敗: {e}")
            return file_path

    def _sanitize_filename(self, filename: str) -> str:
        """
        清理檔案名稱中的非法字符

        Args:
            filename: 原始檔案名

        Returns:
            清理後的檔案名
        """
        # 移除或替換非法字符
        illegal_chars = r'[<>:"/\\|?*]'
        filename = re.sub(illegal_chars, "_", filename)

        # 移除多餘的空格和點
        filename = re.sub(r"\s+", " ", filename).strip()
        filename = filename.strip(".")

        # 限制長度
        if len(filename) > 200:
            filename = filename[:200]

        return filename

    def _generate_nfo(
        self, file_path: str, task_info: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        生成 NFO 檔案

        Args:
            file_path: 檔案路徑
            task_info: 任務資訊

        Returns:
            處理結果
        """
        try:
            if not self._nfo_generator:
                from .nfo_generator import NFOGenerator

                self._nfo_generator = NFOGenerator(self.config, self.db)

            return self._nfo_generator.generate_nfo(file_path, task_info)

        except ImportError:
            logger.warning("[PostProcessor] NFOGenerator 未實作，跳過 NFO 生成")
            return {"success": True, "skipped": True}
        except Exception as e:
            return {"success": False, "error": str(e)}

    def _organize_files(
        self, main_file: str, related_files: List[str], task_info: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        整理檔案到最終位置（從 .temp 移動到正式目錄）

        修復：正確處理分類目錄結構（分類/頻道/Videos）

        Args:
            main_file: 主檔案路徑
            related_files: 相關檔案列表
            task_info: 任務資訊

        Returns:
            整理結果
        """
        try:
            post_config = task_info.get("post_process", {})
            organize_by = post_config.get("organize_by", "channel")

            # 取得分類和頻道名稱
            category = task_info.get("category", "未分類")
            channel_name = task_info.get("channel_name", "Unknown")
            safe_category = self._sanitize_filename(category)
            safe_channel = self._sanitize_filename(channel_name)

            # 從原始檔案路徑推斷 video_type（Videos/Shorts/Live 等）
            main_path = Path(main_file)
            video_type = "Videos"  # 預設

            # 嘗試從原始路徑中提取 video_type
            path_parts = main_path.parts
            for part in path_parts:
                if part in ["Videos", "Shorts", "Live", "LiveArchive"]:
                    video_type = part
                    break

            # 決定目標目錄（分類/頻道/video_type）
            if organize_by == "tvshow":
                # TV Show 格式：分類/Channel/Season YYYY/
                from datetime import datetime

                year = datetime.now().year
                target_dir = (
                    self.output_base / safe_category / safe_channel / f"Season {year}"
                )
            elif organize_by == "date":
                # 日期格式：分類/Channel/YYYY/MM/
                from datetime import datetime

                now = datetime.now()
                target_dir = (
                    self.output_base
                    / safe_category
                    / safe_channel
                    / str(now.year)
                    / f"{now.month:02d}"
                )
            elif organize_by == "flat":
                # 扁平格式：分類/Channel/
                target_dir = self.output_base / safe_category / safe_channel
            else:
                # 預設：分類/Channel/video_type/
                target_dir = (
                    self.output_base / safe_category / safe_channel / video_type
                )

            # 確保目標目錄存在
            target_dir.mkdir(parents=True, exist_ok=True)

            # 移動主檔案
            final_path = target_dir / main_path.name

            # 檢查是否需要移動（來源和目標不同）
            if main_path.resolve() != final_path.resolve():
                # 如果目標已存在，先刪除（避免覆蓋錯誤）
                if final_path.exists():
                    logger.warning(
                        f"[PostProcessor] 目標檔案已存在，將覆蓋: {final_path}"
                    )
                    final_path.unlink()

                safe_move(str(main_path), str(final_path))  # D5: 使用安全移動
                logger.info(f"[PostProcessor] 檔案移動: {main_path} -> {final_path}")
            else:
                logger.debug(f"[PostProcessor] 檔案已在正確位置: {final_path}")

            # 移動相關檔案
            for related in related_files:
                related_path = Path(related)
                if related_path.exists():
                    target = target_dir / related_path.name
                    if related_path.resolve() != target.resolve():
                        safe_move(str(related_path), str(target))  # D5: 使用安全移動

            return {"success": True, "final_location": str(final_path)}

        except Exception as e:
            logger.error(f"[PostProcessor] 檔案整理失敗: {e}", exc_info=True)
            return {"success": False, "error": str(e), "final_location": main_file}

    def _update_database(self, video_id: str, results: Dict[str, Any]) -> None:
        """
        更新資料庫記錄

        Args:
            video_id: 影片ID
            results: 處理結果
        """
        try:
            final_path = results.get("final_location", "")
            warnings = ",".join(results.get("warnings", []))

            # D10 修復：使用 DAO 層
            self._queue_repo.update_post_process(
                video_id, final_path, warnings if warnings else None
            )

            logger.debug(f"[PostProcessor] 資料庫已更新: {video_id}")

        except Exception as e:
            logger.error(f"[PostProcessor] 資料庫更新失敗: {e}")

#!/usr/bin/env python
"""
清理腳本：將 .temp 目錄中已完成的檔案移動到正確位置

此腳本會：
1. 掃描 downloads/.temp 目錄中的 .mp4 檔案（排除 .temp.mp4 不完整檔案）
2. 從檔案路徑解析分類、頻道、video_type
3. 移動到正確的 downloads/分類/頻道/video_type/ 目錄
4. 更新資料庫中的 file_path

用法：
    python scripts/cleanup_temp_files.py [--dry-run]
"""

import os
import re
import sys
import shutil
import sqlite3
import logging
from pathlib import Path
from typing import Optional, Tuple

# 設置日誌
logging.basicConfig(
    level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s"
)
logger = logging.getLogger(__name__)

# 項目根目錄
PROJECT_ROOT = Path(__file__).parent.parent
DOWNLOADS_DIR = PROJECT_ROOT / "downloads"
TEMP_DIR = DOWNLOADS_DIR / ".temp"
DB_PATH = PROJECT_ROOT / "data" / "ytauto.db"

# video_id 正則表達式
VIDEO_ID_PATTERN = re.compile(r"\[([a-zA-Z0-9_-]{11})\]")


def extract_video_id(filename: str) -> Optional[str]:
    """從檔名中提取 video_id"""
    match = VIDEO_ID_PATTERN.search(filename)
    return match.group(1) if match else None


def parse_temp_path(file_path: Path) -> Optional[Tuple[str, str, str]]:
    """
    從 .temp 路徑解析分類、頻道、video_type

    例如：
    downloads/.temp/科技/AddMaker/Videos/xxx.mp4
    -> ('科技', 'AddMaker', 'Videos')
    """
    try:
        # 取得相對於 .temp 的路徑
        rel_path = file_path.relative_to(TEMP_DIR)
        parts = rel_path.parts

        if len(parts) >= 4:
            category = parts[0]
            channel = parts[1]
            video_type = parts[2]
            return (category, channel, video_type)

        logger.warning(f"無法解析路徑結構: {file_path}")
        return None

    except ValueError:
        logger.warning(f"檔案不在 .temp 目錄下: {file_path}")
        return None


def get_final_path(category: str, channel: str, video_type: str, filename: str) -> Path:
    """生成最終路徑"""
    return DOWNLOADS_DIR / category / channel / video_type / filename


def move_file(src: Path, dst: Path, dry_run: bool = False) -> bool:
    """移動檔案"""
    try:
        # 確保目標目錄存在
        dst.parent.mkdir(parents=True, exist_ok=True)

        if dry_run:
            logger.info(f"[DRY-RUN] 移動: {src} -> {dst}")
            return True

        # 如果目標已存在，檢查大小
        if dst.exists():
            src_size = src.stat().st_size
            dst_size = dst.stat().st_size

            if src_size == dst_size:
                logger.info(f"目標已存在且大小相同，刪除來源: {src}")
                src.unlink()
                return True
            else:
                logger.warning(
                    f"目標已存在但大小不同: {dst} (src={src_size}, dst={dst_size})"
                )
                return False

        shutil.move(str(src), str(dst))
        logger.info(f"移動成功: {src.name} -> {dst.parent}")
        return True

    except Exception as e:
        logger.error(f"移動失敗: {e}")
        return False


def update_database(
    video_id: str,
    new_path: str,
    file_size: int,
    conn: sqlite3.Connection,
    dry_run: bool = False,
) -> bool:
    """更新資料庫"""
    try:
        if dry_run:
            logger.info(f"[DRY-RUN] 更新資料庫: {video_id} -> {new_path}")
            return True

        cursor = conn.cursor()

        # 更新 download_queue
        cursor.execute(
            """
            UPDATE download_queue 
            SET file_path = ?, file_size = ?
            WHERE video_id = ?
        """,
            (new_path, file_size, video_id),
        )

        # 更新 videos 表
        cursor.execute(
            """
            UPDATE videos 
            SET file_path = ?, file_size = ?, status = 'downloaded'
            WHERE video_id = ?
        """,
            (new_path, file_size, video_id),
        )

        conn.commit()
        return True

    except Exception as e:
        logger.error(f"更新資料庫失敗: {e}")
        conn.rollback()
        return False


def cleanup_empty_dirs(start_dir: Path):
    """清理空目錄"""
    for dirpath, dirnames, filenames in os.walk(str(start_dir), topdown=False):
        dir_path = Path(dirpath)
        if dir_path != start_dir and not any(dir_path.iterdir()):
            try:
                dir_path.rmdir()
                logger.info(f"刪除空目錄: {dir_path}")
            except Exception as e:
                logger.warning(f"無法刪除目錄: {e}")


def main(dry_run: bool = False):
    """主函數"""
    logger.info(f"開始清理 .temp 目錄 {'(DRY-RUN 模式)' if dry_run else ''}")
    logger.info(f"TEMP_DIR: {TEMP_DIR}")
    logger.info(f"DB_PATH: {DB_PATH}")

    if not TEMP_DIR.exists():
        logger.warning(f".temp 目錄不存在: {TEMP_DIR}")
        return

    # 連接資料庫
    conn = sqlite3.connect(str(DB_PATH))

    # 統計
    stats = {"total": 0, "success": 0, "skipped": 0, "failed": 0}

    try:
        # 掃描 .temp 目錄
        for mp4_file in TEMP_DIR.rglob("*.mp4"):
            # 跳過不完整的檔案
            if mp4_file.name.endswith(".temp.mp4"):
                logger.debug(f"跳過不完整檔案: {mp4_file.name}")
                stats["skipped"] += 1
                continue

            stats["total"] += 1

            # 提取 video_id
            video_id = extract_video_id(mp4_file.name)
            if not video_id:
                logger.warning(f"無法提取 video_id: {mp4_file.name}")
                stats["failed"] += 1
                continue

            # 解析路徑
            parsed = parse_temp_path(mp4_file)
            if not parsed:
                stats["failed"] += 1
                continue

            category, channel, video_type = parsed

            # 生成最終路徑
            final_path = get_final_path(category, channel, video_type, mp4_file.name)

            # 移動檔案
            file_size = mp4_file.stat().st_size

            if move_file(mp4_file, final_path, dry_run):
                # 更新資料庫
                if update_database(video_id, str(final_path), file_size, conn, dry_run):
                    stats["success"] += 1
                else:
                    stats["failed"] += 1
            else:
                stats["failed"] += 1

        # 清理空目錄
        if not dry_run:
            cleanup_empty_dirs(TEMP_DIR)

    finally:
        conn.close()

    # 輸出統計
    logger.info("=" * 50)
    logger.info("清理完成統計:")
    logger.info(f"  總計掃描: {stats['total']}")
    logger.info(f"  成功處理: {stats['success']}")
    logger.info(f"  跳過 (不完整): {stats['skipped']}")
    logger.info(f"  失敗: {stats['failed']}")


if __name__ == "__main__":
    dry_run = "--dry-run" in sys.argv
    main(dry_run=dry_run)

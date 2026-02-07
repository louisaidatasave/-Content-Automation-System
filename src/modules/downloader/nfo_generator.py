"""
NFO 生成器
為 Plex/Jellyfin 生成 XML 格式的 NFO 檔案

支援格式：
- episodedetails (單集)
- tvshow.nfo (頻道資訊)
"""

import logging
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, Optional

logger = logging.getLogger(__name__)


class NFOGenerator:
    """NFO 檔案生成器 - 支援 Plex/Jellyfin"""

    def __init__(self, config: Dict[str, Any], database):
        """
        初始化 NFO 生成器

        Args:
            config: 配置字典
            database: 資料庫實例
        """
        self.config = config
        self.db = database

        # NFO 配置
        self.nfo_config = config.get("nfo", {})

        logger.info("[NFOGenerator] Initialized")

    def generate_nfo(self, file_path: str, task_info: Dict[str, Any]) -> Dict[str, Any]:
        """
        生成 NFO 檔案

        Args:
            file_path: 媒體檔案路徑
            task_info: 任務資訊

        Returns:
            生成結果
        """
        try:
            video_id = task_info.get("video_id", "")

            # 獲取影片詳細資訊
            video_info = self._get_video_info(video_id)
            if not video_info:
                # 使用 task_info 作為備用
                video_info = {
                    "video_id": video_id,
                    "title": task_info.get("title", ""),
                    "channel_name": task_info.get("channel_name", ""),
                    "channel_id": task_info.get("channel_id", ""),
                }

            # 生成單集 NFO
            episode_nfo = self._generate_episode_nfo(file_path, video_info, task_info)

            # 生成頻道 NFO（如果不存在）
            tvshow_nfo = self._generate_tvshow_nfo(file_path, video_info)

            result = {
                "success": True,
                "nfo_file": episode_nfo,
                "tvshow_nfo": tvshow_nfo,
            }

            logger.info(f"[NFOGenerator] ✓ NFO 生成完成: {video_id}")
            return result

        except Exception as e:
            error_msg = f"NFO 生成失敗: {str(e)}"
            logger.error(f"[NFOGenerator] {error_msg}", exc_info=True)
            return {"success": False, "error": error_msg}

    def _get_video_info(self, video_id: str) -> Optional[Dict[str, Any]]:
        """
        從資料庫獲取影片詳細資訊

        Args:
            video_id: 影片ID

        Returns:
            影片資訊字典
        """
        try:
            result = self.db.fetchone(
                """SELECT video_id, title, description, channel_id,
                          duration, upload_date, view_count, thumbnail_url
                   FROM videos WHERE video_id = ?""",
                (video_id,),
            )
            return dict(result) if result else None
        except Exception as e:
            logger.debug(f"[NFOGenerator] 獲取影片資訊失敗: {e}")
            return None

    def _generate_episode_nfo(
        self, file_path: str, video_info: Dict[str, Any], task_info: Dict[str, Any]
    ) -> str:
        """
        生成單集 NFO 檔案

        Args:
            file_path: 媒體檔案路徑
            video_info: 影片資訊
            task_info: 任務資訊

        Returns:
            NFO 檔案路徑
        """
        # 建立 XML 結構
        root = ET.Element("episodedetails")

        # 基本資訊
        ET.SubElement(root, "title").text = video_info.get("title", "")
        ET.SubElement(root, "showtitle").text = video_info.get("channel_name", "")
        ET.SubElement(root, "plot").text = (
            video_info.get("description", "")[:500]
            if video_info.get("description")
            else ""
        )

        # 日期資訊
        upload_date = video_info.get("upload_date")
        if upload_date:
            try:
                if isinstance(upload_date, str):
                    ET.SubElement(root, "aired").text = upload_date[:10]
                ET.SubElement(root, "dateadded").text = datetime.now().strftime(
                    "%Y-%m-%d %H:%M:%S"
                )
            except Exception:
                pass

        # 運行時間（秒轉分鐘）
        duration = video_info.get("duration")
        if duration:
            try:
                runtime_minutes = int(duration) // 60
                ET.SubElement(root, "runtime").text = str(runtime_minutes)
            except (ValueError, TypeError):
                pass

        # 唯一ID
        uniqueid = ET.SubElement(root, "uniqueid")
        uniqueid.set("type", "youtube")
        uniqueid.text = video_info.get("video_id", "")

        # 縮圖
        thumbnail_url = video_info.get("thumbnail_url")
        if thumbnail_url:
            ET.SubElement(root, "thumb").text = thumbnail_url

        # 演員（頻道作為演員）
        channel_name = video_info.get("channel_name")
        if channel_name:
            actor = ET.SubElement(root, "actor")
            ET.SubElement(actor, "name").text = channel_name
            ET.SubElement(actor, "role").text = "Creator"

        # 格式化並寫入
        file_path_obj = Path(file_path)
        nfo_path = file_path_obj.with_suffix(".nfo")

        self._indent_xml(root)
        tree = ET.ElementTree(root)
        tree.write(str(nfo_path), encoding="utf-8", xml_declaration=True)

        logger.debug(f"[NFOGenerator] 單集 NFO 已生成: {nfo_path}")
        return str(nfo_path)

    def _generate_tvshow_nfo(
        self, file_path: str, video_info: Dict[str, Any]
    ) -> Optional[str]:
        """
        生成頻道 NFO 檔案（tvshow.nfo）

        Args:
            file_path: 媒體檔案路徑
            video_info: 影片資訊

        Returns:
            NFO 檔案路徑
        """
        try:
            # 決定 tvshow.nfo 位置（頻道目錄根目錄）
            file_path_obj = Path(file_path)
            channel_dir = file_path_obj.parent

            # 如果在 Season 目錄中，往上一層
            if channel_dir.name.startswith("Season"):
                channel_dir = channel_dir.parent

            tvshow_nfo_path = channel_dir / "tvshow.nfo"

            # 如果已存在，跳過
            if tvshow_nfo_path.exists():
                return str(tvshow_nfo_path)

            # 建立 XML 結構
            root = ET.Element("tvshow")

            channel_name = video_info.get("channel_name", "Unknown Channel")
            ET.SubElement(root, "title").text = channel_name
            ET.SubElement(root, "plot").text = f"YouTube Channel: {channel_name}"
            ET.SubElement(root, "studio").text = "YouTube"

            # 唯一ID
            channel_id = video_info.get("channel_id")
            if channel_id:
                uniqueid = ET.SubElement(root, "uniqueid")
                uniqueid.set("type", "youtube_channel")
                uniqueid.text = channel_id

            # 格式化並寫入
            self._indent_xml(root)
            tree = ET.ElementTree(root)
            tree.write(str(tvshow_nfo_path), encoding="utf-8", xml_declaration=True)

            logger.debug(f"[NFOGenerator] 頻道 NFO 已生成: {tvshow_nfo_path}")
            return str(tvshow_nfo_path)

        except Exception as e:
            logger.warning(f"[NFOGenerator] 頻道 NFO 生成失敗: {e}")
            return None

    def _indent_xml(self, elem: ET.Element, level: int = 0) -> None:
        """
        格式化 XML（添加縮排）

        Args:
            elem: XML 元素
            level: 縮排層級
        """
        indent = "\n" + "  " * level
        if len(elem):
            if not elem.text or not elem.text.strip():
                elem.text = indent + "  "
            if not elem.tail or not elem.tail.strip():
                elem.tail = indent
            for child in elem:
                self._indent_xml(child, level + 1)
            if not child.tail or not child.tail.strip():
                child.tail = indent
        else:
            if level and (not elem.tail or not elem.tail.strip()):
                elem.tail = indent

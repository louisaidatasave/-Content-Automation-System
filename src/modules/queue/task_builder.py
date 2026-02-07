"""
[SPEC 07] Task Builder - 下載任務配置生成器
生成完整的 yt-dlp 下載任務配置，整合 Preset 格式選擇

區塊 5.6 實作：
- Preset 選擇邏輯（頻道 → 分類 → 預設）
- 影片/音訊模式支援
- 動態輸出模板
"""

import logging
from pathlib import Path
from typing import Dict, Any, Optional
from datetime import datetime

logger = logging.getLogger(__name__)


class TaskBuilder:
    """下載任務配置生成器"""

    def __init__(
        self,
        config: Dict[str, Any],
        channels_config: Optional[Dict[str, Any]] = None,
        presets_config: Optional[Dict[str, Any]] = None,
    ):
        self.config = config
        self.download_config = config.get("download", {})
        self.channels_config = channels_config or {}
        self.presets_config = presets_config or {}
        self._channel_category_cache: Dict[str, str] = {}
        self._channel_config_cache: Dict[str, Dict] = {}
        self._build_channel_cache()
        logger.info("[TaskBuilder] Initialized with Preset system")

    def _build_channel_cache(self) -> None:
        """建立頻道快取"""
        categories = self.channels_config.get("categories", [])
        for category in categories:
            category_name = category.get("name", "未分類")
            channels = category.get("channels", [])
            for channel in channels:
                channel_id = channel.get("channel_id")
                if channel_id:
                    self._channel_category_cache[channel_id] = category_name
                    self._channel_config_cache[channel_id] = {
                        "channel": channel,
                        "category": category,
                    }
        logger.debug(
            f"[TaskBuilder] Cached {len(self._channel_category_cache)} channels"
        )

    def get_preset_for_video(self, video: Dict[str, Any]) -> str:
        """根據優先順序選擇 Preset: 頻道 → 分類 → 預設"""
        channel_id = video.get("channel_id", "")

        if channel_id in self._channel_config_cache:
            cached = self._channel_config_cache[channel_id]
            channel_config = cached.get("channel", {})
            category_config = cached.get("category", {})

            # 1. 頻道級 preset
            channel_preset = channel_config.get("preset")
            if channel_preset and channel_preset in self.presets_config.get(
                "presets", {}
            ):
                logger.debug(f"[TaskBuilder] Using channel preset: {channel_preset}")
                return channel_preset

            # 2. 分類級 preset
            category_preset = category_config.get("preset")
            if category_preset and category_preset in self.presets_config.get(
                "presets", {}
            ):
                logger.debug(f"[TaskBuilder] Using category preset: {category_preset}")
                return category_preset

            # 3. 分類映射 preset
            category_name = category_config.get("name", "未分類")
            category_presets = self.presets_config.get("category_presets", {})
            mapped_preset = category_presets.get(category_name)
            if mapped_preset and mapped_preset in self.presets_config.get(
                "presets", {}
            ):
                return mapped_preset

        # 預設 preset
        defaults = self.presets_config.get("defaults", {})
        return defaults.get("preset", "tv_show")

    def get_preset_config(self, preset_name: str) -> Dict[str, Any]:
        """取得 Preset 配置"""
        presets = self.presets_config.get("presets", {})
        preset = presets.get(preset_name, {})
        if not preset:
            defaults = self.presets_config.get("defaults", {})
            return {
                "download_type": defaults.get("download_type", "video"),
                "format": defaults.get("format", "bestvideo+bestaudio/best"),
                "merge_output_format": defaults.get("merge_output_format", "mp4"),
                "output_template": "{channel}/{title}",
                "metadata": {
                    "embed_thumbnail": True,
                    "embed_chapters": True,
                    "embed_subs": True,
                    "write_info_json": True,
                    "write_description": True,
                    "sub_langs": ["zh-TW", "zh-Hans", "en"],
                },
            }
        return preset

    def build_download_task(self, video: Dict[str, Any]) -> Dict[str, Any]:
        """生成下載任務配置"""
        preset_name = self.get_preset_for_video(video)
        preset = self.get_preset_config(preset_name)
        download_type = preset.get("download_type", "video")

        if download_type == "audio":
            task = self._build_audio_task(video, preset, preset_name)
        else:
            task = self._build_video_task(video, preset, preset_name)

        logger.info(
            f"[TaskBuilder] Built task: {video.get('video_id')}, preset={preset_name}, type={download_type}"
        )
        return task

    def _build_video_task(
        self, video: Dict[str, Any], preset: Dict[str, Any], preset_name: str
    ) -> Dict[str, Any]:
        """構建影片下載任務"""
        video_id = video.get("video_id", "")
        return {
            "video_id": video_id,
            "url": f"https://www.youtube.com/watch?v={video_id}",
            "category": self._get_category_name(video, preset),
            "preset_name": preset_name,
            "download_type": "video",
            "ytdlp_options": self._build_video_ytdlp_options(video, preset),
            "title": video.get("title", ""),
            "channel_id": video.get("channel_id", ""),
            "channel_name": video.get("channel_name", ""),
            # 後處理配置：確保檔案從 .temp 移動到正式目錄
            "post_process": {
                "organize_by": "channel",  # 按頻道整理
                "generate_nfo": False,
            },
        }

    def _build_audio_task(
        self, video: Dict[str, Any], preset: Dict[str, Any], preset_name: str
    ) -> Dict[str, Any]:
        """構建音訊下載任務"""
        video_id = video.get("video_id", "")
        return {
            "video_id": video_id,
            "url": f"https://www.youtube.com/watch?v={video_id}",
            "category": self._get_category_name(video, preset),
            "preset_name": preset_name,
            "download_type": "audio",
            "ytdlp_options": self._build_audio_ytdlp_options(video, preset),
            "title": video.get("title", ""),
            "channel_id": video.get("channel_id", ""),
            "channel_name": video.get("channel_name", ""),
            # 後處理配置：確保檔案從 .temp 移動到正式目錄
            "post_process": {
                "organize_by": "channel",  # 按頻道整理
                "generate_nfo": False,
            },
        }

    def _build_video_ytdlp_options(
        self, video: Dict[str, Any], preset: Dict[str, Any]
    ) -> Dict[str, Any]:
        """構建影片模式的 yt-dlp 選項"""
        metadata = preset.get("metadata", {})
        options = {
            "format": preset.get(
                "format", self.download_config.get("format", "bestvideo+bestaudio/best")
            ),
            "merge_output_format": preset.get(
                "merge_output_format",
                self.download_config.get("merge_output_format", "mp4"),
            ),
            "outtmpl": self._build_output_template(video, preset),
            "retries": self.download_config.get("retries", 3),
            "fragment_retries": self.download_config.get("fragment_retries", 10),
            "socket_timeout": self.download_config.get("socket_timeout", 30),
            "writeinfojson": metadata.get("write_info_json", True),
            "writethumbnail": metadata.get("embed_thumbnail", True),
            "writedescription": metadata.get("write_description", True),
            "embedthumbnail": metadata.get("embed_thumbnail", True),
            "embedchapters": metadata.get("embed_chapters", True),
            "writesubtitles": metadata.get("embed_subs", True),
            "writeautomaticsub": metadata.get("embed_subs", True),
            "subtitleslangs": metadata.get("sub_langs", ["zh-TW", "zh-Hans", "en"]),
            "embedsubs": metadata.get("embed_subs", True),
            "download_archive": self.download_config.get(
                "archive_file", "./data/download_archive.txt"
            ),
            "progress_hooks": [],
            # SponsorBlock 選項
            "sponsorblock_remove": preset.get("sponsorblock", "sponsor,selfpromo"),
            # 限流保護
            "throttled_rate": self.download_config.get("throttled_rate", "500K"),
        }
        rate_limit = self.download_config.get("rate_limit")
        if rate_limit:
            options["ratelimit"] = rate_limit * 1024 * 1024
        return options

    def _build_audio_ytdlp_options(
        self, video: Dict[str, Any], preset: Dict[str, Any]
    ) -> Dict[str, Any]:
        """構建音訊模式的 yt-dlp 選項"""
        metadata = preset.get("metadata", {})

        # 音訊模式的 SponsorBlock（播客需要，音樂不需要）
        sponsorblock = preset.get("sponsorblock")

        options = {
            "extract_audio": True,
            "format": preset.get("format", "bestaudio/best"),
            "audio_format": preset.get("audio_codec", "mp3"),
            "audio_quality": preset.get("audio_quality", "192"),
            "outtmpl": self._build_output_template(video, preset),
            "retries": self.download_config.get("retries", 3),
            "fragment_retries": self.download_config.get("fragment_retries", 10),
            "socket_timeout": self.download_config.get("socket_timeout", 30),
            "writeinfojson": metadata.get("write_info_json", True),
            "writethumbnail": metadata.get("embed_thumbnail", True),
            "embedthumbnail": metadata.get("embed_thumbnail", True),
            "download_archive": self.download_config.get(
                "archive_file", "./data/download_archive.txt"
            ),
            "progress_hooks": [],
            # 限流保護
            "throttled_rate": self.download_config.get("throttled_rate", "500K"),
        }

        # 只有非 null 的 sponsorblock 才加入
        if sponsorblock:
            options["sponsorblock_remove"] = sponsorblock

        rate_limit = self.download_config.get("rate_limit")
        if rate_limit:
            options["ratelimit"] = rate_limit * 1024 * 1024
        return options

    def _get_category_name(self, video: Dict[str, Any], preset: Dict[str, Any]) -> str:
        """
        決定分類名稱（不含 downloads 前綴）

        設計：只返回分類名稱，由 YtdlpWrapper 負責組裝完整路徑
        這樣確保路徑計算一致，避免嵌套問題
        """
        # 取得頻道的分類
        channel_id = video.get("channel_id", "")
        category_name = self._channel_category_cache.get(channel_id, "未分類")

        # 清理分類名稱（移除不合法字元）
        category_name = self._sanitize_filename(category_name)

        return category_name

    def _build_output_template(
        self, video: Dict[str, Any], preset: Dict[str, Any]
    ) -> str:
        """構建輸出檔名模板"""
        template = preset.get("output_template", "{channel}/{video_type}/{title}")
        ytdlp_template = template

        # 替換 video_type（需要在這裡直接替換，因為 yt-dlp 不支援此變數）
        video_type = self._get_video_type(video)
        ytdlp_template = ytdlp_template.replace("{video_type}", video_type)

        # 替換其他 yt-dlp 支援的變數
        ytdlp_template = ytdlp_template.replace("{channel}", "%(channel)s")
        ytdlp_template = ytdlp_template.replace("{title}", "%(title).100B")
        ytdlp_template = ytdlp_template.replace("{upload_date}", "%(upload_date)s")
        ytdlp_template = ytdlp_template.replace("{year}", "%(upload_date>%Y)s")
        ytdlp_template = ytdlp_template.replace("{month}", "%(upload_date>%m)s")
        ytdlp_template = ytdlp_template.replace("{day}", "%(upload_date>%d)s")
        ytdlp_template += " [%(id)s].%(ext)s"
        return ytdlp_template

    def _get_video_type(self, video: Dict[str, Any]) -> str:
        """
        判斷影片類型：Videos / Shorts / Live / LiveArchive

        判斷優先順序：
        1. live_status 判斷直播狀態
        2. is_shorts 標記（由 QueueManager 透過 HTTP HEAD 檢查）
        3. duration 判斷（備用方案）
        """
        # 安全取值：處理 None 值
        duration = video.get("duration")
        duration = int(duration) if duration is not None else 0
        live_status = video.get("live_status")
        is_shorts = video.get("is_shorts", False) or False

        # 1. 直播相關狀態
        if live_status in ["is_live", "is_upcoming", "post_live"]:
            return "Live"
        elif live_status == "was_live":
            return "LiveArchive"

        # 2. 優先使用 is_shorts 標記（HTTP HEAD 檢查結果）
        if is_shorts:
            return "Shorts"

        # 3. 備用：duration 判斷
        if duration > 0 and duration < 60:
            return "Shorts"

        return "Videos"

    def _sanitize_filename(self, filename: str) -> str:
        """清理檔名"""
        invalid_chars = '<>:"/\\|?*'
        for char in invalid_chars:
            filename = filename.replace(char, "")
        filename = filename.strip()
        if len(filename) > 100:
            filename = filename[:100]
        return filename or "unknown"

    def build_ytdlp_command(self, task: Dict[str, Any]) -> list:
        """
        構建 yt-dlp 命令列

        注意：此方法主要用於測試，實際下載使用 YtdlpWrapper._build_command()
        """
        options = task.get("ytdlp_options", {})
        download_type = task.get("download_type", "video")

        # 向後相容：支援 category 或 output_path
        if "category" in task:
            base_path = Path(self.download_config.get("output_path", "./downloads"))
            category = task["category"]
            output_path = base_path / category
        else:
            output_path = Path(task.get("output_path", "./downloads"))

        cmd = ["yt-dlp"]

        if download_type == "audio":
            cmd.extend(["-x", "--audio-format", options.get("audio_format", "mp3")])
            cmd.extend(["--audio-quality", str(options.get("audio_quality", "192"))])
        else:
            cmd.extend(["--format", options.get("format", "bestvideo+bestaudio/best")])
            cmd.extend(
                ["--merge-output-format", options.get("merge_output_format", "mp4")]
            )

        cmd.extend(
            [
                "--output",
                str(output_path / options.get("outtmpl", "%(title)s [%(id)s].%(ext)s")),
            ]
        )
        cmd.extend(["--retries", str(options.get("retries", 3))])
        cmd.extend(["--fragment-retries", str(options.get("fragment_retries", 10))])
        cmd.extend(["--socket-timeout", str(options.get("socket_timeout", 30))])

        if options.get("writeinfojson"):
            cmd.append("--write-info-json")
        if options.get("writethumbnail"):
            cmd.append("--write-thumbnail")
        if options.get("embedthumbnail"):
            cmd.append("--embed-thumbnail")
        if options.get("writedescription"):
            cmd.append("--write-description")
        if options.get("writesubtitles"):
            cmd.append("--write-subs")
        if options.get("writeautomaticsub"):
            cmd.append("--write-auto-subs")
        if options.get("subtitleslangs"):
            cmd.extend(["--sub-langs", ",".join(options["subtitleslangs"])])
        if options.get("embedsubs"):
            cmd.append("--embed-subs")
        if options.get("embedchapters"):
            cmd.append("--embed-chapters")
        if options.get("download_archive"):
            cmd.extend(["--download-archive", options["download_archive"]])
        if options.get("ratelimit"):
            cmd.extend(["--limit-rate", str(options["ratelimit"])])

        cmd.append(task["url"])
        return cmd

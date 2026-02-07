"""
Downloader Module
下載執行模組

[6+7+8] DownloadService - 整合下載、後處理、輸出
"""

from .executor import DownloadExecutor
from .ui import DownloadUI
from .ytdlp_wrapper import YtdlpWrapper
from .progress_tracker import ProgressTracker
from .error_handler import ErrorHandler
from .completion import CompletionHandler
from .service import DownloadService
from .processor import PostProcessor
from .nfo_generator import NFOGenerator

__all__ = [
    'DownloadService',
    'DownloadExecutor',
    'DownloadUI',
    'YtdlpWrapper',
    'ProgressTracker',
    'ErrorHandler',
    'CompletionHandler',
    'PostProcessor',
    'NFOGenerator',
]

"""
[3] Watch Folder Module
監控 .watch 目錄，處理手動添加的 YouTube 連結
"""

from .observer import WatchFolderObserver, WATCH_FILES
from .parser import LinkParser
from .service import WatchFolderService

__all__ = [
    'WatchFolderService',
    'WatchFolderObserver',
    'LinkParser',
    'WATCH_FILES',
]

"""
YTAUTO V2 - 四區塊終端介面模組
使用 Textual 實現 4 個獨立更新的區塊
"""

from .terminal_app import YTAUTOApp
from .event_router import EventRouter

__all__ = ['YTAUTOApp', 'EventRouter']

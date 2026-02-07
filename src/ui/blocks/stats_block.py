"""
區塊 D：統計監控 (Statistics & Monitoring)
顯示下載統計、佇列狀態、磁碟空間、網路速度、錯誤計數、運行時間等
"""

from datetime import datetime, timedelta
from typing import Dict, Any
from textual.widgets import Static
from rich.table import Table
from rich.text import Text
from rich.console import Group


class StatsBlock(Static):
    """區塊 D：統計監控"""
    
    BORDER_TITLE = "統計監控 (Statistics)"
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.border_title = self.BORDER_TITLE
        
        # 統計數據
        self._stats = {
            'download_completed': 0,
            'download_failed': 0,
            'download_active': 0,
            'queue_pending': 0,
            'total_size': 0,  # bytes
            'errors': 0,
        }
        self._start_time = datetime.now()
    
    def on_mount(self) -> None:
        """掛載時初始化"""
        self._update_display()
        # 每 5 秒更新一次
        self.set_interval(5.0, self._update_display)
    
    def _update_display(self) -> None:
        """更新顯示內容"""
        # 計算運行時間
        runtime = datetime.now() - self._start_time
        runtime_str = str(runtime).split('.')[0]  # 移除微秒
        
        # 建立統計表格
        table = Table(show_header=False, box=None, padding=(0, 1))
        table.add_column("項目", style="cyan")
        table.add_column("數值", justify="right", style="green")
        
        table.add_row("運行時間", runtime_str)
        table.add_row("─" * 15, "─" * 10)
        table.add_row("下載完成", str(self._stats['download_completed']))
        table.add_row("下載失敗", f"[red]{self._stats['download_failed']}[/red]" if self._stats['download_failed'] > 0 else "0")
        table.add_row("進行中", str(self._stats['download_active']))
        table.add_row("佇列等待", str(self._stats['queue_pending']))
        table.add_row("─" * 15, "─" * 10)
        table.add_row("總下載量", self._format_size(self._stats['total_size']))
        table.add_row("錯誤次數", f"[red]{self._stats['errors']}[/red]" if self._stats['errors'] > 0 else "0")
        
        self.update(table)
    
    def _format_size(self, size_bytes: int) -> str:
        """格式化檔案大小"""
        if size_bytes < 1024:
            return f"{size_bytes} B"
        elif size_bytes < 1024 * 1024:
            return f"{size_bytes / 1024:.1f} KB"
        elif size_bytes < 1024 * 1024 * 1024:
            return f"{size_bytes / (1024 * 1024):.1f} MB"
        else:
            return f"{size_bytes / (1024 * 1024 * 1024):.2f} GB"
    
    def update_stats(self, key: str, value: Any) -> None:
        """
        更新統計數據
        
        Args:
            key: 統計項目
            value: 數值
        """
        if key in self._stats:
            self._stats[key] = value
            self._update_display()
    
    def increment_stat(self, key: str, amount: int = 1) -> None:
        """
        增加統計數據
        
        Args:
            key: 統計項目
            amount: 增加量
        """
        if key in self._stats:
            self._stats[key] += amount
            self._update_display()
    
    def on_download_started(self, data: dict) -> None:
        """下載開始"""
        self._stats['download_active'] += 1
        self._update_display()
    
    def on_download_completed(self, data: dict) -> None:
        """下載完成"""
        self._stats['download_completed'] += 1
        self._stats['download_active'] = max(0, self._stats['download_active'] - 1)
        
        file_size = data.get('file_size', 0)
        self._stats['total_size'] += file_size
        self._update_display()
    
    def on_download_failed(self, data: dict) -> None:
        """下載失敗"""
        self._stats['download_failed'] += 1
        self._stats['download_active'] = max(0, self._stats['download_active'] - 1)
        self._stats['errors'] += 1
        self._update_display()
    
    def on_queue_updated(self, pending: int) -> None:
        """佇列更新"""
        self._stats['queue_pending'] = pending
        self._update_display()

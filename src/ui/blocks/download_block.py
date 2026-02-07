"""
區塊 B：下載進度 (Download Progress)
顯示下載進度條、ERROR/WARNING 訊息
"""

from datetime import datetime
from typing import Dict, Any
from textual.widgets import Static
from textual.containers import Vertical
from textual.app import ComposeResult
from rich.progress import Progress, BarColumn, TextColumn, TaskID
from rich.console import Group
from rich.text import Text


class DownloadBlock(Static):
    """區塊 B：下載進度"""
    
    BORDER_TITLE = "下載進度 (Download Progress)"
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.border_title = self.BORDER_TITLE
        
        # 進度條管理
        self._progress = Progress(
            TextColumn("[cyan]{task.fields[title]:<40}"),
            BarColumn(bar_width=25, complete_style="green", finished_style="bright_green"),
            TextColumn("[bold]{task.percentage:>5.1f}%"),
        )
        self._tasks: Dict[str, TaskID] = {}  # video_id -> task_id
        
        # 訊息緩存（最多顯示 5 條）
        self._messages: list = []
        self._max_messages = 5
    
    def compose(self) -> ComposeResult:
        """組合 UI"""
        yield Static(id="download_content")
    
    def on_mount(self) -> None:
        """掛載時初始化"""
        self._update_display()
    
    def _update_display(self) -> None:
        """更新顯示內容"""
        content = self.query_one("#download_content", Static)
        
        # 組合訊息和進度條
        renderables = []
        
        # 訊息區（ERROR/WARNING）
        for msg in self._messages[-self._max_messages:]:
            renderables.append(Text.from_markup(msg))
        
        # 分隔線（如果有訊息）
        if self._messages and self._tasks:
            renderables.append(Text("─" * 50, style="dim"))
        
        # 進度條區
        if self._tasks:
            renderables.append(self._progress)
        elif not self._messages:
            renderables.append(Text("等待下載任務...", style="dim"))
        
        content.update(Group(*renderables) if renderables else "")
    
    def add_download(self, video_id: str, title: str) -> None:
        """
        新增下載任務
        
        Args:
            video_id: 影片 ID
            title: 影片標題
        """
        if video_id in self._tasks:
            return
        
        # 截斷標題
        display_title = title[:38] + ".." if len(title) > 40 else title
        
        task_id = self._progress.add_task(
            description=video_id,
            total=100,
            title=display_title
        )
        self._tasks[video_id] = task_id
        self._update_display()
    
    def update_progress(self, video_id: str, percent: float) -> None:
        """
        更新下載進度
        
        Args:
            video_id: 影片 ID
            percent: 進度百分比
        """
        if video_id not in self._tasks:
            return
        
        task_id = self._tasks[video_id]
        self._progress.update(task_id, completed=percent)
        self._update_display()
    
    def complete_download(self, video_id: str, success: bool = True) -> None:
        """
        完成下載
        
        Args:
            video_id: 影片 ID
            success: 是否成功
        """
        if video_id in self._tasks:
            task_id = self._tasks[video_id]
            self._progress.update(task_id, completed=100)
            # 延遲移除，讓用戶看到完成狀態
            self.set_timer(2.0, lambda: self._remove_task(video_id))
        
        timestamp = datetime.now().strftime("%H:%M:%S")
        if success:
            self._add_message(f"[green]✓[/green] [{timestamp}] 下載完成: {video_id}")
        else:
            self._add_message(f"[red]✗[/red] [{timestamp}] 下載失敗: {video_id}")
    
    def _remove_task(self, video_id: str) -> None:
        """移除任務"""
        if video_id in self._tasks:
            task_id = self._tasks[video_id]
            self._progress.remove_task(task_id)
            del self._tasks[video_id]
            self._update_display()
    
    def _add_message(self, message: str) -> None:
        """新增訊息"""
        self._messages.append(message)
        if len(self._messages) > self._max_messages * 2:
            self._messages = self._messages[-self._max_messages:]
        self._update_display()
    
    def write_error(self, message: str) -> None:
        """寫入錯誤訊息"""
        timestamp = datetime.now().strftime("%H:%M:%S")
        self._add_message(f"[red]✗[/red] [{timestamp}] {message}")
    
    def write_warning(self, message: str) -> None:
        """寫入警告訊息"""
        timestamp = datetime.now().strftime("%H:%M:%S")
        self._add_message(f"[yellow]⚠[/yellow] [{timestamp}] {message}")

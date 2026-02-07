"""
[SPEC 08] Download UI - 終端顯示設計
使用 rich 顯示下載進度

優化：
- 簡化進度條顯示，只顯示標題 + 進度條 + 百分比
- 啟用 redirect_stdout/stderr，讓訊息顯示在進度條上方
- 自動刷新，進度條位置固定
"""

import logging
from typing import Dict, Any
from rich.console import Console
from rich.progress import Progress, BarColumn, TextColumn
from rich.panel import Panel
from rich.table import Table

logger = logging.getLogger(__name__)


class DownloadUI:
    """下載 UI 管理器"""
    
    def __init__(self, config: Dict[str, Any]):
        """
        初始化下載 UI
        
        Args:
            config: 配置字典
        """
        self.config = config
        self.console = Console()
        
        # 創建簡化的進度條（標題 + 進度條 + 百分比）
        # 啟用 redirect_stdout/stderr，讓 ERROR/警告顯示在進度條上方
        self.progress = Progress(
            TextColumn("[cyan]{task.fields[title]:<50}", justify="left"),
            BarColumn(bar_width=30, complete_style="green", finished_style="bright_green"),
            TextColumn("[bold]{task.percentage:>5.1f}%"),
            console=self.console,
            refresh_per_second=4,  # 自動刷新，每秒 4 次
            transient=False,
            redirect_stdout=True,  # 捕獲 stdout，顯示在進度條上方
            redirect_stderr=True,  # 捕獲 stderr，顯示在進度條上方
        )
        
        self.tasks: Dict[str, int] = {}  # video_id -> task_id
        self._started = False
    
    def start(self) -> None:
        """啟動 UI"""
        if not self._started:
            self.progress.start()
            self._started = True
    
    def stop(self) -> None:
        """停止 UI"""
        if self._started:
            self.progress.stop()
            self._started = False
    
    def add_download(self, video_id: str, title: str) -> None:
        """
        添加下載到顯示
        
        Args:
            video_id: 影片 ID
            title: 影片標題
        """
        if not self._started:
            self.start()
        
        # 截斷標題
        display_title = title[:50] + "..." if len(title) > 50 else title
        
        task_id = self.progress.add_task(
            description=f"[cyan]{video_id}",
            total=100,
            title=display_title
        )
        
        self.tasks[video_id] = task_id
        logger.debug(f"[DownloadUI] Added download: {video_id}")
    
    def update_progress(self, video_id: str, progress: Dict[str, Any]) -> None:
        """
        更新下載進度
        
        Args:
            video_id: 影片 ID
            progress: 進度信息
        """
        if video_id not in self.tasks:
            return
        
        task_id = self.tasks[video_id]
        percent = progress.get('percent', 0)
        
        self.progress.update(
            task_id,
            completed=percent,
            total=100
        )
        # 自動刷新模式，不需要手動 refresh
    
    def remove_download(self, video_id: str) -> None:
        """
        移除已完成的下載
        
        Args:
            video_id: 影片 ID
        """
        if video_id in self.tasks:
            task_id = self.tasks[video_id]
            self.progress.update(task_id, completed=100)
            # 不立即移除，讓用戶看到完成狀態
            del self.tasks[video_id]
            logger.debug(f"[DownloadUI] Removed download: {video_id}")
    
    def display_summary(self, stats: Dict[str, Any]) -> None:
        """
        顯示下載摘要
        
        Args:
            stats: 統計信息
        """
        table = Table(title="下載摘要", show_header=True, header_style="bold magenta")
        
        table.add_column("項目", style="cyan")
        table.add_column("數量", justify="right", style="green")
        
        table.add_row("總任務", str(stats.get('total', 0)))
        table.add_row("已完成", str(stats.get('completed', 0)))
        table.add_row("失敗", str(stats.get('failed', 0)))
        table.add_row("跳過", str(stats.get('skipped', 0)))
        
        self.console.print(table)
    
    def display_vip_panel(self, task_or_message) -> None:
        """
        顯示 VIP 面板
        
        Args:
            task_or_message: 任務字典或消息字串
        """
        # 支援 Dict 或 str 兩種輸入
        if isinstance(task_or_message, dict):
            video_id = task_or_message.get('video_id', 'Unknown')
            title = task_or_message.get('title', 'Unknown')
            channel = task_or_message.get('channel_name', 'Unknown')
            message = f"🎬 {title}\n📺 {channel}\n🆔 {video_id}"
        else:
            message = str(task_or_message)
        
        panel = Panel(
            message,
            title="[bold red]⭐ VIP 任務[/bold red]",
            border_style="red",
            padding=(1, 2)
        )
        self.console.print(panel)
    
    def print_message(self, message: str, style: str = None) -> None:
        """
        在進度條上方顯示訊息
        
        Args:
            message: 訊息內容
            style: 樣式（如 "red", "yellow", "bold red"）
        """
        if self._started:
            # 使用 progress.console.print 確保訊息顯示在進度條上方
            self.progress.console.print(message, style=style)
        else:
            self.console.print(message, style=style)

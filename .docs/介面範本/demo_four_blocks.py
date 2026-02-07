"""
YTAUTO V2 - 四區塊終端介面示範
使用 Textual 實現 4 個獨立更新的區塊
"""

from textual.app import App, ComposeResult
from textual.containers import Container, Horizontal, Vertical
from textual.widgets import Header, Footer, Static, RichLog
from textual.reactive import reactive
from rich.panel import Panel
from rich.text import Text
import asyncio
from datetime import datetime


class BlockA(RichLog):
    """區塊 A：資料同步層"""
    
    def on_mount(self) -> None:
        """當區塊掛載時啟動模擬更新"""
        self.border_title = "區塊 A：資料同步層"
        self.set_interval(2.0, self.update_content)
    
    def update_content(self) -> None:
        """模擬資料同步的更新"""
        timestamp = datetime.now().strftime("%H:%M:%S")
        messages = [
            f"[green]✓[/green] [{timestamp}] 同步完成: 15/20 頻道",
            f"[cyan]ℹ[/cyan] [{timestamp}] 索引影片: 245 個",
            f"[yellow]⏳[/yellow] [{timestamp}] 處理中: 新增 3 個頻道",
        ]
        import random
        self.write(random.choice(messages))


class BlockB(RichLog):
    """區塊 B：下載執行層"""
    
    def on_mount(self) -> None:
        """當區塊掛載時啟動模擬更新"""
        self.border_title = "區塊 B：下載執行層"
        self.set_interval(1.5, self.update_content)
    
    def update_content(self) -> None:
        """模擬下載進度的更新"""
        timestamp = datetime.now().strftime("%H:%M:%S")
        import random
        progress = random.randint(10, 95)
        speed = random.uniform(1.0, 5.0)
        messages = [
            f"[cyan]▶[/cyan] [{timestamp}] 下載中: AI 最新發展 {progress}% | {speed:.1f}MB/s",
            f"[green]✓[/green] [{timestamp}] 完成: 台灣小吃.mp4 (125.3MB)",
            f"[yellow]⏸[/yellow] [{timestamp}] 佇列: 12 個影片等待中",
        ]
        self.write(random.choice(messages))


class BlockC(RichLog):
    """區塊 C：後處理層"""
    
    def on_mount(self) -> None:
        """當區塊掛載時啟動模擬更新"""
        self.border_title = "區塊 C：後處理層"
        self.set_interval(2.5, self.update_content)
    
    def update_content(self) -> None:
        """模擬後處理的更新"""
        timestamp = datetime.now().strftime("%H:%M:%S")
        import random
        messages = [
            f"[green]✓[/green] [{timestamp}] 重命名完成: [科技] AI發展 [20251116].mp4",
            f"[cyan]✎[/cyan] [{timestamp}] 寫入元數據: 標題, 藝術家, 日期",
            f"[yellow]📁[/yellow] [{timestamp}] 移動到: /downloads/tech/科技頻道/",
            f"[blue]CC[/blue] [{timestamp}] 處理字幕: zh-TW, zh-Hans, en",
        ]
        self.write(random.choice(messages))


class BlockD(RichLog):
    """區塊 D：監控管理層"""
    
    def on_mount(self) -> None:
        """當區塊掛載時啟動模擬更新"""
        self.border_title = "區塊 D：監控管理層"
        self.set_interval(3.0, self.update_content)
    
    def update_content(self) -> None:
        """模擬統計資訊的更新"""
        timestamp = datetime.now().strftime("%H:%M:%S")
        import random
        success = random.randint(40, 50)
        failed = random.randint(1, 5)
        speed = random.uniform(3.0, 8.0)
        messages = [
            f"[green]📊[/green] [{timestamp}] 統計: 成功 {success} 個, 失敗 {failed} 個",
            f"[cyan]⚡[/cyan] [{timestamp}] 平均速度: {speed:.1f} MB/s",
            f"[yellow]💾[/yellow] [{timestamp}] 磁碟空間: 1.2TB 可用",
            f"[blue]🧹[/blue] [{timestamp}] 清理完成: 15 個臨時檔案",
        ]
        self.write(random.choice(messages))


class YTAUTOApp(App):
    """YTAUTO V2 主應用程式"""
    
    CSS = """
    Screen {
        layout: vertical;
    }
    
    #top_container {
        height: 50%;
        layout: horizontal;
    }
    
    #bottom_container {
        height: 50%;
        layout: horizontal;
    }
    
    BlockA, BlockB, BlockC, BlockD {
        width: 50%;
        border: solid green;
        padding: 1;
    }
    
    Header {
        background: $primary;
    }
    
    Footer {
        background: $primary;
    }
    """
    
    BINDINGS = [
        ("q", "quit", "退出"),
        ("p", "pause", "暫停"),
        ("r", "resume", "繼續"),
        ("s", "stats", "統計"),
    ]
    
    def compose(self) -> ComposeResult:
        """組合 UI 元件"""
        yield Header(show_clock=True)
        
        # 上半部：區塊 A 和 B
        with Container(id="top_container"):
            yield BlockA()
            yield BlockB()
        
        # 下半部：區塊 C 和 D
        with Container(id="bottom_container"):
            yield BlockC()
            yield BlockD()
        
        yield Footer()
    
    def action_pause(self) -> None:
        """暫停動作"""
        self.notify("已暫停更新", severity="warning")
    
    def action_resume(self) -> None:
        """繼續動作"""
        self.notify("已繼續更新", severity="information")
    
    def action_stats(self) -> None:
        """顯示統計"""
        self.notify("統計資訊：成功 45 個, 失敗 3 個", severity="information")


if __name__ == "__main__":
    app = YTAUTOApp()
    app.run()

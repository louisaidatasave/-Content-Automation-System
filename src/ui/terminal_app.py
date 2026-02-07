"""
YTAUTO V2 - 四區塊終端介面主程式
使用 Textual 實現 4 個獨立更新的區塊
"""

import logging
import threading
from typing import Dict, Any, Optional, Callable
from textual.app import App, ComposeResult
from textual.containers import Container, Horizontal, Vertical
from textual.widgets import Header, Footer, Static
from textual.binding import Binding

from .blocks import SystemBlock, DownloadBlock, ProcessBlock, StatsBlock
from .event_router import EventRouter

logger = logging.getLogger(__name__)


class YTAUTOApp(App):
    """YTAUTO V2 主應用程式"""
    
    TITLE = "YTAUTO V2"
    SUB_TITLE = "YouTube 自動化下載系統"
    ENABLE_COMMAND_PALETTE = False  # 禁用命令面板
    
    CSS = """
    Screen {
        layout: vertical;
    }
    
    #main_container {
        height: 100%;
        layout: vertical;
    }
    
    #top_row {
        height: 50%;
        layout: horizontal;
    }
    
    #bottom_row {
        height: 50%;
        layout: horizontal;
    }
    
    SystemBlock {
        width: 50%;
        border: solid green;
        padding: 0 1;
        overflow-y: auto;
    }
    
    DownloadBlock {
        width: 50%;
        border: solid cyan;
        padding: 0 1;
    }
    
    ProcessBlock {
        width: 50%;
        border: solid yellow;
        padding: 0 1;
        overflow-y: auto;
    }
    
    StatsBlock {
        width: 50%;
        border: solid magenta;
        padding: 0 1;
    }
    
    Header {
        background: $primary;
    }
    
    Footer {
        background: $primary;
    }
    """
    
    BINDINGS = [
        Binding("q", "quit", "退出", show=True),
        Binding("p", "pause", "暫停", show=True),
        Binding("r", "resume", "繼續", show=True),
        Binding("s", "show_stats", "統計", show=True),
        Binding("h", "help", "說明", show=True),
    ]
    
    def __init__(
        self,
        config: Dict[str, Any],
        db: Any,
        event_bus: Any,
        thread_manager: Any,
        scheduled_checks: Any,
        start_services_func: Callable,
        shutdown_func: Callable,
    ):
        """
        初始化應用程式
        
        Args:
            config: 系統配置
            db: 資料庫實例
            event_bus: 事件匯流排
            thread_manager: 線程管理器
            scheduled_checks: 排程檢查
            start_services_func: 啟動服務函數
            shutdown_func: 關閉服務函數
        """
        super().__init__()
        
        self.config = config
        self.db = db
        self._event_bus = event_bus
        self.thread_manager = thread_manager
        self.scheduled_checks = scheduled_checks
        self._start_services_func = start_services_func
        self._shutdown_func = shutdown_func
        
        # 區塊引用
        self.block_a: Optional[SystemBlock] = None
        self.block_b: Optional[DownloadBlock] = None
        self.block_c: Optional[ProcessBlock] = None
        self.block_d: Optional[StatsBlock] = None
        
        # 事件路由器
        self.event_router: Optional[EventRouter] = None
        
        # 服務字典
        self.services: Dict[str, Any] = {}
        
        # 暫停狀態
        self._paused = False
    
    def compose(self) -> ComposeResult:
        """組合 UI 元件"""
        yield Header(show_clock=True)
        
        with Container(id="main_container"):
            # 上半部：區塊 A 和 B
            with Horizontal(id="top_row"):
                yield SystemBlock(id="block_a")
                yield DownloadBlock(id="block_b")
            
            # 下半部：區塊 C 和 D
            with Horizontal(id="bottom_row"):
                yield ProcessBlock(id="block_c")
                yield StatsBlock(id="block_d")
        
        yield Footer()
    
    def on_mount(self) -> None:
        """掛載完成後初始化"""
        # 獲取區塊引用
        self.block_a = self.query_one("#block_a", SystemBlock)
        self.block_b = self.query_one("#block_b", DownloadBlock)
        self.block_c = self.query_one("#block_c", ProcessBlock)
        self.block_d = self.query_one("#block_d", StatsBlock)
        
        # 修復 HeaderIcon tooltip bug (Textual 6.7.0 已知問題)
        # 參考: https://github.com/Textualize/textual/issues/5358
        try:
            from textual.widgets._header import HeaderIcon
            header_icon = self.query_one(HeaderIcon)
            header_icon.tooltip = None  # 強制清除 tooltip
        except Exception as e:
            logger.warning(f"[TerminalApp] Failed to clear HeaderIcon tooltip: {e}")
        
        # 初始化事件路由器
        self.event_router = EventRouter(self)
        self.event_router.start()
        
        # 在背景線程啟動服務
        self.run_worker(self._start_services_async, thread=True)
        
        logger.info("[TerminalApp] UI mounted and ready")
    
    async def _start_services_async(self) -> None:
        """在背景啟動服務"""
        try:
            # 通知 UI
            self.call_from_thread(
                lambda: self.block_a.write_log("正在啟動服務...", "info")
            )
            
            # 啟動服務
            self.services = self._start_services_func(
                self.config, 
                self.db, 
                self.thread_manager, 
                self.scheduled_checks
            )
            
            # 通知 UI
            self.call_from_thread(
                lambda: self.block_a.write_log("所有服務啟動完成", "success")
            )
            
        except Exception as e:
            logger.error(f"[TerminalApp] Failed to start services: {e}", exc_info=True)
            self.call_from_thread(
                lambda: self.block_a.write_log(f"服務啟動失敗: {e}", "error")
            )
    
    def action_quit(self) -> None:
        """退出動作"""
        self.block_a.write_log("正在關閉系統...", "warning")
        
        # 在背景線程關閉服務
        def shutdown():
            try:
                self._shutdown_func(
                    self._event_bus,
                    self.scheduled_checks,
                    self.services,
                    self.thread_manager,
                    self.db
                )
            except Exception as e:
                logger.error(f"[TerminalApp] Shutdown error: {e}")
            finally:
                self.call_from_thread(self.exit)
        
        threading.Thread(target=shutdown, daemon=True).start()
    
    def action_pause(self) -> None:
        """暫停動作"""
        self._paused = True
        self.notify("已暫停下載", severity="warning")
        self.block_a.write_log("下載已暫停", "warning")
    
    def action_resume(self) -> None:
        """繼續動作"""
        self._paused = False
        self.notify("已繼續下載", severity="information")
        self.block_a.write_log("下載已繼續", "info")
    
    def action_show_stats(self) -> None:
        """顯示統計"""
        stats = self.block_d._stats if self.block_d else {}
        msg = f"完成: {stats.get('download_completed', 0)} | 失敗: {stats.get('download_failed', 0)}"
        self.notify(msg, severity="information")
    
    def action_help(self) -> None:
        """顯示說明"""
        self.notify(
            "Q=退出 P=暫停 R=繼續 S=統計",
            severity="information",
            timeout=5
        )

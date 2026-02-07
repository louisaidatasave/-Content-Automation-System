"""
區塊 A：系統狀態 (System Status)
顯示系統啟動/停止、網路服務狀態、VPN 節點切換、配置載入等
"""

from datetime import datetime
from textual.widgets import RichLog


class SystemBlock(RichLog):
    """區塊 A：系統狀態"""
    
    BORDER_TITLE = "系統狀態 (System Status)"
    
    def on_mount(self) -> None:
        """掛載時初始化"""
        self.border_title = self.BORDER_TITLE
        self.write_log("系統初始化中...", "info")
    
    def write_log(self, message: str, level: str = "info") -> None:
        """
        寫入日誌訊息
        
        Args:
            message: 訊息內容
            level: 日誌級別 (info, warning, error, success)
        """
        timestamp = datetime.now().strftime("%H:%M:%S")
        
        if level == "error":
            styled_msg = f"[red]✗[/red] [{timestamp}] {message}"
        elif level == "warning":
            styled_msg = f"[yellow]⚠[/yellow] [{timestamp}] {message}"
        elif level == "success":
            styled_msg = f"[green]✓[/green] [{timestamp}] {message}"
        else:
            styled_msg = f"[cyan]ℹ[/cyan] [{timestamp}] {message}"
        
        self.write(styled_msg)
    
    def on_system_started(self, data: dict) -> None:
        """系統啟動事件"""
        mode = data.get('mode', 'AUTO')
        version = data.get('version', '2.0.0')
        self.write_log(f"系統啟動 | 模式: {mode} | 版本: {version}", "success")
    
    def on_system_stopping(self, data: dict) -> None:
        """系統停止事件"""
        self.write_log("系統正在關閉...", "warning")
    
    def on_config_loaded(self, data: dict) -> None:
        """配置載入事件"""
        self.write_log("配置載入完成", "success")
    
    def on_network_status(self, message: str, level: str = "info") -> None:
        """網路狀態更新"""
        self.write_log(message, level)
    
    def on_node_switched(self, data: dict) -> None:
        """節點切換事件"""
        node_name = data.get('node_name', 'Unknown')
        self.write_log(f"節點切換: {node_name}", "success")

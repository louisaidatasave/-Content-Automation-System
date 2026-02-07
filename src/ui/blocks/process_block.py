"""
區塊 C：資料處理 (Data Processing)
顯示訂閱同步、頻道索引、Watch Folder、佇列操作、後處理等
"""

from datetime import datetime
from textual.widgets import RichLog


class ProcessBlock(RichLog):
    """區塊 C：資料處理"""
    
    BORDER_TITLE = "資料處理 (Data Processing)"
    
    def on_mount(self) -> None:
        """掛載時初始化"""
        self.border_title = self.BORDER_TITLE
        self.write_log("等待處理任務...", "info")
    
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
    
    # ===== 訂閱同步事件 =====
    def on_subscription_sync_started(self, data: dict) -> None:
        """訂閱同步開始"""
        self.write_log("訂閱同步開始...", "info")
    
    def on_subscription_sync_completed(self, data: dict) -> None:
        """訂閱同步完成"""
        total = data.get('total_channels', 0)
        self.write_log(f"訂閱同步完成 | 頻道數: {total}", "success")
    
    def on_subscription_sync_failed(self, data: dict) -> None:
        """訂閱同步失敗"""
        reason = data.get('reason', 'Unknown')
        self.write_log(f"訂閱同步失敗: {reason}", "error")
    
    # ===== 索引事件 =====
    def on_index_started(self, data: dict) -> None:
        """索引開始"""
        total = data.get('total_channels', 0)
        self.write_log(f"開始索引 {total} 個頻道...", "info")
    
    def on_index_channel_completed(self, data: dict) -> None:
        """頻道索引完成"""
        name = data.get('channel_name', 'Unknown')
        new_videos = data.get('new_videos', 0)
        if new_videos > 0:
            self.write_log(f"索引完成: {name} | 新增 {new_videos} 個影片", "success")
    
    def on_index_completed(self, data: dict) -> None:
        """索引全部完成"""
        total_new = data.get('total_new_videos', 0)
        self.write_log(f"索引完成 | 總計新增 {total_new} 個影片", "success")
    
    # ===== Watch Folder 事件 =====
    def on_watch_folder_processed(self, data: dict) -> None:
        """Watch Folder 處理"""
        count = data.get('count', 0)
        file_name = data.get('file', '')
        if count > 0:
            self.write_log(f"Watch Folder: 新增 {count} 個任務 | {file_name}", "info")
    
    # ===== 佇列事件 =====
    def on_queue_task_added(self, data: dict) -> None:
        """佇列任務新增"""
        video_id = data.get('video_id', '')
        priority = data.get('priority', 0)
        if priority >= 90:
            self.write_log(f"[VIP] 新增任務: {video_id}", "warning")
        else:
            self.write_log(f"新增任務: {video_id}", "info")
    
    def on_queue_vip_detected(self, data: dict) -> None:
        """VIP 任務偵測"""
        video_id = data.get('video_id', '')
        self.write_log(f"⭐ VIP 任務偵測: {video_id}", "warning")
    
    # ===== 後處理事件 =====
    def on_process_started(self, data: dict) -> None:
        """後處理開始"""
        video_id = data.get('video_id', '')
        self.write_log(f"後處理開始: {video_id}", "info")
    
    def on_process_completed(self, data: dict) -> None:
        """後處理完成"""
        video_id = data.get('video_id', '')
        self.write_log(f"後處理完成: {video_id}", "success")
    
    def on_process_failed(self, data: dict) -> None:
        """後處理失敗"""
        video_id = data.get('video_id', '')
        error = data.get('error', 'Unknown')
        self.write_log(f"後處理失敗: {video_id} | {error}", "error")

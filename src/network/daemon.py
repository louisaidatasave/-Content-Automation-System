"""
[SPEC 02] Clash Daemon - Clash 核心守護進程
管理 Clash 進程的啟動、停止和監控

區塊結構：
    A. 初始化 - 配置載入與變數設置
    B. 內部工具 - 端口檢查、進程查找
    C. 生命週期管理 - 啟動/停止/重啟
    D. 狀態查詢 - 運行狀態、詳細資訊
    E. 背景監控 - 輸出監控執行緒
"""

import logging
import subprocess
import time
import psutil
import os
from pathlib import Path
from typing import Dict, Any, Optional
from threading import Thread

logger = logging.getLogger(__name__)


class ClashDaemon:
    """Clash 守護進程管理器"""

    # ============================================================
    # 區塊 A：初始化
    # ============================================================
    
    def __init__(self, config: Dict[str, Any]):
        """
        初始化 Clash 守護進程
        
        Args:
            config: 配置字典
        """
        self.config = config
        self.clash_config = config.get('clash', {})
        
        self.binary_path = Path(self.clash_config.get('binary_path', 'tools/bin/mihomo.exe'))
        self.config_path = Path(self.clash_config.get('config_path', 'data/network/clash_config.yaml'))
        self.log_file = Path(self.clash_config.get('log_file', 'logs/network/daemon.log'))
        
        self.process: Optional[subprocess.Popen] = None
        self.pid: Optional[int] = None
        self._monitor_thread: Optional[Thread] = None
        self._should_stop = False

    # ============================================================
    # 區塊 B：內部工具
    # ============================================================

    def _is_port_in_use(self, port: int) -> bool:
        """
        檢查端口是否被佔用
        
        Args:
            port: 端口號
            
        Returns:
            是否被佔用
        """
        import socket
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                result = s.connect_ex(('127.0.0.1', port))
                return result == 0
        except Exception as e:
            logger.debug(f"[Clash] Port check failed ({port}): {e}")
            return False
    
    def _find_existing_clash(self) -> Optional[int]:
        """
        查找已運行的 Clash 進程
        
        Returns:
            進程 PID，如果沒有則返回 None
        """
        try:
            for proc in psutil.process_iter(['name', 'pid', 'cmdline']):
                # 檢查進程名稱
                if proc.info['name'] in ['mihomo.exe', 'mihomo', 'clash.exe', 'clash']:
                    # 檢查是否使用相同的配置文件
                    cmdline = proc.info.get('cmdline') or []
                    if str(self.config_path) in ' '.join(cmdline):
                        logger.info(f"[Clash] Found running Clash process (PID: {proc.info['pid']})")
                        return proc.info['pid']
                    # 如果沒有指定配置文件，也視為可能的 Clash 進程
                    elif any('mihomo' in str(arg) or 'clash' in str(arg) for arg in cmdline):
                        logger.info(f"[Clash] Found possible Clash process (PID: {proc.info['pid']})")
                        return proc.info['pid']
        except Exception as e:
            logger.debug(f"[Clash] Failed to find process: {e}")
        
        return None
    
    # ============================================================
    # 區塊 C：生命週期管理
    # ============================================================

    def start(self) -> bool:
        """
        啟動 Clash 進程
        
        Returns:
            是否啟動成功
        """
        # 先檢查端口是否被佔用（快速檢查）
        api_port = self.clash_config.get('api', {}).get('port', 9090)
        http_port = self.clash_config.get('port', 7890)
        socks_port = self.clash_config.get('socks-port', 7891)
        
        if self._is_port_in_use(api_port):
            logger.warning(f"[Clash] Port {api_port} in use, Clash may already be running")
            # 嘗試查找已運行的進程
            existing_pid = self._find_existing_clash()
            if existing_pid:
                logger.info(f"[Clash] Using existing Clash process (PID: {existing_pid})")
                return True
            else:
                logger.warning("[Clash] Port occupied but no Clash process found, may be another program")
                return False
        
        # 再檢查是否已有自己啟動的進程
        if self.is_running():
            logger.warning("[Clash] Clash already running")
            return True
        
        if not self.binary_path.exists():
            logger.error(f"[Clash] Clash binary not found: {self.binary_path}")
            return False
        
        if not self.config_path.exists():
            logger.error(f"[Clash] Config file not found: {self.config_path}")
            return False
        
        try:
            # 確保日誌目錄存在
            self.log_file.parent.mkdir(parents=True, exist_ok=True)
            
            # 啟動 Clash 進程（隱藏窗口）
            logger.info(f"[Clash] Starting Clash core...")
            logger.info(f"[Clash] Binary: {self.binary_path}")
            logger.info(f"[Clash] Config: {self.config_path}")
            
            # Windows 隱藏窗口標誌
            CREATE_NO_WINDOW = 0x08000000
            
            self.process = subprocess.Popen(
                [str(self.binary_path), '-f', str(self.config_path)],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                creationflags=CREATE_NO_WINDOW if os.name == 'nt' else 0,
                text=True,
                bufsize=1
            )
            
            self.pid = self.process.pid
            
            # 等待啟動
            time.sleep(2)
            
            if self.is_running():
                logger.info(f"[Clash] Clash started (PID: {self.pid})")
                
                # 啟動監控線程
                self._should_stop = False
                self._monitor_thread = Thread(target=self._monitor_output, daemon=True)
                self._monitor_thread.start()
                
                return True
            else:
                logger.error("[Clash] Clash startup failed")
                return False
                
        except Exception as e:
            logger.error(f"[Clash] Startup failed: {e}")
            return False
    
    def stop(self) -> bool:
        """
        停止 Clash 進程
        
        Returns:
            是否停止成功
        """
        if not self.is_running():
            logger.warning("[Clash] Clash not running")
            return True
        
        try:
            logger.info("[Clash] Stopping Clash...")
            
            # 停止監控線程
            self._should_stop = True
            
            # 終止進程
            if self.process:
                self.process.terminate()
                
                # 等待進程結束
                try:
                    self.process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    logger.warning("[Clash] Process not responding, force killing")
                    self.process.kill()
                    self.process.wait()
            
            self.process = None
            self.pid = None
            
            logger.info("[Clash] Clash stopped")
            return True
            
        except Exception as e:
            logger.error(f"[Clash] Stop failed: {e}")
            return False
    
    def restart(self) -> bool:
        """
        重啟 Clash 進程
        
        Returns:
            是否重啟成功
        """
        logger.info("[Clash] Restarting Clash...")
        self.stop()
        time.sleep(1)
        return self.start()
    
    # ============================================================
    # 區塊 D：狀態查詢
    # ============================================================

    def is_running(self) -> bool:
        """
        檢查 Clash 是否運行（全局檢查）
        
        Returns:
            是否運行中
        """
        # 1. 檢查自己啟動的進程
        if self.process is not None:
            if self.process.poll() is None:
                # 進程還在運行
                return True
        
        # 2. 使用 psutil 檢查自己的 PID
        if self.pid:
            try:
                if psutil.pid_exists(self.pid):
                    proc = psutil.Process(self.pid)
                    if proc.is_running() and proc.status() != psutil.STATUS_ZOMBIE:
                        return True
            except:
                pass
        
        # 3. 檢查端口是否被佔用（說明有 Clash 在運行）
        api_port = self.clash_config.get('api', {}).get('port', 9090)
        if self._is_port_in_use(api_port):
            logger.debug(f"[Clash] Port {api_port} in use, Clash may be running")
            return True
        
        # 4. 全局查找 Clash 進程
        existing_pid = self._find_existing_clash()
        if existing_pid:
            logger.debug(f"[Clash] Found running Clash process (PID: {existing_pid})")
            return True
        
        return False
    
    def get_status(self) -> Dict[str, Any]:
        """
        獲取 Clash 狀態
        
        Returns:
            狀態字典
        """
        status = {
            'running': self.is_running(),
            'pid': self.pid,
            'binary': str(self.binary_path),
            'config': str(self.config_path),
        }
        
        if self.is_running() and self.pid:
            try:
                proc = psutil.Process(self.pid)
                status['cpu_percent'] = proc.cpu_percent()
                status['memory_mb'] = proc.memory_info().rss / 1024 / 1024
                status['create_time'] = proc.create_time()
            except:
                pass
        
        return status
    
    # ============================================================
    # 區塊 E：背景監控
    # ============================================================

    def _monitor_output(self) -> None:
        """監控 Clash 輸出（後台線程）"""
        if not self.process:
            return
        
        try:
            with open(self.log_file, 'a', encoding='utf-8') as log_f:
                while not self._should_stop and self.process:
                    # 使用非阻塞方式讀取
                    if self.process.stdout:
                        # 使用 select 或 poll 進行非阻塞讀取（Windows 不支援）
                        # 改用短超時的方式
                        import select
                        import sys
                        
                        # Windows 下 select 不支援 pipe，使用替代方案
                        if sys.platform == 'win32':
                            # Windows: 使用短暫 sleep 避免阻塞
                            try:
                                # 嘗試讀取，如果沒有數據會立即返回空字串
                                line = self.process.stdout.readline()
                                if line:
                                    log_f.write(line)
                                    log_f.flush()
                                    
                                    # 解析重要日誌
                                    if 'error' in line.lower():
                                        logger.warning(f"[Clash] {line.strip()}")
                                else:
                                    # 沒有數據，短暫休眠避免 CPU 空轉
                                    time.sleep(0.5)
                            except:
                                time.sleep(0.5)
                        else:
                            # Unix/Linux: 使用 select 進行非阻塞讀取
                            ready, _, _ = select.select([self.process.stdout], [], [], 0.5)
                            if ready:
                                line = self.process.stdout.readline()
                                if line:
                                    log_f.write(line)
                                    log_f.flush()
                                    
                                    # 解析重要日誌
                                    if 'error' in line.lower():
                                        logger.warning(f"[Clash] {line.strip()}")
                    else:
                        time.sleep(0.5)
                    
        except Exception as e:
            logger.error(f"[Clash] Monitor output failed: {e}")

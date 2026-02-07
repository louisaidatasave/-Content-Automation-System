"""
[SPEC 07] Resource Monitor - system資源monitor
monitoringsystem資源（disk、network、CPU、memory）
"""

import logging
import psutil
import requests
from typing import Dict, Any, Optional

logger = logging.getLogger(__name__)


class ResourceMonitor:
    """system資源monitor"""
    
    def __init__(self, config: Dict[str, Any]):
        """
        Initializing資源monitor
        
        Args:
            config: config字典
        """
        self.config = config
        
        # 閾值設置
        self.disk_warning_gb = 10
        self.disk_critical_gb = 5
        self.cpu_threshold = 80
        self.memory_threshold = 85
    
    def check_all(self) -> Dict[str, Any]:
        """
        checking所有資源
        
        Returns:
            checking結果字典
        """
        return {
            'disk': self.check_disk_space(),
            'network': self.check_network(),
            'cpu': self.check_cpu_memory(),
            'ytdlp': self.check_ytdlp_health(),
        }
    
    def check_disk_space(self) -> Dict[str, Any]:
        """
        checkingdiskspace
        
        Returns:
            disk狀態
        """
        try:
            download_path = self.config.get('download', {}).get('output_path', './downloads')
            disk = psutil.disk_usage(download_path)
            
            free_gb = disk.free / (1024 ** 3)
            
            status = 'ok'
            if free_gb < self.disk_critical_gb:
                status = 'critical'
                logger.error(f"[ResourceMonitor] ⚠️ diskspacecritically low: {free_gb:.2f} GB")
            elif free_gb < self.disk_warning_gb:
                status = 'warning'
                logger.warning(f"[ResourceMonitor] ⚠️ diskspaceinsufficient: {free_gb:.2f} GB")
            
            return {
                'status': status,
                'free_gb': free_gb,
                'total_gb': disk.total / (1024 ** 3),
                'percent': disk.percent
            }
            
        except Exception as e:
            logger.error(f"[ResourceMonitor] checkingdiskspacefailed: {e}")
            return {'status': 'error', 'error': str(e)}
    
    def check_network(self) -> Dict[str, Any]:
        """
        checkingnetwork連線
        
        Returns:
            network狀態
        """
        try:
            test_url = self.config.get('network', {}).get('test_url', 'https://www.youtube.com')
            
            response = requests.get(test_url, timeout=10)
            
            if response.status_code == 200:
                return {'status': 'ok', 'url': test_url}
            else:
                logger.warning(f"[ResourceMonitor] networkconnection error: {response.status_code}")
                return {'status': 'warning', 'code': response.status_code}
                
        except Exception as e:
            logger.error(f"[ResourceMonitor] networkconnection failed: {e}")
            return {'status': 'error', 'error': str(e)}
    
    def check_cpu_memory(self) -> Dict[str, Any]:
        """
        checking CPU 和memory
        
        Returns:
            CPU/memory狀態
        """
        try:
            cpu_percent = psutil.cpu_percent(interval=1)
            memory = psutil.virtual_memory()
            
            status = 'ok'
            if cpu_percent > self.cpu_threshold or memory.percent > self.memory_threshold:
                status = 'warning'
                logger.warning(
                    f"[ResourceMonitor] System load too high: "
                    f"CPU={cpu_percent}%, Memory={memory.percent}%"
                )
            
            return {
                'status': status,
                'cpu_percent': cpu_percent,
                'memory_percent': memory.percent,
                'memory_available_gb': memory.available / (1024 ** 3)
            }
            
        except Exception as e:
            logger.error(f"[ResourceMonitor] checking CPU/memoryfailed: {e}")
            return {'status': 'error', 'error': str(e)}
    
    def check_ytdlp_health(self) -> Dict[str, Any]:
        """
        checking yt-dlp healthy狀態
        
        Returns:
            yt-dlp 狀態
        """
        try:
            import subprocess
            
            result = subprocess.run(
                ['yt-dlp', '--version'],
                capture_output=True,
                text=True,
                timeout=5
            )
            
            if result.returncode == 0:
                version = result.stdout.strip()
                return {'status': 'ok', 'version': version}
            else:
                return {'status': 'error', 'error': 'yt-dlp not working'}
                
        except FileNotFoundError:
            logger.error("[ResourceMonitor] yt-dlp not installed")
            return {'status': 'error', 'error': 'yt-dlp not found'}
        except Exception as e:
            logger.error(f"[ResourceMonitor] checking yt-dlp failed: {e}")
            return {'status': 'error', 'error': str(e)}
    
    def is_healthy(self) -> bool:
        """
        判斷system是否healthy
        
        Returns:
            是否healthy
        """
        results = self.check_all()
        
        # checking是否有 critical 或 error 狀態
        for check_name, result in results.items():
            status = result.get('status', 'error')
            if status in ['critical', 'error']:
                logger.warning(f"[ResourceMonitor] systemunhealthy: {check_name} = {status}")
                return False
        
        return True

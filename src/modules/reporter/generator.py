"""
[SPEC 10] Report Generator - reportgenerating器
generating JSON/CSV 格式的執linesreport
"""

import logging
import json
import csv
from pathlib import Path
from typing import Dict, Any
from datetime import datetime
from rich.table import Table
from rich.console import Console

logger = logging.getLogger(__name__)


class ReportGenerator:
    """reportgenerating器"""
    
    def __init__(self, config: Dict[str, Any], database):
        """
        Initializingreportgenerating器
        
        Args:
            config: config字典
            database: database實例
        """
        self.config = config
        self.db = database
        self.report_dir = Path('reports')
        self.report_dir.mkdir(exist_ok=True)
        
        self.console = Console()
    
    def generate_execution_report(self, stats: Dict[str, Any]) -> Dict[str, Any]:
        """
        generating執linesreport
        
        Args:
            stats: stats數據
            
        Returns:
            report字典
        """
        report = {
            'execution_id': datetime.now().strftime('%Y%m%d_%H%M%S'),
            'start_time': stats.get('start_time', datetime.now().isoformat()),
            'end_time': datetime.now().isoformat(),
            'summary': {
                'total_tasks': stats.get('total', 0),
                'completed': stats.get('completed', 0),
                'failed': stats.get('failed', 0),
                'skipped': stats.get('skipped', 0),
            },
            'performance': {
                'avg_download_speed': stats.get('avg_speed', 0),
                'total_size_mb': stats.get('total_size', 0),
            }
        }
        
        # saving JSON report
        self.save_json_report(report)
        
        # 顯示終端摘要
        self.display_summary(report)
        
        return report
    
    def save_json_report(self, report: Dict[str, Any]) -> None:
        """
        saving JSON report
        
        Args:
            report: report字典
        """
        filename = f"execution_{report['execution_id']}.json"
        filepath = self.report_dir / 'execution' / filename
        filepath.parent.mkdir(exist_ok=True)
        
        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
        
        logger.info(f"[Reporter] ✓ JSON reportsaved: {filename}")
    
    def save_csv_report(self, data: list, filename: str) -> None:
        """
        saving CSV report
        
        Args:
            data: 數據列表
            filename: 文件名
        """
        if not data:
            return
        
        filepath = self.report_dir / filename
        
        with open(filepath, 'w', encoding='utf-8', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=data[0].keys())
            writer.writeheader()
            writer.writerows(data)
        
        logger.info(f"[Reporter] ✓ CSV reportsaved: {filename}")
    
    def display_summary(self, report: Dict[str, Any]) -> None:
        """
        顯示終端摘要
        
        Args:
            report: report字典
        """
        table = Table(title="執lines摘要", show_header=True, header_style="bold magenta")
        
        table.add_column("項目", style="cyan")
        table.add_column("數值", justify="right", style="green")
        
        summary = report['summary']
        table.add_row("總task", str(summary['total_tasks']))
        table.add_row("已completed", str(summary['completed']))
        table.add_row("failed", str(summary['failed']))
        table.add_row("跳過", str(summary['skipped']))
        
        self.console.print(table)

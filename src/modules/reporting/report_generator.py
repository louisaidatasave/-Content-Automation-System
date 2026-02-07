"""
[SPEC 08.1] 報告生成器
生成執行報告：JSON、CSV、終端摘要

功能：
- JSON 執行報告
- CSV 報告（可選）
- 終端摘要顯示
"""

import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, List, Optional

logger = logging.getLogger(__name__)


class ReportGenerator:
    """報告生成器"""
    
    def __init__(self, config: Dict[str, Any], database):
        """
        初始化報告生成器
        
        Args:
            config: 配置字典
            database: 資料庫實例
        """
        self.config = config
        self.db = database
        
        # 報告配置
        self.report_config = config.get('reporting', {})
        self.output_dir = Path(self.report_config.get('output_dir', './reports'))
        self.output_dir.mkdir(parents=True, exist_ok=True)
        
        logger.info("[ReportGenerator] Initialized")
    
    def generate_session_report(self, session_stats: Dict[str, Any]) -> Dict[str, Any]:
        """
        生成執行階段報告
        
        Args:
            session_stats: 執行統計
            
        Returns:
            報告資料
        """
        try:
            timestamp = datetime.now()
            
            report = {
                'report_type': 'session',
                'generated_at': timestamp.isoformat(),
                'session': {
                    'start_time': session_stats.get('start_time'),
                    'end_time': timestamp.isoformat(),
                    'duration_seconds': session_stats.get('duration', 0)
                },
                'statistics': {
                    'total_tasks': session_stats.get('total', 0),
                    'completed': session_stats.get('completed', 0),
                    'failed': session_stats.get('failed', 0),
                    'skipped': session_stats.get('skipped', 0),
                    'retried': session_stats.get('retried', 0)
                },
                'downloads': session_stats.get('downloads', []),
                'errors': session_stats.get('errors', [])
            }
            
            # 計算成功率
            total = report['statistics']['total_tasks']
            if total > 0:
                report['statistics']['success_rate'] = round(
                    report['statistics']['completed'] / total * 100, 2
                )
            else:
                report['statistics']['success_rate'] = 0
            
            # 儲存 JSON 報告
            report_file = self._save_json_report(report, timestamp)
            report['report_file'] = report_file
            
            logger.info(f"[ReportGenerator] ✓ Session report generated: {report_file}")
            return report
            
        except Exception as e:
            logger.error(f"[ReportGenerator] Failed to generate session report: {e}")
            return {'error': str(e)}
    
    def generate_daily_report(self, date: Optional[str] = None) -> Dict[str, Any]:
        """
        生成每日報告
        
        Args:
            date: 日期（YYYY-MM-DD），預設今天
            
        Returns:
            報告資料
        """
        try:
            if not date:
                date = datetime.now().strftime('%Y-%m-%d')
            
            # 從資料庫查詢當日統計
            stats = self._get_daily_stats(date)
            downloads = self._get_daily_downloads(date)
            
            report = {
                'report_type': 'daily',
                'date': date,
                'generated_at': datetime.now().isoformat(),
                'statistics': stats,
                'downloads': downloads
            }
            
            # 儲存報告
            timestamp = datetime.strptime(date, '%Y-%m-%d')
            report_file = self._save_json_report(report, timestamp, prefix='daily')
            report['report_file'] = report_file
            
            logger.info(f"[ReportGenerator] ✓ Daily report generated: {report_file}")
            return report
            
        except Exception as e:
            logger.error(f"[ReportGenerator] Failed to generate daily report: {e}")
            return {'error': str(e)}
    
    def _get_daily_stats(self, date: str) -> Dict[str, Any]:
        """
        獲取每日統計
        
        Args:
            date: 日期
            
        Returns:
            統計資料
        """
        try:
            # 查詢完成數
            completed = self.db.fetchone(
                """SELECT COUNT(*) as count FROM download_queue 
                   WHERE status = 'completed' AND DATE(completed_at) = ?""",
                (date,)
            )
            
            # 查詢失敗數
            failed = self.db.fetchone(
                """SELECT COUNT(*) as count FROM download_queue 
                   WHERE status = 'failed' AND DATE(added_at) = ?""",
                (date,)
            )
            
            # 查詢總下載大小
            total_size = self.db.fetchone(
                """SELECT SUM(file_size) as total FROM download_queue 
                   WHERE status = 'completed' AND DATE(completed_at) = ?""",
                (date,)
            )
            
            return {
                'completed': completed['count'] if completed else 0,
                'failed': failed['count'] if failed else 0,
                'total_size_bytes': total_size['total'] if total_size and total_size['total'] else 0
            }
            
        except Exception as e:
            logger.debug(f"[ReportGenerator] Failed to get daily stats: {e}")
            return {'completed': 0, 'failed': 0, 'total_size_bytes': 0}
    
    def _get_daily_downloads(self, date: str) -> List[Dict[str, Any]]:
        """
        獲取每日下載列表
        
        Args:
            date: 日期
            
        Returns:
            下載列表
        """
        try:
            results = self.db.fetchall(
                """SELECT dq.video_id, va.title, va.channel_id, dq.status, dq.file_size, dq.final_path
                   FROM download_queue dq
                   JOIN video_archive va ON dq.video_id = va.video_id
                   WHERE DATE(dq.completed_at) = ? OR DATE(dq.added_at) = ?
                   ORDER BY dq.completed_at DESC""",
                (date, date)
            )
            
            return [dict(row) for row in results] if results else []
            
        except Exception as e:
            logger.debug(f"[ReportGenerator] Failed to get daily downloads: {e}")
            return []
    
    def _save_json_report(
        self, 
        report: Dict[str, Any], 
        timestamp: datetime,
        prefix: str = 'session'
    ) -> str:
        """
        儲存 JSON 報告
        
        Args:
            report: 報告資料
            timestamp: 時間戳
            prefix: 檔名前綴
            
        Returns:
            報告檔案路徑
        """
        filename = f"{prefix}_report_{timestamp.strftime('%Y%m%d_%H%M%S')}.json"
        filepath = self.output_dir / filename
        
        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
        
        return str(filepath)
    
    def generate_csv_report(self, date: Optional[str] = None) -> Optional[str]:
        """
        生成 CSV 報告
        
        Args:
            date: 日期
            
        Returns:
            CSV 檔案路徑
        """
        try:
            import csv
            
            if not date:
                date = datetime.now().strftime('%Y-%m-%d')
            
            downloads = self._get_daily_downloads(date)
            if not downloads:
                return None
            
            filename = f"downloads_{date}.csv"
            filepath = self.output_dir / filename
            
            with open(filepath, 'w', newline='', encoding='utf-8-sig') as f:
                writer = csv.DictWriter(f, fieldnames=downloads[0].keys())
                writer.writeheader()
                writer.writerows(downloads)
            
            logger.info(f"[ReportGenerator] ✓ CSV report generated: {filepath}")
            return str(filepath)
            
        except Exception as e:
            logger.error(f"[ReportGenerator] Failed to generate CSV report: {e}")
            return None
    
    def print_summary(self, stats: Dict[str, Any]) -> None:
        """
        在終端顯示摘要
        
        Args:
            stats: 統計資料
        """
        print("\n" + "=" * 50)
        print("📊 YTAUTO 執行摘要")
        print("=" * 50)
        print(f"  總任務數: {stats.get('total', 0)}")
        print(f"  ✅ 完成: {stats.get('completed', 0)}")
        print(f"  ❌ 失敗: {stats.get('failed', 0)}")
        print(f"  ⏭️  跳過: {stats.get('skipped', 0)}")
        print(f"  🔄 重試: {stats.get('retried', 0)}")
        
        total = stats.get('total', 0)
        if total > 0:
            success_rate = stats.get('completed', 0) / total * 100
            print(f"  📈 成功率: {success_rate:.1f}%")
        
        print("=" * 50 + "\n")

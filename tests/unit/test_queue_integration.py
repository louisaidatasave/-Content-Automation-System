"""
QueueManager 整合測試
測試區塊 [3][4][5] 的連接：QueueManager + TaskBuilder + Executor
"""

import pytest
import sys
from pathlib import Path
from unittest.mock import Mock, MagicMock, patch

# 添加專案路徑
sys.path.insert(0, str(Path(__file__).parent.parent.parent / 'src'))

from modules.queue.manager import QueueManager
from modules.queue.task_builder import TaskBuilder


# 測試用配置
MOCK_CONFIG = {
    'download': {
        'output_path': './downloads',
        'max_concurrent': 3,
        'format': 'bestvideo+bestaudio/best',
        'merge_output_format': 'mp4',
        'retries': 3,
        'fragment_retries': 10,
        'socket_timeout': 30,
        'archive_file': './data/download_archive.txt'
    },
    'paths': {
        'config_dir': './config'
    }
}

MOCK_CHANNELS_CONFIG = {
    'categories': [
        {
            'name': '科技與AI',
            'priority': 80,
            'channels': [
                {'channel_id': 'UC_tech_001', 'name': '科技頻道'}
            ]
        },
        {
            'name': '音樂',
            'priority': 60,
            'preset': 'music',
            'channels': [
                {'channel_id': 'UC_music_001', 'name': '音樂頻道'}
            ]
        }
    ]
}

MOCK_PRESETS_CONFIG = {
    'presets': {
        'tv_show': {
            'download_type': 'video',
            'format': 'bestvideo[height<=1080]+bestaudio/best',
            'merge_output_format': 'mp4',
            'output_template': '{channel}/{title}',
            'metadata': {'embed_thumbnail': True},
            'post_process': {'organize_by': 'channel'}
        },
        'music': {
            'download_type': 'audio',
            'format': 'bestaudio/best',
            'audio_codec': 'mp3',
            'audio_quality': '192',
            'output_template': '{channel}/{title}',
            'metadata': {'embed_thumbnail': True},
            'post_process': {'organize_by': 'flat'}
        }
    },
    'category_presets': {
        '科技與AI': 'tv_show',
        '音樂': 'music'
    },
    'defaults': {
        'preset': 'tv_show'
    }
}


class TestQueueManagerIntegration:
    """QueueManager 整合測試"""
    
    @pytest.fixture
    def mock_database(self):
        """建立 Mock 資料庫"""
        db = Mock()
        db.fetchall = Mock(return_value=[])
        db.fetchone = Mock(return_value=None)
        db.execute = Mock()
        db.connect = Mock(return_value=Mock(commit=Mock()))
        return db
    
    @pytest.fixture
    def mock_executor(self):
        """建立 Mock 執行器"""
        executor = Mock()
        executor.active_downloads = {}
        executor.submit_download = Mock(return_value=Mock())
        return executor
    
    @pytest.fixture
    def queue_manager(self, mock_database):
        """建立 QueueManager 實例（使用 patch 避免實際載入配置）"""
        with patch.object(QueueManager, '_init_task_builder'):
            qm = QueueManager(MOCK_CONFIG, mock_database)
            # 手動設定 TaskBuilder
            qm._task_builder = TaskBuilder(
                config=MOCK_CONFIG,
                channels_config=MOCK_CHANNELS_CONFIG,
                presets_config=MOCK_PRESETS_CONFIG
            )
            return qm
    
    def test_init(self, queue_manager):
        """測試初始化"""
        assert queue_manager is not None
        assert queue_manager.max_workers == 3
        assert queue_manager._task_builder is not None
    
    def test_set_executor(self, queue_manager, mock_executor):
        """測試設定執行器"""
        queue_manager.set_executor(mock_executor)
        assert queue_manager._executor == mock_executor
    
    def test_poll_queue_no_executor(self, queue_manager):
        """測試無執行器時輪詢"""
        queue_manager._executor = None
        queue_manager.poll_queue()
        # 應該直接返回，不會報錯
    
    def test_poll_queue_no_pending_tasks(self, queue_manager, mock_executor, mock_database):
        """測試無待處理任務時輪詢"""
        queue_manager.set_executor(mock_executor)
        mock_database.fetchall.return_value = []
        
        queue_manager.poll_queue()
        
        # 不應該呼叫 submit_download
        mock_executor.submit_download.assert_not_called()
    
    def test_poll_queue_with_pending_tasks(self, queue_manager, mock_executor, mock_database):
        """測試有待處理任務時輪詢"""
        queue_manager.set_executor(mock_executor)
        
        # 模擬待處理任務
        mock_database.fetchall.return_value = [
            {
                'queue_id': 1,
                'video_id': 'test_video_001',
                'priority': 80,
                'source': 'auto',
                'added_at': '2025-11-28 10:00:00',
                'title': '測試影片',
                'channel_id': 'UC_tech_001',
                'channel_name': '科技頻道',
                'duration': 600,
                'upload_date': '2025-11-27'
            }
        ]
        
        queue_manager.poll_queue()
        
        # 應該呼叫 submit_download
        mock_executor.submit_download.assert_called_once()
        
        # 檢查提交的任務
        submitted_task = mock_executor.submit_download.call_args[0][0]
        assert submitted_task['video_id'] == 'test_video_001'
        assert submitted_task['download_type'] == 'video'
        assert submitted_task['preset_name'] == 'tv_show'
    
    def test_poll_queue_audio_task(self, queue_manager, mock_executor, mock_database):
        """測試音訊任務處理"""
        queue_manager.set_executor(mock_executor)
        
        # 模擬音樂頻道的任務
        mock_database.fetchall.return_value = [
            {
                'queue_id': 2,
                'video_id': 'music_video_001',
                'priority': 60,
                'source': 'auto',
                'added_at': '2025-11-28 10:00:00',
                'title': '測試音樂',
                'channel_id': 'UC_music_001',
                'channel_name': '音樂頻道',
                'duration': 300,
                'upload_date': '2025-11-27'
            }
        ]
        
        queue_manager.poll_queue()
        
        # 檢查提交的任務是音訊模式
        submitted_task = mock_executor.submit_download.call_args[0][0]
        assert submitted_task['video_id'] == 'music_video_001'
        assert submitted_task['download_type'] == 'audio'
        assert submitted_task['preset_name'] == 'music'
    
    def test_poll_queue_respects_max_workers(self, queue_manager, mock_executor, mock_database):
        """測試遵守最大並行數限制"""
        queue_manager.set_executor(mock_executor)
        
        # 模擬已有 3 個活躍下載（達到上限）
        mock_executor.active_downloads = {'v1': Mock(), 'v2': Mock(), 'v3': Mock()}
        
        mock_database.fetchall.return_value = [
            {'queue_id': 1, 'video_id': 'test', 'priority': 80, 'source': 'auto',
             'title': 'Test', 'channel_id': 'UC_test', 'channel_name': 'Test'}
        ]
        
        queue_manager.poll_queue()
        
        # 不應該提交新任務
        mock_executor.submit_download.assert_not_called()
    
    def test_process_and_submit_task_adds_metadata(self, queue_manager, mock_executor):
        """測試任務處理會添加元數據"""
        queue_manager.set_executor(mock_executor)
        
        video_info = {
            'queue_id': 1,
            'video_id': 'test123',
            'priority': 80,
            'source': 'vip',
            'channel_id': 'UC_tech_001',
            'channel_name': '科技頻道',
            'title': '測試'
        }
        
        result = queue_manager._process_and_submit_task(video_info)
        
        assert result == True
        submitted_task = mock_executor.submit_download.call_args[0][0]
        assert submitted_task['source'] == 'vip'
        assert submitted_task['priority'] == 80
        assert submitted_task['queue_id'] == 1
    
    def test_get_pending_tasks_query(self, queue_manager, mock_database):
        """測試獲取待處理任務的查詢"""
        mock_database.fetchall.return_value = []
        
        queue_manager.get_pending_tasks(limit=5)
        
        # 檢查 SQL 查詢
        call_args = mock_database.fetchall.call_args[0][0]
        assert 'download_queue' in call_args
        assert 'ORDER BY q.priority DESC' in call_args
        assert 'LIMIT 5' in call_args


class TestQueueManagerStats:
    """QueueManager 統計功能測試"""
    
    @pytest.fixture
    def mock_database(self):
        db = Mock()
        return db
    
    @pytest.fixture
    def queue_manager(self, mock_database):
        with patch.object(QueueManager, '_init_task_builder'):
            return QueueManager(MOCK_CONFIG, mock_database)
    
    def test_get_queue_stats(self, queue_manager, mock_database):
        """測試獲取佇列統計"""
        mock_database.fetchone.side_effect = [
            {'count': 10},  # pending
            {'count': 2},   # processing
            {'count': 100}, # completed
            {'count': 5}    # failed
        ]
        
        stats = queue_manager.get_queue_stats()
        
        assert stats['pending'] == 10
        assert stats['processing'] == 2
        assert stats['completed'] == 100
        assert stats['failed'] == 5


if __name__ == '__main__':
    pytest.main([__file__, '-v'])

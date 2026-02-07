"""
TaskBuilder 單元測試
測試區塊 5.6 的 Preset 選擇邏輯和任務生成
"""

import pytest
import sys
from pathlib import Path

# 添加專案路徑
sys.path.insert(0, str(Path(__file__).parent.parent.parent / 'src'))

from modules.queue.task_builder import TaskBuilder


# 測試用配置
MOCK_CONFIG = {
    'download': {
        'output_path': './downloads',
        'format': 'bestvideo+bestaudio/best',
        'merge_output_format': 'mp4',
        'retries': 3,
        'fragment_retries': 10,
        'socket_timeout': 30,
        'archive_file': './data/download_archive.txt'
    }
}

MOCK_CHANNELS_CONFIG = {
    'categories': [
        {
            'name': '科技與AI',
            'priority': 80,
            'preset': 'tv_show',
            'channels': [
                {'channel_id': 'UC_tech_001', 'name': '科技頻道', 'preset': None},
                {'channel_id': 'UC_tech_002', 'name': '科技頻道2', 'preset': 'high_quality'}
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
            'output_template': '{channel}/Season {year}/{title}',
            'metadata': {'embed_thumbnail': True, 'embed_subs': True, 'sub_langs': ['zh-TW', 'en']},
            'post_process': {'organize_by': 'tvshow'}
        },
        'music': {
            'download_type': 'audio',
            'format': 'bestaudio/best',
            'audio_codec': 'mp3',
            'audio_quality': '192',
            'output_template': '{channel}/{title}',
            'metadata': {'embed_thumbnail': True},
            'post_process': {'organize_by': 'flat'}
        },
        'high_quality': {
            'download_type': 'video',
            'format': 'bestvideo[height<=2160]+bestaudio/best',
            'merge_output_format': 'mp4',
            'output_template': '{channel}/[4K] {title}',
            'metadata': {'embed_thumbnail': True, 'embed_subs': True},
            'post_process': {'organize_by': 'channel'}
        }
    },
    'category_presets': {
        '科技與AI': 'tv_show',
        '音樂': 'music',
        'default': 'tv_show'
    },
    'defaults': {
        'preset': 'tv_show',
        'download_type': 'video'
    }
}


class TestTaskBuilder:
    """TaskBuilder 測試類"""
    
    @pytest.fixture
    def task_builder(self):
        """建立 TaskBuilder 實例"""
        return TaskBuilder(
            config=MOCK_CONFIG,
            channels_config=MOCK_CHANNELS_CONFIG,
            presets_config=MOCK_PRESETS_CONFIG
        )
    
    def test_init(self, task_builder):
        """測試初始化"""
        assert task_builder is not None
        assert len(task_builder._channel_category_cache) == 3
    
    def test_get_preset_for_video_channel_level(self, task_builder):
        """測試頻道級 preset 選擇"""
        video = {'video_id': 'test123', 'channel_id': 'UC_tech_002'}
        preset = task_builder.get_preset_for_video(video)
        assert preset == 'high_quality'
    
    def test_get_preset_for_video_category_level(self, task_builder):
        """測試分類級 preset 選擇"""
        video = {'video_id': 'test123', 'channel_id': 'UC_tech_001'}
        preset = task_builder.get_preset_for_video(video)
        assert preset == 'tv_show'
    
    def test_get_preset_for_video_music_category(self, task_builder):
        """測試音樂分類 preset 選擇"""
        video = {'video_id': 'test123', 'channel_id': 'UC_music_001'}
        preset = task_builder.get_preset_for_video(video)
        assert preset == 'music'
    
    def test_get_preset_for_video_unknown_channel(self, task_builder):
        """測試未知頻道使用預設 preset"""
        video = {'video_id': 'test123', 'channel_id': 'UC_unknown'}
        preset = task_builder.get_preset_for_video(video)
        assert preset == 'tv_show'
    
    def test_build_video_task(self, task_builder):
        """測試影片任務生成"""
        video = {
            'video_id': 'abc123',
            'channel_id': 'UC_tech_001',
            'channel_name': '科技頻道',
            'title': '測試影片'
        }
        task = task_builder.build_download_task(video)
        
        assert task['video_id'] == 'abc123'
        assert task['download_type'] == 'video'
        assert task['preset_name'] == 'tv_show'
        assert 'ytdlp_options' in task
        assert task['ytdlp_options']['format'] == 'bestvideo[height<=1080]+bestaudio/best'
    
    def test_build_audio_task(self, task_builder):
        """測試音訊任務生成"""
        video = {
            'video_id': 'xyz789',
            'channel_id': 'UC_music_001',
            'channel_name': '音樂頻道',
            'title': '測試音樂'
        }
        task = task_builder.build_download_task(video)
        
        assert task['video_id'] == 'xyz789'
        assert task['download_type'] == 'audio'
        assert task['preset_name'] == 'music'
        assert task['ytdlp_options']['extract_audio'] == True
        assert task['ytdlp_options']['audio_format'] == 'mp3'
    
    def test_output_template_conversion(self, task_builder):
        """測試輸出模板轉換"""
        preset = {'output_template': '{channel}/Season {year}/{title}'}
        video = {'video_id': 'test', 'channel_id': 'UC_test'}
        
        template = task_builder._build_output_template(video, preset)
        
        assert '%(channel)s' in template
        assert '%(upload_date>%Y)s' in template
        assert '%(title)s' in template
        assert '[%(id)s]' in template
    
    def test_sanitize_filename(self, task_builder):
        """測試檔名清理"""
        dirty_name = 'Test<>:"/\\|?*Channel'
        clean_name = task_builder._sanitize_filename(dirty_name)
        
        assert '<' not in clean_name
        assert '>' not in clean_name
        assert ':' not in clean_name
        assert clean_name == 'TestChannel'
    
    def test_build_ytdlp_command_video(self, task_builder):
        """測試影片模式命令生成"""
        task = {
            'video_id': 'test123',
            'url': 'https://www.youtube.com/watch?v=test123',
            'category': 'test',
            'download_type': 'video',
            'ytdlp_options': {
                'format': 'bestvideo+bestaudio/best',
                'merge_output_format': 'mp4',
                'outtmpl': '%(title)s [%(id)s].%(ext)s',
                'retries': 3,
                'fragment_retries': 10,
                'socket_timeout': 30,
                'writeinfojson': True
            }
        }
        cmd = task_builder.build_ytdlp_command(task)
        
        assert 'yt-dlp' in cmd
        assert '--format' in cmd
        assert '--merge-output-format' in cmd
        assert 'mp4' in cmd
    
    def test_build_ytdlp_command_audio(self, task_builder):
        """測試音訊模式命令生成"""
        task = {
            'video_id': 'test123',
            'url': 'https://www.youtube.com/watch?v=test123',
            'category': 'test',
            'download_type': 'audio',
            'ytdlp_options': {
                'extract_audio': True,
                'audio_format': 'mp3',
                'audio_quality': '192',
                'outtmpl': '%(title)s [%(id)s].%(ext)s',
                'retries': 3,
                'fragment_retries': 10,
                'socket_timeout': 30
            }
        }
        cmd = task_builder.build_ytdlp_command(task)
        
        assert 'yt-dlp' in cmd
        assert '-x' in cmd
        assert '--audio-format' in cmd
        assert 'mp3' in cmd


if __name__ == '__main__':
    pytest.main([__file__, '-v'])

"""
測試 SponsorBlock 和 throttled_rate 整合
驗證區塊 6.7.8 優化修正
"""

import pytest
import sys
from pathlib import Path

# 添加 src 到路徑
sys.path.insert(0, str(Path(__file__).parent.parent.parent / 'src'))


class TestSponsorBlockIntegration:
    """測試 SponsorBlock 整合"""
    
    @pytest.fixture
    def sample_config(self):
        return {
            'download': {
                'output_path': './downloads',
                'retries': 3,
                'fragment_retries': 10,
                'socket_timeout': 30,
                'throttled_rate': '500K',
                'archive_file': './data/download_archive.txt'
            }
        }
    
    @pytest.fixture
    def sample_presets(self):
        return {
            'presets': {
                'tv_show': {
                    'download_type': 'video',
                    'format': 'bestvideo+bestaudio/best',
                    'merge_output_format': 'mp4',
                    'sponsorblock': 'sponsor,selfpromo',
                    'output_template': '{channel}/{title}',
                    'metadata': {
                        'embed_thumbnail': True,
                        'embed_chapters': True,
                        'embed_subs': True,
                        'write_info_json': True,
                        'write_description': True,
                        'sub_langs': ['zh-TW', 'zh-Hans', 'en']
                    },
                    'post_process': {
                        'generate_nfo': True,
                        'organize_by': 'tvshow'
                    }
                },
                'music': {
                    'download_type': 'audio',
                    'format': 'bestaudio/best',
                    'audio_codec': 'mp3',
                    'audio_quality': '192',
                    'sponsorblock': None,  # 音樂不需要
                    'output_template': '{channel}/{title}',
                    'metadata': {
                        'embed_thumbnail': True,
                        'write_info_json': True
                    }
                },
                'podcast': {
                    'download_type': 'audio',
                    'format': 'bestaudio/best',
                    'audio_codec': 'm4a',
                    'audio_quality': '128',
                    'sponsorblock': 'sponsor,selfpromo,interaction',
                    'output_template': '{channel}/{upload_date} - {title}',
                    'metadata': {
                        'embed_thumbnail': True,
                        'write_info_json': True
                    }
                }
            },
            'category_presets': {
                '音樂': 'music',
                '播客': 'podcast',
                'default': 'tv_show'
            },
            'defaults': {
                'preset': 'tv_show',
                'download_type': 'video'
            }
        }
    
    @pytest.fixture
    def sample_channels(self):
        return {
            'categories': []
        }
    
    def test_video_task_has_sponsorblock(self, sample_config, sample_presets, sample_channels):
        """測試影片任務包含 SponsorBlock 選項"""
        from modules.queue.task_builder import TaskBuilder
        
        builder = TaskBuilder(sample_config, sample_channels, sample_presets)
        
        video = {
            'video_id': 'test123',
            'title': 'Test Video',
            'channel_id': 'UC123',
            'channel_name': 'Test Channel'
        }
        
        task = builder.build_download_task(video)
        
        # 驗證 sponsorblock_remove 存在
        assert 'sponsorblock_remove' in task['ytdlp_options']
        assert task['ytdlp_options']['sponsorblock_remove'] == 'sponsor,selfpromo'
    
    def test_video_task_has_throttled_rate(self, sample_config, sample_presets, sample_channels):
        """測試影片任務包含 throttled_rate 選項"""
        from modules.queue.task_builder import TaskBuilder
        
        builder = TaskBuilder(sample_config, sample_channels, sample_presets)
        
        video = {
            'video_id': 'test123',
            'title': 'Test Video',
            'channel_id': 'UC123',
            'channel_name': 'Test Channel'
        }
        
        task = builder.build_download_task(video)
        
        # 驗證 throttled_rate 存在
        assert 'throttled_rate' in task['ytdlp_options']
        assert task['ytdlp_options']['throttled_rate'] == '500K'
    
    def test_music_task_no_sponsorblock(self, sample_config, sample_presets, sample_channels):
        """測試音樂任務不包含 SponsorBlock（因為設為 null）"""
        from modules.queue.task_builder import TaskBuilder
        
        # 設定頻道為音樂分類
        sample_channels['categories'] = [{
            'name': '音樂',
            'preset': 'music',
            'channels': [{'channel_id': 'UC_MUSIC', 'name': 'Music Channel'}]
        }]
        
        builder = TaskBuilder(sample_config, sample_channels, sample_presets)
        
        video = {
            'video_id': 'music123',
            'title': 'Test Music',
            'channel_id': 'UC_MUSIC',
            'channel_name': 'Music Channel'
        }
        
        task = builder.build_download_task(video)
        
        # 音樂任務不應該有 sponsorblock_remove（因為 preset 設為 null）
        assert task['ytdlp_options'].get('sponsorblock_remove') is None
    
    def test_podcast_task_has_extended_sponsorblock(self, sample_config, sample_presets, sample_channels):
        """測試播客任務包含擴展的 SponsorBlock 選項"""
        from modules.queue.task_builder import TaskBuilder
        
        # 設定頻道為播客分類
        sample_channels['categories'] = [{
            'name': '播客',
            'preset': 'podcast',
            'channels': [{'channel_id': 'UC_PODCAST', 'name': 'Podcast Channel'}]
        }]
        
        builder = TaskBuilder(sample_config, sample_channels, sample_presets)
        
        video = {
            'video_id': 'podcast123',
            'title': 'Test Podcast',
            'channel_id': 'UC_PODCAST',
            'channel_name': 'Podcast Channel'
        }
        
        task = builder.build_download_task(video)
        
        # 播客應該有擴展的 sponsorblock
        assert 'sponsorblock_remove' in task['ytdlp_options']
        assert 'interaction' in task['ytdlp_options']['sponsorblock_remove']
    
    def test_audio_task_has_throttled_rate(self, sample_config, sample_presets, sample_channels):
        """測試音訊任務也包含 throttled_rate"""
        from modules.queue.task_builder import TaskBuilder
        
        sample_channels['categories'] = [{
            'name': '音樂',
            'preset': 'music',
            'channels': [{'channel_id': 'UC_MUSIC', 'name': 'Music Channel'}]
        }]
        
        builder = TaskBuilder(sample_config, sample_channels, sample_presets)
        
        video = {
            'video_id': 'music123',
            'title': 'Test Music',
            'channel_id': 'UC_MUSIC',
            'channel_name': 'Music Channel'
        }
        
        task = builder.build_download_task(video)
        
        # 音訊任務也應該有 throttled_rate
        assert 'throttled_rate' in task['ytdlp_options']
        assert task['ytdlp_options']['throttled_rate'] == '500K'


class TestYtdlpWrapperSponsorBlock:
    """測試 YtdlpWrapper 的 SponsorBlock 命令生成"""
    
    @pytest.fixture
    def sample_config(self):
        return {
            'download': {
                'output_path': './downloads'
            }
        }
    
    def test_build_command_with_sponsorblock(self, sample_config):
        """測試命令包含 SponsorBlock 參數"""
        from modules.downloader.ytdlp_wrapper import YtdlpWrapper
        
        wrapper = YtdlpWrapper(sample_config)
        
        task = {
            'video_id': 'test123',
            'url': 'https://www.youtube.com/watch?v=test123',
            'output_path': './downloads/test',
            'download_type': 'video',
            'ytdlp_options': {
                'format': 'bestvideo+bestaudio/best',
                'merge_output_format': 'mp4',
                'sponsorblock_remove': 'sponsor,selfpromo',
                'throttled_rate': '500K',
                'outtmpl': '%(title)s [%(id)s].%(ext)s'
            }
        }
        
        cmd = wrapper._build_command(task)
        
        # 驗證命令包含 sponsorblock 參數
        assert '--sponsorblock-remove' in cmd
        assert 'sponsor,selfpromo' in cmd
        
        # 驗證命令包含 throttled-rate 參數
        assert '--throttled-rate' in cmd
        assert '500K' in cmd
    
    def test_build_command_without_sponsorblock(self, sample_config):
        """測試沒有 SponsorBlock 時不加入參數"""
        from modules.downloader.ytdlp_wrapper import YtdlpWrapper
        
        wrapper = YtdlpWrapper(sample_config)
        
        task = {
            'video_id': 'test123',
            'url': 'https://www.youtube.com/watch?v=test123',
            'output_path': './downloads/test',
            'download_type': 'audio',
            'ytdlp_options': {
                'format': 'bestaudio/best',
                'audio_format': 'mp3',
                'audio_quality': '192',
                # 沒有 sponsorblock_remove
                'outtmpl': '%(title)s [%(id)s].%(ext)s'
            }
        }
        
        cmd = wrapper._build_command(task)
        
        # 驗證命令不包含 sponsorblock 參數
        assert '--sponsorblock-remove' not in cmd

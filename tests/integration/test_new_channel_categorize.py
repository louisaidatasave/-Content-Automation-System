#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""測試新頻道分類效果"""

import sys
sys.path.insert(0, 'src')

from modules.subscription.syncer import SubscriptionSyncer
from core import ConfigLoader

config = ConfigLoader('config').load_all()
syncer = SubscriptionSyncer(config)

# 測試三個新頻道
test_channels = [
    ('UCn9_KbNANeyYREePe8YA2DA', '财经冷眼'),
    ('UC_test_kuake', '夸克说'),  # 假設ID
    ('UC_test_food', '邪修美食老祖本人'),  # 假設ID
]

print("=" * 60)
print("測試新頻道分類效果（使用 yt-dlp）")
print("=" * 60)

for channel_id, name in test_channels:
    if not channel_id.startswith('UC_test'):
        print(f"\n測試: {name}")
        
        # 獲取 yt-dlp 數據
        ytdlp_data = syncer._get_channel_data_via_ytdlp(channel_id, 10)
        
        if ytdlp_data:
            videos = ytdlp_data.get('recent_videos', [])
            tags_count = sum(1 for v in videos if v.get('tags'))
            print(f"  獲取 {len(videos)} 個影片，{tags_count} 個有 tags")
            
            # 分類
            channel_data = {
                'channel_id': channel_id,
                'name': name,
                'description': '',
                'recent_videos': videos
            }
            
            cat, conf, method = syncer.categorizer.categorize(channel_data)
            
            status = "✓" if conf >= 0.4 else "?"
            print(f"  {status} 分類: {cat} (信心度: {conf:.2f})")
        else:
            print(f"  ✗ 無法獲取數據")

print("\n" + "=" * 60)

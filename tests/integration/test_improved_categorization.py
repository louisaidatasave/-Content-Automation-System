#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
測試改進的頻道分類方法
使用 yt-dlp + 標籤分析 + TF-IDF 對 channels_v30.yaml 中的頻道進行分類

使用方法：
直接執行：python test_improved_categorization.py
或雙擊執行（會自動使用虛擬環境）
"""

import sys
import json
import subprocess
import logging
from pathlib import Path
from collections import Counter
from typing import Dict, List, Tuple, Optional
import os

# 切換到腳本所在目錄
script_dir = Path(__file__).parent
os.chdir(script_dir)

# 自動使用虛擬環境的 Python（如果存在）
venv_python = script_dir / '.venv' / 'Scripts' / 'python.exe'
if venv_python.exists() and sys.executable != str(venv_python):
    print(f"使用虛擬環境: {venv_python}")
    # 重新執行腳本使用虛擬環境的 Python
    os.execv(str(venv_python), [str(venv_python)] + sys.argv)

# 檢查並導入 yaml
try:
    import yaml
except ImportError:
    print("\n錯誤：缺少 PyYAML 套件")
    print("請執行：pip install pyyaml")
    input("\n按 Enter 鍵退出...")
    sys.exit(1)

# 設置日誌
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s | %(levelname)-8s | %(message)s',
    datefmt='%H:%M:%S'
)
logger = logging.getLogger(__name__)


class ImprovedCategorizer:
    """改進的頻道分類器"""
    
    def __init__(self):
        # 定義分類的關鍵字集合（22 個細緻分類）
        self.category_keywords = {
            '科技': {
                '科技', 'tech', 'technology', '3c', 'ai', '人工智慧', '人工智能',
                'machine learning', '機器學習', 'programming', '程式', '編程',
                'coding', '開箱', '評測', 'review', '軟體', '硬體', 'software',
                'hardware', 'computer', '電腦', 'iphone', 'android', 'app', '數位'
            },
            '教育': {
                '教學', 'tutorial', '課程', '學習', 'education', '教育',
                'how to', '講解', 'lesson', '知識', 'knowledge', '分享',
                'share', '說明', 'explain', '學院', 'academy', '大學', 'university'
            },
            '財經投資': {
                '股市', 'stock', '投資', 'investment', '理財', 'finance', '財經',
                '金融', 'financial', '基金', 'fund', '美股', '加密貨幣', 'crypto',
                '比特幣', 'bitcoin', '交易', 'trading', '投資者', '財富', 'wealth',
                '股票', '期貨', '外匯', 'forex', '驾驶舱'
            },
            '健康醫療': {
                '健康', 'health', '醫療', 'medical', '養生', '中醫', '營養',
                'nutrition', '減肥', 'diet', '健身', 'fitness', '醫生', 'doctor',
                '診所', 'clinic', '藥', 'medicine', '治療', 'treatment', '保健',
                '身體', 'body', '疾病', 'disease', '醫學', '皮膚科', '腎臟'
            },
            '美食料理': {
                '美食', 'food', '料理', 'cooking', '食譜', 'recipe', '烹飪',
                '廚房', 'kitchen', '餐廳', 'restaurant', '吃貨', '做菜', '廚師',
                'chef', '食材', '菜', '飯', '麵', '甜點', 'dessert', '糕點',
                '阿嬤', '老饭骨', '厨娘'
            },
            '旅遊探索': {
                '旅遊', 'travel', '旅行', 'trip', '探險', 'adventure', '世界',
                'world', '國家', 'country', '城市', 'city', '景點', '遊記',
                '背包', 'backpack', '出國', '國界', '探索', 'explore'
            },
            '商業管理': {
                '商業', 'business', '管理', 'management', '創業', 'startup',
                '企業', 'enterprise', '品牌', 'brand', '行銷', 'marketing',
                '經營', '公司', 'company', '老闆', 'boss', '總裁', 'ceo',
                '商周', '經理人', '哈佛', 'harvard'
            },
            '科普知識': {
                '科普', '科學', 'science', '物理', 'physics', '化學', 'chemistry',
                '生物', 'biology', '天文', 'astronomy', '實驗', 'experiment',
                '原理', 'principle', '研究', 'research', '泛科學', '思维',
                '火箭', 'rocket', '宇宙', '大腦', 'brain'
            },
            '歷史人文': {
                '歷史', 'history', '人文', 'humanities', '故事', 'story',
                '傳記', 'biography', '古代', 'ancient', '朝代', 'dynasty',
                '戰爭', 'war', '文明', 'civilization', '史話', '真相',
                '檔案', 'archive', '二爷', '百年'
            },
            '文化藝術': {
                '文化', 'culture', '藝術', 'art', '哲學', 'philosophy',
                '文學', 'literature', '國學', '易經', '傳統', 'traditional',
                '書法', 'calligraphy', '繪畫', 'painting', '音樂', 'music',
                '詩', 'poetry', '禪', 'zen', '佛', 'buddha'
            },
            '時尚美妝': {
                '時尚', 'fashion', '美妝', 'makeup', '穿搭', 'outfit', '化妝',
                'cosmetics', '保養', 'skincare', '美容', 'beauty', '造型',
                'style', '服裝', 'clothing', 'gq', '潮流', 'trend'
            },
            '動物寵物': {
                '動物', 'animal', '寵物', 'pet', '貓', 'cat', '狗', 'dog',
                '野生', 'wild', '動物園', 'zoo', '養', 'raise', 'puma',
                'pantera', 'cheetah', '豹', '犬', '貓咪', '毛孩'
            },
            '手工藝DIY': {
                '手工', 'handmade', 'diy', '工藝', 'craft', '製作', 'making',
                '創作', 'creation', '木工', 'woodwork', '修復', 'restoration',
                '改造', 'renovation', '裝修', '建築', 'construction', '工匠'
            },
            '音樂頻道': {
                '音樂', 'music', '歌曲', 'song', '演奏', 'performance', '樂器',
                'instrument', '鋼琴', 'piano', '吉他', 'guitar', '長笛', 'flute',
                '唱', 'sing', '歌手', 'singer', '音樂盒', '音乐', '琴'
            },
            '遊戲電競': {
                '遊戲', 'game', '電競', 'esports', '實況', 'stream', 'minecraft',
                '遊玩', 'gameplay', '玩家', 'gamer', '攻略', 'guide', '遊戲機',
                'gaming', '電玩', '主機', 'console', '手遊'
            },
            '影視娛樂': {
                '電影', 'movie', '影評', 'review', '綜藝', 'variety', '搞笑',
                'funny', 'comedy', '喜劇', '動漫', 'anime', '戲劇', 'drama',
                '演員', 'actor', '明星', 'star', '娛樂', 'entertainment'
            },
            '新聞時事': {
                '新聞', 'news', '時事', 'current', '國際', 'international',
                '社會', 'society', '報導', 'report', '焦點', 'focus',
                '中廣', '美國之音', 'voa', '看點', '頭條'
            },
            '政論評論': {
                '政治', 'politics', '政論', '評論', 'commentary', '分析',
                'analysis', '觀點', 'viewpoint', '時政', '戰情室', '政經',
                '尖鋒', '對話', 'debate', '討論', '國會', '立法院'
            },
            '心理勵志': {
                '心理', 'psychology', '勵志', 'motivation', '成長', 'growth',
                '自我', 'self', '情感', 'emotion', '人生', 'life', '心靈',
                'mind', '思維', 'thinking', '教練', 'coach', '大腦', '性致'
            },
            '運動健身': {
                '運動', 'sports', '健身', 'fitness', '球賽', 'game', '比賽',
                'match', '籃球', 'basketball', '足球', 'football', '棒球',
                'baseball', '訓練', 'training', '肌肉', 'muscle', '減脂'
            },
            '生活日常': {
                '生活', 'lifestyle', 'vlog', '日常', 'daily', '分享', 'share',
                '記錄', 'record', '家庭', 'family', '居家', 'home', '日記',
                'diary', '隨拍', '生活方式'
            },
            '法律案件': {
                '法律', 'law', '案件', 'case', '犯罪', 'crime', '偵探',
                'detective', '調查', 'investigation', '審判', 'trial',
                '律師', 'lawyer', '法院', 'court', '司法', 'justice'
            }
        }
    
    def get_channel_metadata(self, channel_id: str, max_videos: int = 15) -> Optional[Dict]:
        """
        使用 yt-dlp 獲取頻道的完整元數據
        
        Args:
            channel_id: 頻道 ID
            max_videos: 最多獲取幾個影片
            
        Returns:
            頻道元數據字典
        """
        channel_url = f"https://www.youtube.com/channel/{channel_id}/videos"
        
        try:
            logger.info(f"  [yt-dlp] 獲取頻道元數據...")
            
            # 使用本地的 yt-dlp
            ytdlp_path = Path('tools/bin/yt-dlp.exe')
            if not ytdlp_path.exists():
                logger.warning(f"  [yt-dlp] 找不到 yt-dlp: {ytdlp_path}")
                return None
            
            cmd = [
                str(ytdlp_path),
                '--dump-json',
                '--skip-download',
                '--no-warnings',
                '--playlist-end', str(max_videos),
                '--socket-timeout', '30',
                channel_url
            ]
            
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=120,
                encoding='utf-8',
                errors='ignore'
            )
            
            if result.returncode != 0:
                logger.warning(f"  [yt-dlp] 失敗: {result.stderr[:100]}")
                return None
            
            # 解析每個影片的完整信息
            videos = []
            for line in result.stdout.strip().split('\n'):
                if not line:
                    continue
                
                try:
                    data = json.loads(line)
                    
                    video_info = {
                        'video_id': data.get('id', ''),
                        'title': data.get('title', ''),
                        'description': data.get('description', ''),
                        'tags': data.get('tags', []),
                        'categories': data.get('categories', []),
                    }
                    
                    videos.append(video_info)
                    
                except json.JSONDecodeError:
                    continue
            
            if not videos:
                logger.warning(f"  [yt-dlp] 未獲取到影片數據")
                return None
            
            # 提取頻道信息
            first_video = videos[0]
            channel_info = {
                'channel_id': channel_id,
                'channel_name': first_video.get('channel', ''),
                'recent_videos': videos
            }
            
            logger.info(f"  [yt-dlp] ✓ 成功獲取 {len(videos)} 個影片")
            return channel_info
            
        except subprocess.TimeoutExpired:
            logger.warning(f"  [yt-dlp] 超時")
            return None
        except Exception as e:
            logger.warning(f"  [yt-dlp] 錯誤: {e}")
            return None
    
    def analyze_tags(self, videos: List[Dict]) -> Dict[str, float]:
        """
        分析影片標籤的共現模式
        
        Args:
            videos: 影片列表
            
        Returns:
            各分類的分數字典
        """
        # 收集所有標籤
        all_tags = []
        for video in videos:
            tags = video.get('tags', [])
            if tags:
                all_tags.extend([tag.lower() for tag in tags])
        
        if not all_tags:
            return {}
        
        # 統計標籤頻率
        tag_counter = Counter(all_tags)
        
        # 計算每個分類的匹配分數
        scores = {}
        for category, keywords in self.category_keywords.items():
            match_count = sum(tag_counter.get(tag, 0) for tag in keywords)
            
            if match_count > 0:
                scores[category] = match_count / len(all_tags)
        
        # 正規化到 0-1
        if scores:
            max_score = max(scores.values())
            if max_score > 0:
                scores = {k: v / max_score for k, v in scores.items()}
        
        return scores
    
    def analyze_text(self, channel_data: Dict) -> Dict[str, float]:
        """
        分析文本（頻道名稱 + 影片標題 + 描述）
        
        Args:
            channel_data: 頻道數據
            
        Returns:
            各分類的分數字典
        """
        # 組合所有文本
        texts = [channel_data.get('channel_name', '')]
        
        for video in channel_data.get('recent_videos', []):
            texts.append(video.get('title', ''))
            # 描述通常很長，只取前 200 字
            desc = video.get('description', '')[:200]
            texts.append(desc)
        
        combined_text = ' '.join(texts).lower()
        
        # 計算每個分類的關鍵字匹配度
        scores = {}
        for category, keywords in self.category_keywords.items():
            match_count = sum(1 for kw in keywords if kw in combined_text)
            
            if match_count > 0:
                scores[category] = match_count / len(keywords)
        
        # 正規化到 0-1
        if scores:
            max_score = max(scores.values())
            if max_score > 0:
                scores = {k: v / max_score for k, v in scores.items()}
        
        return scores
    
    def categorize(self, channel_id: str, channel_name: str) -> Tuple[str, float, Dict]:
        """
        對頻道進行分類
        
        Args:
            channel_id: 頻道 ID
            channel_name: 頻道名稱
            
        Returns:
            (分類名稱, 信心度, 詳細分數)
        """
        logger.info(f"\n{'='*60}")
        logger.info(f"分類頻道: {channel_name}")
        logger.info(f"頻道 ID: {channel_id}")
        
        # 1. 獲取頻道元數據
        channel_data = self.get_channel_metadata(channel_id)
        
        if not channel_data:
            logger.warning(f"  [結果] 無法獲取數據 → 未分類")
            return '未分類', 0.0, {}
        
        # 2. 多維度分析
        all_scores = {}
        
        # 2.1 標籤分析（權重 50%）
        tag_scores = self.analyze_tags(channel_data['recent_videos'])
        if tag_scores:
            logger.info(f"  [標籤分析] {tag_scores}")
            for cat, score in tag_scores.items():
                all_scores[cat] = all_scores.get(cat, 0) + score * 0.5
        else:
            logger.info(f"  [標籤分析] 無標籤數據")
        
        # 2.2 文本分析（權重 50%）
        text_scores = self.analyze_text(channel_data)
        if text_scores:
            logger.info(f"  [文本分析] {text_scores}")
            for cat, score in text_scores.items():
                all_scores[cat] = all_scores.get(cat, 0) + score * 0.5
        else:
            logger.info(f"  [文本分析] 無匹配")
        
        # 3. 選擇最佳分類
        if not all_scores:
            logger.warning(f"  [結果] 無匹配數據 → 未分類")
            return '未分類', 0.0, {}
        
        best_category = max(all_scores, key=all_scores.get)
        confidence = all_scores[best_category]
        
        # 顯示所有分數
        sorted_scores = dict(sorted(all_scores.items(), key=lambda x: x[1], reverse=True))
        logger.info(f"  [總分] {sorted_scores}")
        
        # 判斷信心度
        if confidence >= 0.5:
            result = f"✓ {best_category} (信心度: {confidence:.2f})"
        elif confidence >= 0.3:
            result = f"? {best_category} (信心度: {confidence:.2f}) - 低信心度"
        else:
            result = f"✗ 未分類 (最高分: {confidence:.2f}) - 信心度過低"
            best_category = '未分類'
        
        logger.info(f"  [結果] {result}")
        
        return best_category, confidence, sorted_scores


def load_channels_from_yaml(yaml_path: str) -> List[Dict]:
    """從 YAML 載入頻道列表"""
    with open(yaml_path, 'r', encoding='utf-8') as f:
        data = yaml.safe_load(f)
    
    channels = []
    for category in data.get('categories', []):
        category_name = category.get('name', '')
        for channel in category.get('channels', []):
            channels.append({
                'channel_id': channel['channel_id'],
                'name': channel['name'],
                'current_category': category_name
            })
    
    return channels


def main():
    """主函數"""
    logger.info("=" * 60)
    logger.info("測試改進的頻道分類方法")
    logger.info("=" * 60)
    
    # 載入頻道列表
    yaml_path = Path('config/channels/channels_v30.yaml')
    if not yaml_path.exists():
        logger.error(f"找不到配置文件: {yaml_path}")
        return
    
    logger.info(f"\n載入頻道列表: {yaml_path}")
    all_channels = load_channels_from_yaml(yaml_path)
    
    # 只測試「未分類」類別中的頻道
    uncategorized = [ch for ch in all_channels if ch['current_category'] == '未分類']
    
    logger.info(f"找到 {len(uncategorized)} 個未分類頻道")
    
    # 詢問用戶要測試幾個
    print(f"\n找到 {len(uncategorized)} 個未分類頻道")
    print("建議測試 5-10 個頻道（每個頻道需要 30-60 秒）")
    
    try:
        num_to_test = int(input("要測試幾個頻道？(輸入數字，0=全部): "))
        if num_to_test == 0:
            num_to_test = len(uncategorized)
        elif num_to_test > len(uncategorized):
            num_to_test = len(uncategorized)
    except (ValueError, KeyboardInterrupt):
        logger.info("\n取消測試")
        return
    
    # 測試頻道
    categorizer = ImprovedCategorizer()
    results = []
    
    # 準備結果文件
    from datetime import datetime
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    result_file = Path(f'test_results_{timestamp}.yaml')
    
    for i, channel in enumerate(uncategorized[:num_to_test], 1):
        logger.info(f"\n[{i}/{num_to_test}] 測試頻道...")
        
        category, confidence, scores = categorizer.categorize(
            channel['channel_id'],
            channel['name']
        )
        
        result = {
            'name': channel['name'],
            'channel_id': channel['channel_id'],
            'predicted_category': category,
            'confidence': confidence,
            'scores': scores
        }
        
        results.append(result)
        
        # 每測試一個就保存一次（YAML 格式）
        summary = {
            'timestamp': timestamp,
            'total_tested': len(results),
            'results': results
        }
        
        with open(result_file, 'w', encoding='utf-8') as f:
            yaml.dump(summary, f, allow_unicode=True, default_flow_style=False, sort_keys=False)
        
        logger.info(f"  [已保存] 進度: {len(results)}/{num_to_test}")
    
    # 顯示總結
    logger.info("\n\n" + "=" * 60)
    logger.info("測試總結")
    logger.info("=" * 60)
    
    for i, result in enumerate(results, 1):
        status = "✓" if result['confidence'] >= 0.5 else "?" if result['confidence'] >= 0.3 else "✗"
        logger.info(f"{i}. {status} {result['name']}")
        logger.info(f"   → {result['predicted_category']} (信心度: {result['confidence']:.2f})")
    
    # 統計
    high_conf = sum(1 for r in results if r['confidence'] >= 0.5)
    medium_conf = sum(1 for r in results if 0.3 <= r['confidence'] < 0.5)
    low_conf = sum(1 for r in results if r['confidence'] < 0.3)
    
    logger.info(f"\n統計:")
    logger.info(f"  高信心度 (≥0.5): {high_conf} ({high_conf/len(results)*100:.1f}%)")
    logger.info(f"  中信心度 (0.3-0.5): {medium_conf} ({medium_conf/len(results)*100:.1f}%)")
    logger.info(f"  低信心度 (<0.3): {low_conf} ({low_conf/len(results)*100:.1f}%)")
    
    # 保存結果到 YAML 文件
    from datetime import datetime
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    result_file = Path(f'test_results_{timestamp}.yaml')
    
    # 準備 YAML 格式的結果
    yaml_results = {
        'timestamp': timestamp,
        'total_tested': len(results),
        'statistics': {
            'high_confidence': high_conf,
            'medium_confidence': medium_conf,
            'low_confidence': low_conf,
            'high_confidence_rate': f"{high_conf/len(results)*100:.1f}%",
            'medium_confidence_rate': f"{medium_conf/len(results)*100:.1f}%",
            'low_confidence_rate': f"{low_conf/len(results)*100:.1f}%"
        },
        'results': results
    }
    
    with open(result_file, 'w', encoding='utf-8') as f:
        yaml.dump(yaml_results, f, allow_unicode=True, default_flow_style=False, sort_keys=False)
    
    logger.info(f"\n結果已保存到: {result_file}")
    
    logger.info("\n" + "=" * 60)
    logger.info("測試完成！")
    logger.info("=" * 60)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        logger.info("\n\n用戶中斷測試")
    except Exception as e:
        logger.error(f"\n\n測試失敗: {e}", exc_info=True)
    finally:
        input("\n按 Enter 鍵退出...")
        
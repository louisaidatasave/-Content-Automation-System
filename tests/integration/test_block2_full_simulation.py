#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
測試腳本 - 區塊2 完整模擬測試
Test Script - Block 2 Full Simulation

模擬 main.py 的區塊2運作流程：
1. 載入配置
2. 初始化分類器
3. 模擬 API 訂閱數據
4. 執行分類邏輯
5. 驗證分類結果

無需 OAuth，使用模擬數據測試
"""

import sys
import logging
import os
import json
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Any

# 切換到腳本所在目錄
script_dir = Path(__file__).parent
os.chdir(script_dir)

# 自動使用虛擬環境的 Python（如果存在）
venv_python = script_dir / ".venv" / "Scripts" / "python.exe"
if venv_python.exists() and sys.executable != str(venv_python):
    print(f"使用虛擬環境: {venv_python}")
    os.execv(str(venv_python), [str(venv_python)] + sys.argv)

# 添加 src 到路徑
sys.path.insert(0, str(script_dir / "src"))

import yaml
from core import ConfigLoader, setup_logger
from modules.subscription.categorization.semantic_analyzer import SemanticCategorizer


class Block2Simulator:
    """區塊2 模擬器"""

    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self.config = None
        self.categorizer = None
        self.results = []

    def load_config(self) -> bool:
        """載入配置"""
        self.logger.info("[Step 1/5] Loading configuration...")

        try:
            config_loader = ConfigLoader("config")
            self.config = config_loader.load_all()

            # 檢查 auto_categorize 配置
            if "auto_categorize" not in self.config:
                self.logger.error("✗ auto_categorize configuration not loaded")
                return False

            auto_config = self.config["auto_categorize"]
            categories = auto_config.get("categories", {})

            self.logger.info(f"✓ Configuration loaded successfully")
            self.logger.info(f"  - Category count: {len(categories)}")
            self.logger.info(f"  - Enabled: {auto_config.get('enabled', False)}")
            self.logger.info(
                f"  - Confidence threshold: {auto_config.get('confidence_threshold', 0.7)}"
            )

            return True

        except Exception as e:
            self.logger.error(f"✗ Configuration loading failed: {e}")
            return False

    def init_categorizer(self) -> bool:
        """初始化分類器"""
        self.logger.info("\n[Step 2/5] Initializing categorizer...")

        try:
            self.categorizer = SemanticCategorizer(self.config)

            self.logger.info(f"✓ SemanticCategorizer initialized successfully")
            self.logger.info(f"  - Enabled: {self.categorizer.enabled}")
            self.logger.info(f"  - Category count: {len(self.categorizer.categories)}")

            # 顯示權重配置
            weights = self.categorizer.weights
            self.logger.info(f"  - Weight configuration:")
            self.logger.info(
                f"    API Topics: {weights.get('api_topics', 0) * 100:.0f}%"
            )
            self.logger.info(
                f"    Title analysis: {weights.get('title_analysis', 0) * 100:.0f}%"
            )
            self.logger.info(
                f"    Description analysis: {weights.get('description', 0) * 100:.0f}%"
            )
            self.logger.info(f"    Tags analysis: {weights.get('tags', 0) * 100:.0f}%")

            return True

        except Exception as e:
            self.logger.error(f"✗ Categorizer initialization failed: {e}")
            return False

    def get_mock_subscriptions(self) -> List[Dict[str, Any]]:
        """
        生成模擬的 API 訂閱數據
        模擬真實的 YouTube 頻道數據
        """
        return [
            # 科技類
            {
                "channel_id": "UC_MOCK_TECH_001",
                "name": "科技評測站",
                "description": "專注於最新科技產品開箱評測，AI 技術分享",
                "recent_videos": [
                    {
                        "title": "iPhone 15 Pro 深度評測",
                        "description": "最新蘋果手機開箱",
                        "tags": ["科技", "iphone", "開箱", "評測", "apple"],
                    },
                    {
                        "title": "AI 繪圖工具大比拼",
                        "description": "Midjourney vs DALL-E",
                        "tags": ["ai", "人工智慧", "繪圖", "tech"],
                    },
                    {
                        "title": "2024 最佳筆電推薦",
                        "description": "筆電選購指南",
                        "tags": ["筆電", "laptop", "科技", "推薦"],
                    },
                ],
            },
            # 財經類
            {
                "channel_id": "UC_MOCK_FINANCE_001",
                "name": "投資理財頻道",
                "description": "股市分析、投資策略、財經新聞",
                "recent_videos": [
                    {
                        "title": "美股走勢分析",
                        "description": "本週美股重點",
                        "tags": ["股市", "美股", "投資", "stock", "finance"],
                    },
                    {
                        "title": "ETF 投資入門",
                        "description": "新手投資指南",
                        "tags": ["etf", "投資", "理財", "基金"],
                    },
                    {
                        "title": "加密貨幣市場動態",
                        "description": "比特幣走勢",
                        "tags": ["crypto", "比特幣", "bitcoin", "加密貨幣"],
                    },
                ],
            },
            # 美食類
            {
                "channel_id": "UC_MOCK_FOOD_001",
                "name": "廚房日記",
                "description": "家常料理食譜分享，簡單美味的烹飪教學",
                "recent_videos": [
                    {
                        "title": "紅燒肉做法",
                        "description": "經典家常菜",
                        "tags": ["料理", "食譜", "美食", "cooking", "做菜"],
                    },
                    {
                        "title": "日式拉麵製作",
                        "description": "在家做拉麵",
                        "tags": ["拉麵", "日式", "美食", "麵"],
                    },
                    {
                        "title": "甜點烘焙入門",
                        "description": "簡單蛋糕做法",
                        "tags": ["甜點", "烘焙", "dessert", "蛋糕"],
                    },
                ],
            },
            # 遊戲類
            {
                "channel_id": "UC_MOCK_GAME_001",
                "name": "遊戲實況台",
                "description": "遊戲實況、攻略、電競賽事",
                "recent_videos": [
                    {
                        "title": "Minecraft 生存實況",
                        "description": "麥塊生存挑戰",
                        "tags": ["minecraft", "遊戲", "game", "實況", "gaming"],
                    },
                    {
                        "title": "LOL 排位上分攻略",
                        "description": "英雄聯盟技巧",
                        "tags": ["lol", "電競", "esports", "攻略", "遊戲"],
                    },
                    {
                        "title": "新遊戲開箱體驗",
                        "description": "最新遊戲評測",
                        "tags": ["遊戲", "game", "評測", "開箱"],
                    },
                ],
            },
            # 健康類
            {
                "channel_id": "UC_MOCK_HEALTH_001",
                "name": "健康養生堂",
                "description": "中醫養生、營養知識、健康生活",
                "recent_videos": [
                    {
                        "title": "中醫養生秘訣",
                        "description": "傳統養生方法",
                        "tags": ["中醫", "養生", "健康", "health"],
                    },
                    {
                        "title": "營養師教你吃",
                        "description": "健康飲食指南",
                        "tags": ["營養", "健康", "飲食", "nutrition"],
                    },
                    {
                        "title": "減肥正確方法",
                        "description": "科學減重",
                        "tags": ["減肥", "diet", "健康", "瘦身"],
                    },
                ],
            },
            # 新聞類
            {
                "channel_id": "UC_MOCK_NEWS_001",
                "name": "國際新聞台",
                "description": "國際時事、社會新聞、焦點報導",
                "recent_videos": [
                    {
                        "title": "今日國際頭條",
                        "description": "重要國際新聞",
                        "tags": ["新聞", "news", "國際", "時事"],
                    },
                    {
                        "title": "社會焦點報導",
                        "description": "本週社會新聞",
                        "tags": ["社會", "新聞", "報導", "news"],
                    },
                    {
                        "title": "財經新聞速報",
                        "description": "經濟動態",
                        "tags": ["財經", "新聞", "經濟", "finance"],
                    },
                ],
            },
            # 音樂類
            {
                "channel_id": "UC_MOCK_MUSIC_001",
                "name": "鋼琴演奏家",
                "description": "鋼琴演奏、音樂教學、樂器分享",
                "recent_videos": [
                    {
                        "title": "蕭邦夜曲演奏",
                        "description": "古典鋼琴",
                        "tags": ["鋼琴", "piano", "音樂", "music", "演奏"],
                    },
                    {
                        "title": "流行歌曲鋼琴版",
                        "description": "流行音樂改編",
                        "tags": ["音樂", "鋼琴", "流行", "cover"],
                    },
                    {
                        "title": "鋼琴入門教學",
                        "description": "新手學琴",
                        "tags": ["教學", "鋼琴", "樂器", "piano"],
                    },
                ],
            },
            # 旅遊類
            {
                "channel_id": "UC_MOCK_TRAVEL_001",
                "name": "環遊世界",
                "description": "旅遊vlog、景點介紹、旅行攻略",
                "recent_videos": [
                    {
                        "title": "日本東京自由行",
                        "description": "東京旅遊攻略",
                        "tags": ["旅遊", "travel", "日本", "東京", "旅行"],
                    },
                    {
                        "title": "歐洲背包客之旅",
                        "description": "歐洲自助旅行",
                        "tags": ["旅行", "歐洲", "背包客", "backpack"],
                    },
                    {
                        "title": "台灣秘境探索",
                        "description": "台灣景點",
                        "tags": ["台灣", "景點", "探索", "旅遊"],
                    },
                ],
            },
            # 歷史類
            {
                "channel_id": "UC_MOCK_HISTORY_001",
                "name": "歷史故事館",
                "description": "歷史故事、人物傳記、古代文明",
                "recent_videos": [
                    {
                        "title": "三國歷史揭秘",
                        "description": "三國時代故事",
                        "tags": ["歷史", "history", "三國", "故事"],
                    },
                    {
                        "title": "古埃及文明",
                        "description": "埃及金字塔",
                        "tags": ["歷史", "埃及", "文明", "ancient"],
                    },
                    {
                        "title": "二戰真相",
                        "description": "二次世界大戰",
                        "tags": ["歷史", "戰爭", "war", "二戰"],
                    },
                ],
            },
            # 生活類（測試低信心度情況）
            {
                "channel_id": "UC_MOCK_LIFE_001",
                "name": "小明的日常",
                "description": "日常生活記錄",
                "recent_videos": [
                    {
                        "title": "今天吃什麼",
                        "description": "日常vlog",
                        "tags": ["vlog", "日常", "daily"],
                    },
                    {
                        "title": "週末逛街",
                        "description": "生活記錄",
                        "tags": ["生活", "逛街", "lifestyle"],
                    },
                    {
                        "title": "居家整理",
                        "description": "家庭生活",
                        "tags": ["居家", "整理", "home"],
                    },
                ],
            },
        ]

    def simulate_categorization(self) -> bool:
        """模擬分類流程"""
        self.logger.info("\n[Step 3/5] Simulating API subscription data...")

        mock_subscriptions = self.get_mock_subscriptions()
        self.logger.info(f"✓ Generated {len(mock_subscriptions)} mock channels")

        self.logger.info("\n[Step 4/5] Executing categorization logic...")
        self.logger.info("-" * 60)

        self.results = []

        for channel in mock_subscriptions:
            channel_id = channel["channel_id"]
            channel_name = channel["name"]

            # 準備頻道數據（與 syncer.py 一致）
            channel_data = {
                "channel_id": channel_id,
                "name": channel_name,
                "description": channel.get("description", ""),
                "recent_videos": channel.get("recent_videos", []),
            }

            # 執行分類
            category, confidence, method = self.categorizer.categorize(channel_data)

            result = {
                "channel_id": channel_id,
                "name": channel_name,
                "category": category,
                "confidence": confidence,
                "method": method,
            }
            self.results.append(result)

            # 顯示結果
            status = "✓" if confidence >= 0.5 else "?"
            self.logger.info(f"{status} {channel_name}")
            self.logger.info(
                f"   → {category} (confidence: {confidence:.2f}, method: {method})"
            )

        self.logger.info("-" * 60)
        return True

    def validate_results(self) -> bool:
        """驗證分類結果"""
        self.logger.info("\n[Step 5/5] Validating categorization results...")

        # 預期分類（用於驗證）
        expected = {
            "UC_MOCK_TECH_001": "科技",
            "UC_MOCK_FINANCE_001": "財經投資",
            "UC_MOCK_FOOD_001": "美食料理",
            "UC_MOCK_GAME_001": "遊戲電競",
            "UC_MOCK_HEALTH_001": "健康醫療",
            "UC_MOCK_NEWS_001": "新聞時事",
            "UC_MOCK_MUSIC_001": "音樂頻道",
            "UC_MOCK_TRAVEL_001": "旅遊探索",
            "UC_MOCK_HISTORY_001": "歷史人文",
            "UC_MOCK_LIFE_001": "生活日常",
        }

        correct = 0
        total = len(self.results)

        self.logger.info("\nValidation details:")
        for result in self.results:
            channel_id = result["channel_id"]
            actual = result["category"]
            expected_cat = expected.get(channel_id, "未分類")

            is_correct = actual == expected_cat
            if is_correct:
                correct += 1
                status = "✓"
            else:
                status = "✗"

            self.logger.info(
                f"  {status} {result['name']}: {actual} (expected: {expected_cat})"
            )

        accuracy = correct / total * 100 if total > 0 else 0

        self.logger.info(f"\nAccuracy: {correct}/{total} ({accuracy:.1f}%)")

        # 統計各分類數量
        category_counts = {}
        for result in self.results:
            cat = result["category"]
            category_counts[cat] = category_counts.get(cat, 0) + 1

        self.logger.info("\n分類統計:")
        for cat, count in sorted(category_counts.items(), key=lambda x: -x[1]):
            self.logger.info(f"  - {cat}: {count} 個頻道")

        # 統計信心度分布
        high_conf = sum(1 for r in self.results if r["confidence"] >= 0.7)
        medium_conf = sum(1 for r in self.results if 0.5 <= r["confidence"] < 0.7)
        low_conf = sum(1 for r in self.results if r["confidence"] < 0.5)

        self.logger.info("\nConfidence distribution:")
        self.logger.info(f"  - High (≥0.7): {high_conf} channels")
        self.logger.info(f"  - Medium (0.5-0.7): {medium_conf} channels")
        self.logger.info(f"  - Low (<0.5): {low_conf} channels")

        return accuracy >= 70  # 70% 以上算通過

    def save_results(self):
        """保存測試結果"""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_file = f"test_block2_results_{timestamp}.yaml"

        output_data = {
            "test_time": datetime.now().isoformat(),
            "total_channels": len(self.results),
            "results": self.results,
        }

        with open(output_file, "w", encoding="utf-8") as f:
            yaml.dump(output_data, f, allow_unicode=True, default_flow_style=False)

        self.logger.info(f"\n結果已保存到: {output_file}")

    def run(self) -> bool:
        """執行完整測試"""
        self.logger.info("=" * 60)
        self.logger.info("Block 2 Full Simulation Test")
        self.logger.info(
            "Simulating main.py subscription sync and auto-categorization flow"
        )
        self.logger.info("=" * 60)

        # Step 1: 載入配置
        if not self.load_config():
            return False

        # Step 2: 初始化分類器
        if not self.init_categorizer():
            return False

        # Step 3-4: 模擬分類
        if not self.simulate_categorization():
            return False

        # Step 5: 驗證結果
        passed = self.validate_results()

        # 保存結果
        self.save_results()

        # 總結
        self.logger.info("\n" + "=" * 60)
        if passed:
            self.logger.info("✓ Test passed! Categorization accuracy meets target")
        else:
            self.logger.info("✗ Test failed, categorization accuracy insufficient")
        self.logger.info("=" * 60)

        return passed


def main():
    """主函數"""
    # 設置日誌
    logger = setup_logger(level="INFO")

    # 執行測試
    simulator = Block2Simulator()
    success = simulator.run()

    return 0 if success else 1


if __name__ == "__main__":
    sys.exit(main())

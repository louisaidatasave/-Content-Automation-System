#!/usr/bin/env python3
"""
自動分類功能測試腳本
Test script for auto-categorization feature
"""

import sys
import yaml
from pathlib import Path

# 添加 src 到路徑
sys.path.insert(0, str(Path(__file__).parent / "src"))

from modules.subscription.categorization.semantic_analyzer import SemanticCategorizer


def load_config():
    """載入配置文件"""
    config = {}

    # 載入 auto_categorize.yaml
    with open("config/auto_categorize.yaml", "r", encoding="utf-8") as f:
        config.update(yaml.safe_load(f))

    return config


def test_basic_categorization():
    """測試基本分類功能"""
    print("=" * 60)
    print("測試 1: 基本分類功能")
    print("=" * 60)

    config = load_config()
    categorizer = SemanticCategorizer(config)

    # 測試數據 1: 科技頻道
    channel_data_tech = {
        "channel_id": "UC_test_tech",
        "name": "科技評測頻道",
        "description": "專注於科技產品評測、3C開箱、AI技術分享",
        "topicCategories": ["/m/07c1v"],  # Technology
        "recent_videos": [
            {"title": "iPhone 15 Pro 開箱評測", "tags": ["科技", "開箱", "評測"]},
            {"title": "AI 機器學習入門教學", "tags": ["AI", "教學", "程式"]},
            {"title": "最新筆電推薦 2024", "tags": ["3C", "推薦", "筆電"]},
        ],
    }

    category, confidence, method = categorizer.categorize(channel_data_tech)
    print(f"\n頻道: {channel_data_tech['name']}")
    print(f"分類結果: {category}")
    print(f"信心度: {confidence:.2f}")
    print(f"方法: {method}")
    print(f"預期: 科技")
    print(f"結果: {'✅ 通過' if category == '科技' else '❌ 失敗'}")

    # 測試數據 2: 教育頻道
    channel_data_edu = {
        "channel_id": "UC_test_edu",
        "name": "線上教學頻道",
        "description": "提供各種課程教學、知識分享、學習資源",
        "topicCategories": ["/m/01k8wb"],  # Education
        "recent_videos": [
            {"title": "Python 程式設計教學", "tags": ["教學", "程式", "Python"]},
            {"title": "如何學好英文", "tags": ["教學", "英文", "學習"]},
            {"title": "數學課程：微積分入門", "tags": ["教學", "數學", "課程"]},
        ],
    }

    category, confidence, method = categorizer.categorize(channel_data_edu)
    print(f"\n頻道: {channel_data_edu['name']}")
    print(f"分類結果: {category}")
    print(f"信心度: {confidence:.2f}")
    print(f"方法: {method}")
    print(f"預期: 教育")
    print(f"結果: {'✅ 通過' if category == '教育' else '❌ 失敗'}")


def test_without_api_topics():
    """測試沒有 API topicCategories 的情況"""
    print("\n" + "=" * 60)
    print("測試 2: 無 API topicCategories（純語義分析）")
    print("=" * 60)

    config = load_config()
    categorizer = SemanticCategorizer(config)

    # 測試數據: 只有標題和描述
    channel_data = {
        "channel_id": "UC_test_no_api",
        "name": "美食旅遊頻道",
        "description": "分享美食料理、旅遊景點、生活日常",
        "recent_videos": [
            {"title": "台北美食推薦 TOP 10", "tags": ["美食", "台北", "推薦"]},
            {"title": "日本旅遊攻略", "tags": ["旅遊", "日本", "攻略"]},
            {"title": "在家做料理：義大利麵", "tags": ["料理", "食譜", "美食"]},
        ],
    }

    category, confidence, method = categorizer.categorize(channel_data)
    print(f"\n頻道: {channel_data['name']}")
    print(f"分類結果: {category}")
    print(f"信心度: {confidence:.2f}")
    print(f"方法: {method}")
    print(f"預期: 生活")
    print(f"結果: {'✅ 通過' if category == '生活' else '❌ 失敗'}")


def test_low_confidence():
    """測試低信心度的情況"""
    print("\n" + "=" * 60)
    print("測試 3: 低信心度（數據不足）")
    print("=" * 60)

    config = load_config()
    categorizer = SemanticCategorizer(config)

    # 測試數據: 資訊很少
    channel_data = {
        "channel_id": "UC_test_low_conf",
        "name": "測試頻道",
        "description": "這是一個測試頻道",
        "recent_videos": [
            {"title": "測試影片 1", "tags": []},
            {"title": "測試影片 2", "tags": []},
        ],
    }

    category, confidence, method = categorizer.categorize(channel_data)
    print(f"\n頻道: {channel_data['name']}")
    print(f"分類結果: {category}")
    print(f"信心度: {confidence:.2f}")
    print(f"方法: {method}")
    print(f"預期: 未分類 或 低信心度")
    print(
        f"結果: {'✅ 通過' if confidence < 0.7 or category == '未分類' else '❌ 失敗'}"
    )


def test_list_categories():
    """測試列出所有分類"""
    print("\n" + "=" * 60)
    print("測試 4: 列出所有可用分類")
    print("=" * 60)

    config = load_config()
    categorizer = SemanticCategorizer(config)

    categories = categorizer.list_categories()
    print(f"\n可用分類數量: {len(categories)}")
    print(f"分類列表:")
    for i, cat in enumerate(categories, 1):
        cat_info = categorizer.get_category_info(cat)
        print(f"  {i}. {cat} (優先級: {cat_info.get('priority', 'N/A')})")
        print(f"     關鍵字數: {len(cat_info.get('keywords', []))}")
        print(f"     Topic IDs: {len(cat_info.get('topic_ids', []))}")


def main():
    """主函數"""
    print("\n🏷️  YTAUTO V2 - 自動分類功能測試")
    print("=" * 60)

    try:
        # 執行測試
        test_basic_categorization()
        test_without_api_topics()
        test_low_confidence()
        test_list_categories()

        print("\n" + "=" * 60)
        print("✅ 所有測試完成！")
        print("=" * 60)

    except Exception as e:
        print(f"\n❌ 測試失敗: {e}")
        import traceback

        traceback.print_exc()
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())

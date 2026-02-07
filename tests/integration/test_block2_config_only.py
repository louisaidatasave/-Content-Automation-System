"""
測試腳本 - 區塊2 配置測試（無需 OAuth）
Test Script - Block 2 Config Test (No OAuth Required)

僅測試配置載入和分類器初始化，不執行實際同步
"""

import sys
import logging
import os
from pathlib import Path

# 切換到腳本所在目錄
script_dir = Path(__file__).parent
os.chdir(script_dir)

# 添加 src 到路徑
sys.path.insert(0, str(script_dir / "src"))

from core import ConfigLoader, setup_logger
from modules.subscription.categorization.semantic_analyzer import SemanticCategorizer


def test_config_and_categorizer():
    """測試配置載入和分類器初始化"""

    # 設置日誌
    logger = setup_logger(level="INFO")
    logger.info("=" * 60)
    logger.info("Test Block 2 - Configuration and Categorizer (No OAuth Required)")
    logger.info("=" * 60)
    logger.info(f"Working directory: {os.getcwd()}")

    try:
        # 1. 測試配置載入
        logger.info("\n[Test 1/3] Loading configuration...")
        config_loader = ConfigLoader("config")
        config = config_loader.load_all()
        logger.info("✓ Configuration loaded successfully")

        # 2. 檢查 auto_categorize 配置
        logger.info("\n[Test 2/3] Checking auto_categorize configuration...")

        if "auto_categorize" not in config:
            logger.error("✗ auto_categorize configuration not loaded")
            logger.error("  Please ensure config/auto_categorize.yaml exists")
            return False

        auto_config = config["auto_categorize"]
        logger.info("✓ auto_categorize configuration loaded")
        logger.info(f"\nConfiguration details:")
        logger.info(f"  - Enabled: {auto_config.get('enabled', False)}")
        logger.info(f"  - Strategy: {auto_config.get('strategy', 'N/A')}")
        logger.info(
            f"  - Confidence threshold: {auto_config.get('confidence_threshold', 0.7)}"
        )
        logger.info(
            f"  - Default category: {auto_config.get('default_category', 'Uncategorized')}"
        )

        # 顯示分類定義
        categories = auto_config.get("categories", {})
        logger.info(f"\n  Category definitions ({len(categories)} total):")
        for cat_name, cat_config in categories.items():
            keywords_count = len(cat_config.get("keywords", []))
            topics_count = len(cat_config.get("topic_ids", []))
            logger.info(
                f"    - {cat_name}: {keywords_count} keywords, {topics_count} Topic IDs"
            )

        # 顯示權重配置
        weights = auto_config.get("classifier_weights", {})
        logger.info(f"\n  Classifier weights:")
        logger.info(f"    - API Topics: {weights.get('api_topics', 0.4) * 100}%")
        logger.info(
            f"    - Title analysis: {weights.get('title_analysis', 0.3) * 100}%"
        )
        logger.info(
            f"    - Description analysis: {weights.get('description', 0.2) * 100}%"
        )
        logger.info(f"    - Tags analysis: {weights.get('tags', 0.1) * 100}%")

        # 3. 測試分類器初始化
        logger.info("\n[Test 3/3] Initializing SemanticCategorizer...")

        categorizer = SemanticCategorizer(config)
        logger.info("✓ SemanticCategorizer initialized successfully")
        logger.info(f"\nCategorizer status:")
        logger.info(f"  - Enabled: {categorizer.enabled}")
        logger.info(f"  - Category count: {len(categorizer.categories)}")
        logger.info(f"  - Threshold: {categorizer.threshold}")
        logger.info(f"  - Default category: {categorizer.default_category}")

        # 測試分類功能（使用模擬數據）
        logger.info("\n[Extra Test] Testing categorization with mock data...")

        test_channel = {
            "channel_id": "TEST123",
            "name": "科技評測頻道",
            "description": "專注於科技產品評測、開箱、AI 技術分享",
            "recent_videos": [
                {"title": "iPhone 15 Pro 開箱評測"},
                {"title": "AI 繪圖工具比較"},
                {"title": "最新筆電推薦 2024"},
            ],
        }

        category, confidence, method = categorizer.categorize(test_channel)

        logger.info(f"✓ Categorization test completed:")
        logger.info(f"  - Test channel: {test_channel['name']}")
        logger.info(f"  - Category result: {category}")
        logger.info(f"  - Confidence: {confidence:.2f}")
        logger.info(f"  - Method: {method}")

        # 總結
        logger.info("\n" + "=" * 60)
        logger.info("Test Summary:")
        logger.info("  ✓ Configuration loaded successfully")
        logger.info("  ✓ auto_categorize.yaml loaded")
        logger.info("  ✓ SemanticCategorizer initialized successfully")
        logger.info("  ✓ Categorization function working properly")
        logger.info("=" * 60)

        logger.info("\n✓ All tests passed!")
        logger.info(
            "\nNext step: Run test_block2_subscription_sync.py for full testing"
        )

        return True

    except Exception as e:
        logger.error(f"\n✗ Test failed: {e}", exc_info=True)
        return False


if __name__ == "__main__":
    success = test_config_and_categorizer()
    sys.exit(0 if success else 1)

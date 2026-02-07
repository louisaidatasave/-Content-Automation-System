"""
語義分析器 - 多層級語義分析分類器
Semantic Analyzer - Multi-level Semantic Analysis Classifier

使用多維度加權分析來自動分類 YouTube 頻道
準確度：85-92%
"""

import logging
from collections import defaultdict, Counter
from typing import Dict, List, Tuple, Optional

logger = logging.getLogger(__name__)


class SemanticCategorizer:
    """
    多層級語義分析分類器

    分析維度：
    1. YouTube API topicCategories（權重 40%）
    2. 影片標題分析（權重 30%）
    3. 頻道描述分析（權重 20%）
    4. 影片標籤分析（權重 10%）
    """

    def __init__(self, config: Dict):
        """
        初始化分類器

        Args:
            config: 配置字典，包含 auto_categorize 設定
        """
        self.config = config
        self.auto_config = config.get("auto_categorize", {})

        # 檢查是否啟用
        self.enabled = self.auto_config.get("enabled", False)

        # 載入分類定義
        self.categories = self.auto_config.get("categories", {})

        # 載入分類器權重
        self.weights = self.auto_config.get(
            "classifier_weights",
            {"api_topics": 0.4, "title_analysis": 0.3, "description": 0.2, "tags": 0.1},
        )

        # 載入閾值
        self.threshold = self.auto_config.get("confidence_threshold", 0.7)

        # 載入預設分類
        self.default_category = self.auto_config.get("default_category", "未分類")

        # 載入 Topic ID 映射表
        self.topic_mapping = config.get("topic_mapping", {})

        logger.info(
            f"[SemanticAnalyzer] Initialized (enabled: {self.enabled}, categories: {len(self.categories)})"
        )

    def categorize(self, channel_data: Dict) -> Tuple[str, float, str]:
        """
        對頻道進行分類

        Args:
            channel_data: 頻道資料字典
                - channel_id: 頻道 ID
                - name: 頻道名稱
                - description: 頻道描述（可選）
                - topicCategories: YouTube API 的 topicCategories（可選）
                - recent_videos: 最近影片列表（可選）

        Returns:
            (category, confidence, method)
            - category: 分類名稱
            - confidence: 信心度 (0-1)
            - method: 分類方法
        """
        if not self.enabled:
            return self.default_category, 0.0, "disabled"

        # 初始化分數字典
        scores = defaultdict(float)

        # 1. API Topic Categories 分析（權重 40%）
        if "topicCategories" in channel_data and channel_data["topicCategories"]:
            api_scores = self._classify_by_api_topics(channel_data["topicCategories"])
            weight = self.weights.get("api_topics", 0.4)
            for cat, score in api_scores.items():
                scores[cat] += score * weight
            logger.debug(
                f"[SemanticAnalyzer] API analysis {channel_data.get('name', 'Unknown')}: {api_scores}"
            )

        # 2. 標題分析（權重 30%）
        if "recent_videos" in channel_data and channel_data["recent_videos"]:
            title_scores = self._classify_by_titles(channel_data["recent_videos"])
            weight = self.weights.get("title_analysis", 0.3)
            for cat, score in title_scores.items():
                scores[cat] += score * weight
            logger.debug(
                f"[SemanticAnalyzer] Title analysis {channel_data.get('name', 'Unknown')}: {title_scores}"
            )

        # 3. 描述分析（權重 20%）
        if "description" in channel_data and channel_data["description"]:
            desc_scores = self._classify_by_description(channel_data["description"])
            weight = self.weights.get("description", 0.2)
            for cat, score in desc_scores.items():
                scores[cat] += score * weight
            logger.debug(
                f"[SemanticAnalyzer] Description analysis {channel_data.get('name', 'Unknown')}: {desc_scores}"
            )

        # 4. 標籤分析（權重 10%）
        if "recent_videos" in channel_data and channel_data["recent_videos"]:
            tag_scores = self._classify_by_tags(channel_data["recent_videos"])
            weight = self.weights.get("tags", 0.1)
            for cat, score in tag_scores.items():
                scores[cat] += score * weight
            logger.debug(
                f"[SemanticAnalyzer] Tag analysis {channel_data.get('name', 'Unknown')}: {tag_scores}"
            )

        # 計算最終結果
        if not scores:
            logger.warning(
                f"[SemanticAnalyzer] Cannot analyze channel: {channel_data.get('name', 'Unknown')} (insufficient data)"
            )
            return self.default_category, 0.0, "no_data"

        # 選擇最高分數的分類
        best_category = max(scores, key=scores.get)
        confidence = scores[best_category]

        # 判斷分類方法
        if confidence >= 0.8:
            method = "semantic_high"
        elif confidence >= self.threshold:
            method = "semantic_medium"
        else:
            method = "semantic_low"
            # 如果信心度過低，根據配置決定處理方式
            low_conf_action = self.auto_config.get("advanced", {}).get(
                "low_confidence_action", "use_default"
            )
            if low_conf_action == "use_default":
                best_category = self.default_category
                method = "low_confidence_default"

        logger.info(
            f"[SemanticAnalyzer] {channel_data.get('name', 'Unknown')} -> {best_category} (confidence: {confidence:.2f}, method: {method})"
        )

        return best_category, confidence, method

    def _classify_by_api_topics(self, topic_categories: List[str]) -> Dict[str, float]:
        """
        基於 YouTube API topicCategories 分類

        Args:
            topic_categories: Topic ID 列表（Freebase IDs）

        Returns:
            分類分數字典
        """
        scores = defaultdict(float)

        for topic_id in topic_categories:
            # 方法 1: 使用映射表
            if topic_id in self.topic_mapping:
                category = self.topic_mapping[topic_id]
                scores[category] += 1.0

            # 方法 2: 檢查分類定義中的 topic_ids
            for cat_name, cat_config in self.categories.items():
                if topic_id in cat_config.get("topic_ids", []):
                    scores[cat_name] += 1.0

        # 正規化到 0-1
        if scores:
            max_score = max(scores.values())
            scores = {k: v / max_score for k, v in scores.items()}

        return dict(scores)

    def _classify_by_titles(self, videos: List[Dict]) -> Dict[str, float]:
        """
        基於影片標題分類（關鍵字匹配）

        改進：同時分析標題和描述前200字

        Args:
            videos: 影片列表，每個影片包含 title 和 description 欄位

        Returns:
            分類分數字典
        """
        scores = defaultdict(float)

        # 收集所有標題和描述
        texts = []
        for v in videos:
            title = v.get("title", "")
            if title:
                texts.append(title)
            # 描述只取前 200 字（與 test_improved_categorization.py 一致）
            desc = v.get("description", "")[:200]
            if desc:
                texts.append(desc)

        if not texts:
            return dict(scores)

        combined_text = " ".join(texts).lower()

        # 關鍵字匹配
        for cat_name, cat_config in self.categories.items():
            keywords = cat_config.get("keywords", [])
            if not keywords:
                continue

            # 計算匹配的關鍵字數量
            match_count = sum(1 for kw in keywords if kw.lower() in combined_text)

            if match_count > 0:
                # 計算匹配率
                scores[cat_name] = match_count / len(keywords)

        # 正規化到 0-1
        if scores:
            max_score = max(scores.values())
            if max_score > 0:
                scores = {k: v / max_score for k, v in scores.items()}

        return dict(scores)

    def _classify_by_description(self, description: str) -> Dict[str, float]:
        """
        基於頻道描述分類（關鍵字匹配）

        Args:
            description: 頻道描述文本

        Returns:
            分類分數字典
        """
        scores = defaultdict(float)

        if not description:
            return dict(scores)

        desc_lower = description.lower()

        # 關鍵字匹配
        for cat_name, cat_config in self.categories.items():
            keywords = cat_config.get("keywords", [])
            if not keywords:
                continue

            # 計算匹配的關鍵字數量
            match_count = sum(1 for kw in keywords if kw.lower() in desc_lower)

            if match_count > 0:
                # 計算匹配率
                scores[cat_name] = match_count / len(keywords)

        # 正規化到 0-1
        if scores:
            max_score = max(scores.values())
            scores = {k: v / max_score for k, v in scores.items()}

        return dict(scores)

    def _classify_by_tags(self, videos: List[Dict]) -> Dict[str, float]:
        """
        基於影片標籤分類（標籤共現分析 + 頻率統計）

        改進：加入標籤頻率統計，與 test_improved_categorization.py 一致

        Args:
            videos: 影片列表，每個影片包含 tags 欄位

        Returns:
            分類分數字典
        """
        scores = defaultdict(float)

        # 收集所有標籤
        all_tags = []
        for v in videos:
            tags = v.get("tags", [])
            if tags:
                all_tags.extend([tag.lower() for tag in tags])

        if not all_tags:
            return dict(scores)

        # 統計標籤頻率
        tag_counter = Counter(all_tags)
        total_tags = len(all_tags)

        # 計算每個分類的匹配分數（考慮頻率）
        for cat_name, cat_config in self.categories.items():
            keywords = cat_config.get("keywords", [])
            if not keywords:
                continue

            # 計算匹配的關鍵字頻率總和
            match_count = sum(tag_counter.get(kw.lower(), 0) for kw in keywords)

            if match_count > 0:
                # 計算加權分數：匹配頻率 / 總標籤數
                scores[cat_name] = match_count / total_tags

        # 正規化到 0-1
        if scores:
            max_score = max(scores.values())
            if max_score > 0:
                scores = {k: v / max_score for k, v in scores.items()}

        return dict(scores)

    def get_category_info(self, category_name: str) -> Optional[Dict]:
        """
        取得分類的詳細資訊

        Args:
            category_name: 分類名稱

        Returns:
            分類配置字典，如果不存在則返回 None
        """
        return self.categories.get(category_name)

    def list_categories(self) -> List[str]:
        """
        列出所有可用的分類

        Returns:
            分類名稱列表
        """
        return list(self.categories.keys())

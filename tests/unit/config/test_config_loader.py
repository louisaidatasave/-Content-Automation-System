"""
測試 ConfigLoader 功能
"""

import sys
from pathlib import Path

# 添加 src 到路徑
sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent / "src"))

from core.config_loader import ConfigLoader


def test_load_all():
    """測試載入所有配置"""
    print("\n" + "=" * 60)
    print("測試 1: 載入所有配置")
    print("=" * 60)

    loader = ConfigLoader(config_dir="config")
    config = loader.load_all()

    print(f"✓ 配置載入成功")
    print(f"  - 配置鍵數量: {len(config)}")
    print(f"  - 主要配置項: {list(config.keys())}")

    return config


def test_validate():
    """測試配置驗證"""
    print("\n" + "=" * 60)
    print("測試 2: 配置驗證")
    print("=" * 60)

    loader = ConfigLoader(config_dir="config")
    loader.load_all()

    is_valid = loader.validate()

    if is_valid:
        print("✓ 配置驗證通過")
    else:
        print("✗ 配置驗證失敗")

    return is_valid


def test_get_config():
    """測試獲取配置值"""
    print("\n" + "=" * 60)
    print("測試 3: 獲取配置值")
    print("=" * 60)

    loader = ConfigLoader(config_dir="config")
    loader.load_all()

    test_keys = [
        "system.name",
        "system.version",
        "system.mode",
        "database.path",
        "download.max_concurrent",
        "logging.level",
    ]

    for key in test_keys:
        value = loader.get(key)
        print(f"  {key}: {value}")

    print("✓ 配置值獲取成功")


# ==========================================================================
# [V2.1] 以下測試已刪除 - 對應的 ConfigLoader 方法已遷移至 DB 模式
#
# 已刪除的測試:
# - test_channels_version()   - 使用 get_latest_channels_version()
# - test_enabled_channels()   - 使用 get_enabled_channels()
# - test_merge_config()       - 使用 merge_channel_config()
#
# 頻道配置現在從 DB 載入，由 modules/queue/config_loader.py 處理
# 詳見: .docs/技術文件/20260123/02.1_Thread Manager + Health Checks _FIX_V2.md
# ==========================================================================


def main():
    """執行所有測試"""
    print("\n" + "=" * 60)
    print("ConfigLoader 功能測試")
    print("=" * 60)

    try:
        # 測試 1: 載入配置
        config = test_load_all()

        # 測試 2: 驗證配置
        is_valid = test_validate()

        if not is_valid:
            print("\n⚠ 配置驗證失敗，請檢查配置文件")
            return

        # 測試 3: 獲取配置值
        test_get_config()

        # [V2.1] 測試 4, 5, 6 已刪除 - channels 功能已遷移至 DB

        print("\n" + "=" * 60)
        print("✓ 所有測試通過！")
        print("=" * 60)

    except Exception as e:
        print(f"\n✗ 測試失敗: {e}")
        import traceback

        traceback.print_exc()


if __name__ == "__main__":
    main()

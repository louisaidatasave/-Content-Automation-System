"""
單元測試：分流規則管理
不需要外部依賴，純邏輯測試
"""

import sys
from pathlib import Path

# 添加 src 到路徑
sys.path.insert(0, str(Path(__file__).parent.parent.parent / 'src'))

from network.routing_rules import RoutingRules


def test_default_rules():
    """測試預設規則"""
    config = {}
    rules = RoutingRules(config)
    
    rule_list = rules.get_rules()
    
    # 驗證有預設規則
    assert len(rule_list) > 0
    
    # 驗證 YouTube 規則存在
    youtube_rules = rules.get_youtube_rules()
    assert len(youtube_rules) > 0
    assert any('youtube.com' in rule for rule in youtube_rules)
    
    print("✓ 預設規則測試通過")


def test_add_remove_rule():
    """測試添加和移除規則"""
    config = {}
    rules = RoutingRules(config)
    
    # 添加規則
    test_rule = "DOMAIN-SUFFIX,test.com,PROXY"
    rules.add_rule(test_rule)
    
    assert test_rule in rules.get_rules()
    print("✓ 添加規則測試通過")
    
    # 移除規則
    rules.remove_rule(test_rule)
    assert test_rule not in rules.get_rules()
    print("✓ 移除規則測試通過")


def test_validate_rule():
    """測試規則驗證"""
    config = {}
    rules = RoutingRules(config)
    
    # 有效規則
    assert rules.validate_rule("DOMAIN-SUFFIX,youtube.com,PROXY")
    assert rules.validate_rule("IP-CIDR,192.168.0.0/16,DIRECT")
    assert rules.validate_rule("GEOIP,CN,DIRECT")
    
    # 無效規則
    assert not rules.validate_rule("INVALID")
    assert not rules.validate_rule("youtube.com")
    
    print("✓ 規則驗證測試通過")


def test_reset_to_default():
    """測試重置為預設規則"""
    config = {}
    rules = RoutingRules(config)
    
    # 添加自訂規則
    rules.add_rule("DOMAIN-SUFFIX,test.com,PROXY")
    
    # 重置
    rules.reset_to_default()
    
    # 驗證自訂規則已移除
    assert "DOMAIN-SUFFIX,test.com,PROXY" not in rules.get_rules()
    
    # 驗證預設規則存在
    assert len(rules.get_rules()) > 0
    
    print("✓ 重置規則測試通過")


if __name__ == '__main__':
    print("\n" + "="*60)
    print("單元測試：分流規則管理")
    print("="*60 + "\n")
    
    test_default_rules()
    test_add_remove_rule()
    test_validate_rule()
    test_reset_to_default()
    
    print("\n" + "="*60)
    print("✓ 所有測試通過")
    print("="*60)

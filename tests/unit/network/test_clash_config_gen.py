"""
單元測試：Clash 配置生成器
測試 Clash YAML 配置的生成功能
"""

import sys
import yaml
from pathlib import Path

# 添加 src 到路徑
sys.path.insert(0, str(Path(__file__).parent.parent.parent / 'src'))

from network.routing_rules import RoutingRules


def test_generate_basic_config():
    """測試生成基本配置（無節點）"""
    print("\n[測試 1] 生成基本配置（無節點）")
    
    config = {
        'clash': {
            'proxy': {'http_port': 7890, 'socks_port': 7891},
            'api': {'host': '127.0.0.1', 'port': 9090},
            'log_level': 'info'
        }
    }
    
    rules = RoutingRules(config)
    clash_config = rules.generate_clash_config()
    
    # 驗證基本欄位
    assert 'port' in clash_config
    assert 'socks-port' in clash_config
    assert 'proxies' in clash_config
    assert 'proxy-groups' in clash_config
    assert 'rules' in clash_config
    
    # 驗證端口
    assert clash_config['port'] == 7890
    assert clash_config['socks-port'] == 7891
    
    # 驗證至少有 DIRECT 節點
    assert len(clash_config['proxies']) >= 1
    assert clash_config['proxies'][0]['name'] == 'DIRECT'
    
    # 驗證代理組
    assert len(clash_config['proxy-groups']) >= 1
    assert clash_config['proxy-groups'][0]['name'] == 'PROXY'
    
    # 驗證規則
    assert len(clash_config['rules']) > 0
    
    print("✓ 基本配置生成正確")
    print(f"  - 節點數: {len(clash_config['proxies'])}")
    print(f"  - 代理組數: {len(clash_config['proxy-groups'])}")
    print(f"  - 規則數: {len(clash_config['rules'])}")


def test_generate_config_with_nodes():
    """測試生成配置（含節點）"""
    print("\n[測試 2] 生成配置（含節點）")
    
    config = {
        'clash': {
            'proxy': {'http_port': 7890, 'socks_port': 7891},
            'api': {'host': '127.0.0.1', 'port': 9090}
        }
    }
    
    # 模擬節點
    nodes = [
        {
            'name': '測試節點1',
            'type': 'vmess',
            'server': '1.2.3.4',
            'port': 443
        },
        {
            'name': '測試節點2',
            'type': 'trojan',
            'server': '5.6.7.8',
            'port': 443
        }
    ]
    
    rules = RoutingRules(config)
    clash_config = rules.generate_clash_config(nodes=nodes)
    
    # 驗證節點數量（DIRECT + 2個節點）
    assert len(clash_config['proxies']) == 3
    
    # 驗證節點名稱
    proxy_names = [p['name'] for p in clash_config['proxies']]
    assert 'DIRECT' in proxy_names
    assert '測試節點1' in proxy_names
    assert '測試節點2' in proxy_names
    
    # 驗證代理組包含所有節點
    proxy_group = clash_config['proxy-groups'][0]
    assert '測試節點1' in proxy_group['proxies']
    assert '測試節點2' in proxy_group['proxies']
    
    print("✓ 含節點配置生成正確")
    print(f"  - 總節點數: {len(clash_config['proxies'])}")


def test_yaml_format():
    """測試 YAML 格式有效性"""
    print("\n[測試 3] YAML 格式驗證")
    
    config = {'clash': {'proxy': {'http_port': 7890, 'socks_port': 7891}}}
    rules = RoutingRules(config)
    clash_config = rules.generate_clash_config()
    
    # 轉換為 YAML 字串
    try:
        yaml_str = yaml.safe_dump(clash_config, allow_unicode=True)
        
        # 嘗試解析回來
        parsed = yaml.safe_load(yaml_str)
        
        # 驗證解析後的結構
        assert 'port' in parsed
        assert 'proxies' in parsed
        assert 'rules' in parsed
        
        print("✓ YAML 格式有效")
        print(f"  - YAML 大小: {len(yaml_str)} 字節")
        
    except Exception as e:
        print(f"✗ YAML 格式錯誤: {e}")
        raise


def test_save_config():
    """測試保存配置到文件"""
    print("\n[測試 4] 保存配置文件")
    
    config = {'clash': {'proxy': {'http_port': 7890, 'socks_port': 7891}}}
    rules = RoutingRules(config)
    
    # 測試文件路徑
    test_file = Path('data/network/test_clash_config.yaml')
    
    # 生成並保存
    success = rules.generate_and_save(str(test_file))
    
    assert success, "保存應該成功"
    assert test_file.exists(), "文件應該存在"
    
    # 驗證文件內容
    with open(test_file, 'r', encoding='utf-8') as f:
        loaded = yaml.safe_load(f)
    
    assert 'port' in loaded
    assert 'proxies' in loaded
    
    # 清理測試文件
    test_file.unlink()
    
    print("✓ 配置保存成功")


def test_proxy_groups():
    """測試代理組生成"""
    print("\n[測試 5] 代理組生成")
    
    config = {}
    rules = RoutingRules(config)
    
    # 測試空節點
    groups = rules.generate_proxy_groups([])
    assert len(groups) == 1
    assert groups[0]['name'] == 'PROXY'
    assert 'DIRECT' in groups[0]['proxies']
    
    # 測試有節點
    nodes = [
        {'name': '節點1'},
        {'name': '節點2'}
    ]
    groups = rules.generate_proxy_groups(nodes)
    assert len(groups[0]['proxies']) == 3  # DIRECT + 2個節點
    
    print("✓ 代理組生成正確")


if __name__ == '__main__':
    print("\n" + "="*60)
    print("單元測試：Clash 配置生成器")
    print("="*60)
    
    try:
        test_generate_basic_config()
        test_generate_config_with_nodes()
        test_yaml_format()
        test_save_config()
        test_proxy_groups()
        
        print("\n" + "="*60)
        print("✓ 所有測試通過")
        print("="*60)
        
    except Exception as e:
        print(f"\n✗ 測試失敗: {e}")
        import traceback
        traceback.print_exc()

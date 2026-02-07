# 網路架構優化 v2 - 熱備援設計

## 1. 問題分析

### 1.1 目前架構的瓶頸

```
┌─────────────────────────────────────────────────────────┐
│                    目前架構 (被動切換)                    │
├─────────────────────────────────────────────────────────┤
│                                                         │
│   下載請求 ──→ 節點 A ──→ YouTube                       │
│                  │                                      │
│                  ↓ (失敗)                               │
│              等待 5-120 秒                              │
│                  ↓                                      │
│              重試 (同節點)                              │
│                  ↓ (再失敗)                             │
│              等待更久...                                │
│                  ↓                                      │
│              最終切換節點                               │
│                                                         │
└─────────────────────────────────────────────────────────┘

問題：
- 切換延遲：5-120 秒指數退避
- 重試浪費：用同一個壞節點重試多次
- 沒有預備：備用節點沒有預先連線
```

### 1.2 SnapTube 的優勢 (參考)

| 技術 | SnapTube | YTAUTO_V2 |
|------|----------|-----------|
| 架構 | 伺服器代理 | 客戶端直連 |
| IP 池 | 數百個伺服器 IP | 單一 Clash 節點 |
| 多線程 | ✅ 內建 | ⚠️ 有限支援 |
| 備援 | ✅ 自動負載均衡 | ❌ 被動切換 |

---

## 2. 驗證結果：Clash 內建方案

### 2.1 重大發現

**Clash 已經內建 `fallback` 類型，可自動實現熱備援！**

不需要自建 `HotStandbyManager`，直接使用 Clash 配置即可。

### 2.2 Clash Fallback 機制

```yaml
# Clash 內建的 fallback 類型
proxy-groups:
  - name: "auto-fallback"
    type: fallback
    proxies:
      - node-A    # 主要節點
      - node-B    # 備援節點 1
      - node-C    # 備援節點 2
    url: 'http://www.gstatic.com/generate_204'
    interval: 60   # 每 60 秒健康檢查
```

**工作原理：**
1. Clash 定期 ping 所有節點 (interval)
2. 優先使用列表中第一個可用節點
3. 當前節點失敗時，自動切換到下一個可用節點
4. 無需應用層介入，Clash 自動處理

### 2.3 方案比較

| 方案 | 複雜度 | 切換速度 | 建議 |
|------|--------|----------|------|
| 自建 HotStandbyManager | 高 | 1-3 秒 | ❌ 重複造輪子 |
| Clash fallback 類型 | 低 | < 1 秒 | ✅ **推薦** |
| Clash + 應用層監控 | 中 | < 1 秒 | ✅ 最佳組合 |

---

## 3. 推薦方案：Clash Fallback + 應用層監控

### 3.1 架構圖

```
┌─────────────────────────────────────────────────────────┐
│                    推薦架構 (Clash Fallback)             │
├─────────────────────────────────────────────────────────┤
│                                                         │
│   ┌─────────────────────────────────────────┐          │
│   │  Clash Fallback Group                    │          │
│   │  ┌─────┐  ┌─────┐  ┌─────┐             │          │
│   │  │ A   │  │ B   │  │ C   │             │          │
│   │  │主要 │  │備援1│  │備援2│             │          │
│   │  └──┬──┘  └──┬──┘  └──┬──┘             │          │
│   │     │        │        │                 │          │
│   │     └────────┼────────┘                 │          │
│   │              ↓                          │          │
│   │     Clash 自動選擇可用節點              │          │
│   └─────────────────────────────────────────┘          │
│                  │                                      │
│                  ↓                                      │
│            ┌─────────┐                                 │
│            │ YouTube │                                 │
│            └─────────┘                                 │
│                                                         │
│   ┌─────────────────────────────────────────┐          │
│   │  YTAUTO_V2 應用層                        │          │
│   │  - 監控 Clash 切換事件                   │          │
│   │  - 更新 UI 顯示當前節點                  │          │
│   │  - 記錄切換日誌                          │          │
│   └─────────────────────────────────────────┘          │
│                                                         │
└─────────────────────────────────────────────────────────┘
```

### 3.2 實作步驟

#### Step 1: 修改 Clash 配置生成

```python
# routing_rules.py 修改
def generate_proxy_groups(self, verified_nodes):
    """生成使用 fallback 類型的代理組"""
    return {
        'proxy-groups': [
            {
                'name': 'PROXY',
                'type': 'fallback',  # 改為 fallback
                'proxies': [node['name'] for node in verified_nodes],
                'url': 'http://www.gstatic.com/generate_204',
                'interval': 60,  # 每 60 秒檢查
            }
        ]
    }
```

#### Step 2: 監控 Clash 切換事件

```python
# 新增：clash_monitor.py
class ClashMonitor:
    """監控 Clash 代理切換"""
    
    def __init__(self, clash_api):
        self.clash_api = clash_api
        self.current_proxy = None
    
    def check_proxy_change(self):
        """檢查代理是否切換"""
        new_proxy = self.clash_api.get_current_proxy('PROXY')
        
        if new_proxy != self.current_proxy:
            logger.info(f"[ClashMonitor] 代理切換: {self.current_proxy} → {new_proxy}")
            self.current_proxy = new_proxy
            
            # 發布事件
            event_bus.publish(EventType.PROXY_CHANGED, {
                'old': self.current_proxy,
                'new': new_proxy
            })
```

#### Step 3: 簡化 error_handler.py

```python
# 不再需要複雜的節點切換邏輯
# Clash fallback 會自動處理

def handle_error(self, video_id, error, retry_count):
    error_type = self.classify_error(error)
    
    if error_type in [ErrorType.NETWORK, ErrorType.TIMEOUT]:
        # 簡單重試，Clash 會自動切換節點
        if retry_count < self.max_retries:
            delay = min(5, retry_count + 1)  # 最多等 5 秒
            time.sleep(delay)
            return {'should_retry': True, 'retry_count': retry_count + 1}
    
    # ... 其他錯誤處理
```

---

## 4. 配置設計

### 4.1 Clash 配置範例

```yaml
# clash_config.yaml
proxy-groups:
  - name: "PROXY"
    type: fallback
    proxies:
      - "香港-01"
      - "香港-02"
      - "日本-01"
      - "美國-01"
    url: 'http://www.gstatic.com/generate_204'
    interval: 60
    
  # 可選：YouTube 專用組
  - name: "YouTube"
    type: fallback
    proxies:
      - "美國-01"
      - "日本-01"
      - "香港-01"
    url: 'https://www.youtube.com/favicon.ico'
    interval: 120
```

### 4.2 應用配置

```yaml
# config.yaml
network:
  # Clash fallback 設定
  fallback:
    enabled: true
    health_check_interval: 60  # 秒
    health_check_url: 'http://www.gstatic.com/generate_204'
  
  # 應用層監控
  monitor:
    enabled: true
    check_interval: 30  # 每 30 秒檢查一次當前代理
    log_switches: true  # 記錄切換日誌
```

---

## 5. 效能預估

### 5.1 切換延遲比較

| 場景 | 目前架構 | Clash Fallback |
|------|----------|----------------|
| 首次失敗 | 5 秒等待 + 重試 | < 1 秒自動切換 |
| 二次失敗 | 15 秒等待 | 已經在用備援節點 |
| 節點恢復 | 手動切換 | 自動恢復 |

### 5.2 成功率預估

| 指標 | 目前 | Clash Fallback |
|------|------|----------------|
| 單次下載成功率 | ~70% | ~90% |
| 重試後成功率 | ~85% | ~98% |
| 平均重試次數 | 2-3 次 | 0-1 次 |

---

## 6. 實作優先級

### Phase 1: 啟用 Clash Fallback (最優先)
- [ ] 修改 `routing_rules.py` 生成 fallback 類型配置
- [ ] 調整 `interval` 為 60 秒
- [ ] 測試自動切換功能

### Phase 2: 應用層監控
- [ ] 新增 `ClashMonitor` 類別
- [ ] 監控代理切換事件
- [ ] UI 顯示當前使用的節點

### Phase 3: 優化
- [ ] 根據 YouTube 專用測試 URL
- [ ] 節點優先級排序
- [ ] 切換統計和報告

---

## 7. 風險與注意事項

### 7.1 Clash Fallback 限制
- `interval` 最小建議 60 秒，太頻繁會增加負載
- 節點順序很重要，第一個可用的會被使用
- 所有節點都失敗時，流量會直連

### 7.2 與現有系統整合
- `NodeSwitcher` 可以簡化或移除
- `NodePoolManager` 仍需保留（管理節點池）
- `error_handler` 可以簡化重試邏輯

---

## 8. 相關檔案

| 檔案 | 修改內容 |
|------|----------|
| `src/network/routing_rules.py` | 生成 fallback 類型配置 |
| `src/network/node_switcher.py` | 簡化或移除 |
| `src/modules/downloader/error_handler.py` | 簡化重試邏輯 |
| `src/network/clash_monitor.py` | 新增：監控切換事件 |

---

## 9. 驗證來源

- Clash 官方文檔：fallback 類型說明
- Microsoft：Hot Standby 模式最佳實踐
- Cisco HSRP：熱備援路由協議
- GitHub Issues：Clash fallback 使用案例

---

*文件建立: 2025-11-30*
*版本: v2.1 (驗證後更新)*

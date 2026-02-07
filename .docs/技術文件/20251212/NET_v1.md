好的，讓我設計完整方案：

完整優化方案設計
架構圖
┌─────────────────────────────────────────────────────────────────┐
│                         EventBus                                 │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐          │
│  │NETWORK_READY │  │NETWORK_DOWN  │  │PROXY_CHANGED │          │
│  └──────────────┘  └──────────────┘  └──────────────┘          │
└─────────────────────────────────────────────────────────────────┘
         ▲                    ▲                    ▲
         │ publish            │ publish            │ publish
         │                    │                    │
┌────────┴────────┐          │                    │
│  NetworkService │──────────┴────────────────────┘
│                 │
│  - 啟動完成發布 NETWORK_READY
│  - 斷線發布 NETWORK_DOWN
│  - Proxy 變更發布 PROXY_CHANGED
└─────────────────┘
         
         │ subscribe
         ▼
┌─────────────────┐
│ DownloadService │
│                 │
│  - 收到 NETWORK_DOWN → 暫停佇列
│  - 收到 NETWORK_READY → 恢復佇列
│  - 下載前檢查網路狀態
└─────────────────┘
修改清單
1. core/event_bus.py - 新增事件類型
# 新增網路事件
NETWORK_READY = "network.ready"           # 網路服務準備就緒
NETWORK_DOWN = "network.down"             # 網路不可用
NETWORK_RECOVERED = "network.recovered"   # 網路恢復
PROXY_AVAILABLE = "proxy.available"       # Proxy 可用
PROXY_UNAVAILABLE = "proxy.unavailable"   # Proxy 不可用
2. network/service.py - 發布網路事件
啟動完成後發布 NETWORK_READY
健康檢查失敗發布 NETWORK_DOWN
恢復後發布 NETWORK_RECOVERED
Proxy 注入時發布 PROXY_AVAILABLE
3. modules/downloader/ytdlp_wrapper.py - 加入續傳參數
cmd.append('--continue')        # 強制續傳
cmd.append('--no-overwrites')   # 不覆蓋
4. modules/downloader/service.py - 網路感知
訂閱網路事件
新增 _paused 狀態
_poll_loop 檢查暫停狀態
新增 pause() / resume() 方法
5. modules/queue/manager.py - 佇列暫停
新增 is_paused 狀態
poll_queue() 檢查暫停狀態
6. network/health_checker.py - 發布事件
檢查失敗時發布 NETWORK_DOWN
恢復成功時發布 NETWORK_RECOVERED
流程設計
啟動流程：

1. NetworkService 初始化
2. Clash 啟動完成
3. 發布 NETWORK_READY
4. DownloadService 收到事件
5. 開始處理佇列
斷線流程：

1. HealthChecker 檢測到斷線
2. 發布 NETWORK_DOWN
3. DownloadService 收到事件
4. 暫停佇列（不再取新任務）
5. 進行中的下載繼續（yt-dlp 自己處理）
恢復流程：

1. HealthChecker 檢測到恢復
2. 發布 NETWORK_RECOVERED
3. DownloadService 收到事件
4. 恢復佇列
5. 繼續處理任務
檔案修改總覽
| 檔案 | 修改內容 | |------|----------| | core/event_bus.py | 新增 5 個網路事件類型 | | network/service.py | 發布 NETWORK_READY, PROXY_AVAILABLE | | network/health_checker.py | 發布 NETWORK_DOWN, NETWORK_RECOVERED | | modules/downloader/service.py | 訂閱事件、暫停/恢復機制 | | modules/downloader/ytdlp_wrapper.py | 加入 --continue, --no-overwrites | | modules/queue/manager.py | 暫停狀態檢查 |
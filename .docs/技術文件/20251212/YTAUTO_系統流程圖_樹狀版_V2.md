================================================================================
YTAUTO V2 - 系統流程圖（樹狀結構）V3 版本
================================================================================

【V3 版本說明】2025-11 優化
- 架構模式：Modular Monolith（按職責分組）
- 服務合併：9 個區塊 → 6 個服務
- [4+5] IndexingService：索引+佇列合併（發現→排隊）
- [6+7+8] DownloadService：下載+後處理+輸出合併（取得→處理→輸出）
- 技術驗證：基於 2024-2025 網路技術資料驗證

【V2 版本說明】
- V2 版本：重新編號，新增 [3] Watch Folder 區塊
- 調整：[4] 佇列管理整合 VIP 和自動佇列
- 優化：區塊分組更清晰（輸入層、處理層、管理層）

================================================================================
V3 架構總覽（精簡版）
================================================================================

YTAUTO V2 系統（V3 架構）
│
├─ [0] Config（配置中心）
│
├─══════════════════════════════════════════════════════════════════╗
│  基礎設施層（獨立守護進程，各自排程）                              ║
├─══════════════════════════════════════════════════════════════════╝
│
├─ [0.5] NetworkService（網路服務）★ 獨立守護
│   ├─ Clash.Meta 核心管理
│   ├─ 節點池管理（每 6h）
│   ├─ 節點切換（每 3h）
│   └─ 健康檢查（每 5min）
│
├─ [1] SystemInitService（系統初始化）★ 獨立守護
│   ├─ 資料庫初始化（SQLite WAL）
│   ├─ FFmpeg/yt-dlp 檢查
│   └─ yt-dlp 更新（每 3 天）
│
├─ [2] SubscriptionSyncService（訂閱同步）★ 獨立守護
│   ├─ YouTube API 同步
│   ├─ 自動分類（22 類）
│   └─ 每日同步（凌晨 2 點）
│
├─ [3] WatchFolderService（Watch Folder）★ 獨立守護
│   ├─ watchdog 監控
│   └─ VIP/普通/播放清單
│
├─══════════════════════════════════════════════════════════════════╗
│  業務處理層（統一調度）                                           ║
├─══════════════════════════════════════════════════════════════════╝
│
├─ [4+5] IndexingService（索引+佇列）★ 合併
│   ├─ 影片索引（RSS/yt-dlp）
│   ├─ 過濾引擎
│   ├─ 優先級計算
│   └─ 佇列管理（SQLite）
│
└─ [6+7+8] DownloadService（下載+後處理+輸出）★ 合併
    ├─ 下載執行（yt-dlp）
    ├─ 後處理（元數據、縮圖、字幕）
    └─ 輸出管理（命名、通知）

================================================================================
詳細流程圖（保留 V2 細節供參考）
================================================================================

YTAUTO V2 系統
│
├─ [0] Config（配置中心，獨立區塊）
│   │
│   ├─ 技術實施：YAML + Python
│   │   ├─ 解析器：PyYAML 6.0+
│   │   ├─ 驗證：jsonschema（可選）
│   │   └─ 熱重載：watchdog 3.0+（監控檔案變更）
│   │
│   ├─ 配置檔案定義
│   │   ├─ config.yaml（全域配置）
│   │   │   ├─ 路徑：./config/config.yaml
│   │   │   ├─ 資料庫路徑、並發數、輸出路徑等
│   │   │   └─ 全域預設值
│   │   ├─ channels.yaml（頻道列表，版本化管理）
│   │   │   ├─ 路徑：./config/channels_VX.yaml
│   │   │   ├─ 版本控制：V1, V2, V3...（自動遞增）
│   │   │   └─ 頻道訂閱、分類、優先級設定
│   │   ├─ presets.yaml（預設模板）
│   │   │   ├─ 路徑：./config/presets.yaml
│   │   │   ├─ TV Show by Date（Plex/Jellyfin 格式）
│   │   │   ├─ Music Collection（音樂收藏格式）
│   │   │   ├─ Podcast Style（播客格式）
│   │   │   └─ Custom Templates（自訂模板）
│   │   ├─ rules.yaml（過濾規則）
│   │   │   ├─ 路徑：./config/rules.yaml
│   │   │   └─ 全域過濾規則、分類規則、頻道規則
│   │   ├─ node_sources.yaml（[0.5.2] 節點來源配置）
│   │   │   ├─ 路徑：./config/node_sources.yaml
│   │   │   ├─ GitHub 免費節點源列表
│   │   │   └─ 訂閱格式、更新頻率設定
│   │   └─ network.yaml（[0.5] 網路服務層配置）
│   │       ├─ 路徑：./config/network.yaml
│   │       ├─ Clash 核心配置（端口、並發數）
│   │       ├─ 節點池管理配置（更新間隔、測試超時）
│   │       ├─ 節點切換配置（切換間隔、重試次數）
│   │       └─ 健康檢查配置（檢查間隔、測試 U
│   │
│   └─ 配置載入機制
│       ├─ 啟動時載入（[1] 系統初始化）
│       │   └─ 使用：yaml.safe_load()
│       ├─ 同步時更新（[2] 訂閱同步）
│       │   └─ 原子性寫入：.tmp → rename
│       └─ 多層級合併（全域→分類→頻道）
│           └─ 使用：dict.update() 遞迴合併
│
├─ [0.5] 網路服務層（Network Service）★ 基礎設施
│   │
│   ├─ 技術實施：Clash.Meta + RESTful API
│   │   ├─ 核心引擎：Clash.Meta (mihomo)
│   │   ├─ 控制介面：RESTful API (localhost:9090)
│   │   ├─ 進程管理：subprocess + psutil
│   │   ├─ 配置格式：YAML
│   │   └─ 代理協議：HTTP/HTTPS/SOCKS5
│   │
│   ├─ 0.5.1 核心守護（Core Daemon）
│   │   ├─ 技術：subprocess.Popen + psutil 監控
│   │   ├─ 啟動 Clash 核心（隱藏窗口模式）
│   │   │   └─ 命令：subprocess.Popen(['mihomo', '-f', 'config.yaml'], creationflags=CREATE_NO_WINDOW)
│   │   ├─ 監聽 stdout/stderr（記錄日誌）
│   │   │   └─ 實時解析核心輸出，記錄到系統日誌
│   │   ├─ 三層健康檢查（每 30 秒）
│   │   │   ├─ 進程存活：psutil.process_exists('mihomo.exe')
│   │   │   ├─ API 響應：GET http://127.0.0.1:9090/version
│   │   │   └─ 代理可用：測試 https://www.google.com 連通性
│   │   └─ 崩潰自動重啟（5 秒內重啟）
│   │       └─ 記錄崩潰日誌並發送通知
│   │
│   ├─ 0.5.2 節點清單管理器（Node Pool Manager）★ 免費節點專用
│   │   ├─ 技術：HTTP 抓取 + 快速測試 + 本地清單
│   │   ├─ 節點來源配置
│   │   │   ├─ 配置檔：config/node_sources.yaml
│   │   │   ├─ GitHub 免費節點源
│   │   │   │   ├─ https://raw.githubusercontent.com/xxx/main/nodes.txt
│   │   │   │   ├─ https://raw.githubusercontent.com/yyy/main/sub.txt
│   │   │   │   └─ 支援多個來源（提高可用性）
│   │   │   └─ 訂閱格式支援
│   │   │       ├─ Base64 訂閱（自動解碼）
│   │   │       ├─ Clash 訂閱（YAML 格式）
│   │   │       └─ 原始節點連結（vmess://, trojan://, ss://）
│   │   │
│   │   ├─ 自動更新機制（背景運行）
│   │   │   ├─ 更新頻率：每 6 小時（免費節點變動快）
│   │   │   ├─ 定時任務：APScheduler.add_job(update_pool, 'interval', hours=6)
│   │   │   ├─ 更新流程
│   │   │   │   ├─ 1. 從所有來源抓取節點
│   │   │   │   │   └─ 並行抓取：ThreadPoolExecutor(max_workers=5)
│   │   │   │   ├─ 2. 解析節點資訊（協議、伺服器、端口）
│   │   │   │   │   └─ 支援：vmess, trojan, ss, ssr, vless
│   │   │   │   ├─ 3. 快速連通性測試（只測 TCP 連接）
│   │   │   │   │   ├─ 超時：3 秒（快速篩選）
│   │   │   │   │   ├─ 並行測試：ThreadPoolExecutor(max_workers=20)
│   │   │   │   │   └─ 測試方法：socket.connect((server, port))
│   │   │   │   ├─ 4. 保存可用節點到本地清單
│   │   │   │   │   └─ 檔案：data/nodes_pool.json
│   │   │   │   └─ 5. 更新 Clash 配置（熱重載）
│   │   │   │       └─ API：PUT /configs
│   │   │   └─ 更新失敗處理
│   │   │       ├─ 保留舊清單（不清空）
│   │   │       ├─ 記錄錯誤日誌
│   │   │       └─ 下次更新時重試
│   │   │
│   │   ├─ 節點清單結構（data/nodes_pool.json）
│   │   │   └─ 格式：
│   │   │       {
│   │   │         "nodes": [
│   │   │           {
│   │   │             "name": "免費-HK-01",
│   │   │             "type": "vmess",
│   │   │             "server": "103.x.x.x",
│   │   │             "port": 443,
│   │   │             "uuid": "xxx",
│   │   │             "alive": true,
│   │   │             "latency": 245,
│   │   │             "last_test": "2025-11-23 10:00:00",
│   │   │             "success_rate": 0.85,
│   │   │             "source": "github.com/xxx"
│   │   │           }
│   │   │         ],
│   │   │         "last_update": "2025-11-23 10:00:00",
│   │   │         "total_nodes": 45,
│   │   │         "alive_nodes": 12
│   │   │       }
│   │   │
│   │   ├─ 節點質量追蹤
│   │   │   ├─ 記錄每個節點的使用統計
│   │   │   │   ├─ 成功次數 / 失敗次數
│   │   │   │   ├─ 平均延遲
│   │   │   │   └─ 最後測試時間
│   │   │   ├─ 自動淘汰劣質節點
│   │   │   │   ├─ 連續失敗 > 5 次 → 移除
│   │   │   │   ├─ 成功率 < 30% → 移除
│   │   │   │   └─ 延遲 > 3000ms → 降低優先級
│   │   │   └─ 保留歷史統計（用於分析）
│   │   │       └─ 檔案：data/nodes_history.json
│   │   │
│   │   ├─ 可用節點池管理（Verified Pool）★ 2025-11 新增
│   │   │   ├─ 設計理念：符合 Health Check Pattern（業界標準）
│   │   │   │   ├─ Startup Check：啟動時驗證
│   │   │   │   ├─ Liveness Check：定期存活檢查
│   │   │   │   └─ Readiness Check：服務就緒檢查
│   │   │   │
│   │   │   ├─ 配置項（config/network.yaml → verified_pool）
│   │   │   │   ├─ min_verified_nodes: 5      # 啟動時最少需要的可用節點
│   │   │   │   ├─ max_test_per_batch: 50     # 每批最多測試的節點數
│   │   │   │   ├─ max_size: 20               # 可用池最大容量
│   │   │   │   ├─ replenish_interval: 12     # 定期補充間隔（小時）
│   │   │   │   ├─ health_check_interval: 2   # 健康檢查間隔（小時）
│   │   │   │   └─ emergency_threshold: 3     # 緊急補充閾值
│   │   │   │
│   │   │   ├─ 驗證策略（目標導向，而非固定數量）
│   │   │   │   ├─ 啟動時：驗證直到找到 5 個可用節點
│   │   │   │   ├─ 停止條件：達到目標數 或 已測試 50 個
│   │   │   │   └─ 驗證方式：通過代理訪問 YouTube
│   │   │   │
│   │   │   ├─ 定期任務
│   │   │   │   ├─ 每 12 小時：補充 5 個可用節點到可用池
│   │   │   │   ├─ 每 2 小時：健康檢查可用池，移除失效節點
│   │   │   │   └─ 可用池 < 3：觸發緊急補充
│   │   │   │
│   │   │   ├─ 持久化存儲
│   │   │   │   └─ 檔案：data/verified_nodes.json
│   │   │   │
│   │   │   └─ 終端顯示
│   │   │       ├─ [NodePool] Starting verification (target: 5 nodes, max test: 50)
│   │   │       ├─ [NodePool] [1] Verifying: [Trojan] 節點名稱
│   │   │       ├─ [NodePool]   ✓ Passed (1/5)
│   │   │       ├─ [NodePool] Reached target: 5 verified nodes found
│   │   │       └─ [NetworkService] Verified pool has 5 available nodes
│   │   │
│   │   └─ 終端顯示
│   │       ├─ [🔄] 更新節點清單：抓取 3 個來源
│   │       ├─ [✓] 發現 156 個節點，測試中...
│   │       ├─ [✓] 可用節點：12/156 (7.7%)
│   │       └─ [💾] 已更新本地清單：data/nodes_pool.json
│   │
│   ├─ 0.5.3 節點切換器（Node Switcher）★ 運行時切換
│   │   ├─ 技術：Clash API + 本地清單
│   │   ├─ 從清單中選擇節點
│   │   │   ├─ 讀取：data/nodes_pool.json
│   │   │   ├─ 排序策略（多條件）
│   │   │   │   ├─ 第一優先：成功率 > 80%
│   │   │   │   ├─ 第二優先：延遲 < 500ms
│   │   │   │   └─ 第三優先：最近測試時間（越新越好）
│   │   │   └─ 輪詢機制：依序使用，避免單一節點過載
│   │   │
│   │   ├─ 切換觸發條件
│   │   │   ├─ 自動切換（故障轉移）
│   │   │   │   ├─ 當前節點連續失敗 3 次
│   │   │   │   ├─ YouTube 連通性測試失敗
│   │   │   │   └─ 延遲 > 2000ms
│   │   │   ├─ 定時切換（分散風險，避免單一節點被濫用）
│   │   │   │   ├─ 每 3 小時自動切換
│   │   │   │   ├─ 定時任務：APScheduler.add_job(switch_node, 'interval', hours=3)
│   │   │   │   └─ 配置：auto_switch_interval: 180  # 分鐘
│   │   │   └─ 手動切換（API 觸發）
│   │   │       └─ 命令：ytauto network switch
│   │   │
│   │   ├─ 切換執行流程
│   │   │   ├─ 1. 從清單中選擇下一個可用節點
│   │   │   │   └─ 跳過：已失效、正在使用的節點
│   │   │   ├─ 2. 通過 Clash API 切換節點
│   │   │   │   └─ API：PUT /proxies/PROXY {"name": "免費-HK-01"}
│   │   │   ├─ 3. 驗證切換成功
│   │   │   │   └─ 測試：GET /proxies/PROXY 檢查當前節點
│   │   │   ├─ 4. 測試 YouTube 連通性
│   │   │   │   └─ 測試：requests.get('https://www.youtube.com')
│   │   │   └─ 5. 記錄切換日誌
│   │   │       └─ 日誌：[🔄] 切換節點：HK-01 → HK-02 (延遲: 245ms)
│   │   │
│   │   ├─ 智能重試機制
│   │   │   ├─ 切換失敗 → 嘗試下一個節點
│   │   │   ├─ 最多嘗試 5 個節點
│   │   │   └─ 全部失敗 → 觸發節點清單更新
│   │   │
│   │   └─ 終端顯示
│   │       ├─ [🔄] 切換節點：免費-HK-01 → 免費-US-03
│   │       ├─ [✓] 切換成功（延遲: 245ms）
│   │       └─ [✓] YouTube 連通性：正常
│   │
│   ├─ 0.5.4 環境注入（Environment Injection）
│   │   ├─ 技術：環境變數 + subprocess
│   │   ├─ 代理環境變數
│   │   │   ├─ HTTP_PROXY=http://127.0.0.1:7890
│   │   │   ├─ HTTPS_PROXY=http://127.0.0.1:7890
│   │   │   ├─ ALL_PROXY=socks5://127.0.0.1:7891
│   │   │   └─ NO_PROXY=localhost,127.0.0.1,192.168.*,10.*
│   │   ├─ 注入策略
│   │   │   ├─ 全域注入：os.environ.update(proxy_env)
│   │   │   └─ 按需注入：subprocess.Popen(..., env=proxy_env)
│   │   └─ 自動生效範圍
│   │       ├─ yt-dlp 自動走代理
│   │       ├─ requests 自動走代理
│   │       ├─ feedparser 自動走代理
│   │       └─ YouTube API 自動走代理
│   │
│   ├─ 0.5.5 分流規則（Routing Rules）
│   │   ├─ 技術：Clash Rule-Set
│   │   ├─ YouTube 流量（必須代理）
│   │   │   ├─ DOMAIN-SUFFIX,youtube.com,PROXY
│   │   │   ├─ DOMAIN-SUFFIX,googlevideo.com,PROXY
│   │   │   ├─ DOMAIN-SUFFIX,ytimg.com,PROXY
│   │   │   └─ DOMAIN-SUFFIX,ggpht.com,PROXY
│   │   ├─ Google API 流量（必須代理）
│   │   │   ├─ DOMAIN-SUFFIX,googleapis.com,PROXY
│   │   │   ├─ DOMAIN-SUFFIX,gstatic.com,PROXY
│   │   │   └─ DOMAIN-SUFFIX,googleusercontent.com,PROXY
│   │   ├─ 內網流量（直連）
│   │   │   ├─ IP-CIDR,192.168.0.0/16,DIRECT
│   │   │   ├─ IP-CIDR,10.0.0.0/8,DIRECT
│   │   │   ├─ IP-CIDR,172.16.0.0/12,DIRECT
│   │   │   └─ IP-CIDR,127.0.0.0/8,DIRECT
│   │   ├─ NAS 流量（直連）
│   │   │   ├─ DOMAIN-SUFFIX,local,DIRECT
│   │   │   └─ DOMAIN-SUFFIX,lan,DIRECT
│   │   ├─ 中國大陸流量（直連，可選）
│   │   │   └─ GEOIP,CN,DIRECT
│   │   └─ 其他流量（代理）
│   │       └─ MATCH,PROXY
│   │
│   └─ 0.5.6 健康檢查（Health Check）
│       ├─ 技術：定時任務 + HTTP 測試
│       ├─ 核心狀態檢查（每 1 分鐘）
│       │   ├─ 檢查 Clash 進程是否運行
│       │   ├─ 檢查 API 端口是否響應
│       │   └─ 異常時自動重啟核心
│       ├─ YouTube 連通性測試（每 5 分鐘）
│       │   ├─ 測試 URL：https://www.youtube.com
│       │   ├─ 超時設定：5 秒
│       │   └─ 失敗時觸發節點切換
│       ├─ 節點質量監控（每 5 分鐘）
│       │   ├─ 記錄當前節點的延遲和成功率
│       │   ├─ 延遲 > 1500ms 或成功率 < 80% → 切換節點
│       │   └─ 統計數據存入資料庫
│       └─ 異常通知
│           ├─ VPN 服務異常 → 發送通知
│           ├─ 所有節點失效 → 發送警報
│           └─ 使用：Apprise 通知系統
│
├─ [1] 系統初始化
│   │
│   ├─ 技術實施：Python 3.12+
│   │   ├─ 主程式：main.py
│   │   ├─ 日誌：logging + rich.logging
│   │   └─ 錯誤追蹤：rich.traceback
│   │
│   ├─ 1.0 載入配置
│   │   ├─ 從 [0] Config 載入所有配置檔案
│   │   └─ 技術：PyYAML.safe_load()
│   │
│   ├─ 1.1 初始化資料庫
│   │   ├─ 技術：SQLite 3.x (WAL mode)
│   │   │   ├─ 連接：sqlite3.connect('ytauto.db')
│   │   │   ├─ WAL 模式：PRAGMA journal_mode=WAL
│   │   │   └─ 優點：並發讀寫、效能提升
│   │   ├─ 建立表格 (videos, channels, stats)
│   │   │   ├─ videos 表新增欄位：source (auto/vip), priority (20-100)
│   │   │   └─ ORM：可選使用 SQLAlchemy 或原生 SQL
│   │   └─ 建立索引（提升查詢效能）
│   │       ├─ idx_video_id (videos.video_id)
│   │       ├─ idx_channel_id (videos.channel_id)
│   │       ├─ idx_priority (videos.priority DESC)
│   │       └─ idx_status (videos.status)
│   │
│   ├─ 1.2 啟動獨立執行緒
│   │   ├─ 技術：threading.Thread 或 concurrent.futures
│   │   ├─ Watch Folder 監控執行緒
│   │   │   └─ 使用：watchdog.observers.Observer
│   │   ├─ 佇列管理執行緒
│   │   │   └─ 使用：queue.PriorityQueue
│   │   ├─ 下載執行執行緒
│   │   │   └─ 使用：ThreadPoolExecutor(max_workers=3)
│   │   └─ 後處理執行緒
│   │       └─ 使用：threading.Thread(daemon=True)
│   │
│   └─ 1.3 健康檢查
│       ├─ 技術：定時任務 + 系統檢查
│       ├─ 啟動時檢查一次
│       │   ├─ 檢查 FFmpeg 可用性
│       │   │   └─ 執行：subprocess.run(['ffmpeg', '-version'])
│       │   └─ 檢查磁碟空間
│       │       └─ 使用：shutil.disk_usage()
│       ├─ 定期檢查（每 24 小時）
│       │   ├─ 技術：schedule 或 APScheduler
│       │   ├─ 檢查網路連線
│       │   │   └─ 測試：requests.get('https://www.youtube.com')
│       │   ├─ 驗證 OAuth Token（抓取我個人頻道數量）
│       │   │   └─ API：google-auth-oauthlib
│       │   └─ 檢查 YouTube Data API 可用性
│       │       └─ 測試：youtube.channels().list()
│       └─ 定期檢查（每 3 天）
│           ├─ 技術：subprocess + pip
│           └─ 檢查 yt-dlp 版本（自動更新到 nightly）
│               └─ 執行：pip install -U yt-dlp --pre

================================================================================
輸入層：資料來源
================================================================================

├─ [2] 訂閱同步（自動輸入源）★ 2025-11 更新 ★ 獨立守護進程
│   │
│   ├─ 運行模式：獨立守護進程（與 [0.5][1][3] 一致）
│   │   ├─ 設計理念：基礎設施層獨立運行，每個服務自帶排程器
│   │   ├─ 排程器：自己的 APScheduler 實例
│   │   ├─ 故障隔離：同步失敗不影響已有影片下載
│   │   └─ 獨立週期：與業務處理層（IndexingService、DownloadService）解耦
│   │
│   ├─ 技術實施：YouTube API + OAuth 2.0 + yt-dlp + APScheduler
│   │   ├─ OAuth 認證：google-auth-oauthlib 1.1+
│   │   ├─ API 客戶端：google-api-python-client 2.108+
│   │   ├─ 頻道數據：yt-dlp（優先）、RSS（備用）
│   │   ├─ RSS 解析：feedparser 6.0+
│   │   ├─ HTTP 請求：requests 2.31+
│   │   └─ 排程器：APScheduler 3.10+（獨立實例）
│   │
│   ├─ 2.1 取得我的訂閱頻道列表
│   │   ├─ 技術：YouTube Data API v3
│   │   │   ├─ 端點：subscriptions.list(mine=True)
│   │   │   ├─ 範圍：https://www.googleapis.com/auth/youtube.readonly
│   │   │   └─ Token：存於 youtube_token.pickle
│   │   ├─ 使用 OAuth API 呼叫（唯一方式）
│   │   ├─ 成功 → 取得頻道列表，繼續處理
│   │   └─ 失敗 → 記錄錯誤，跳過本次同步（頻道不更新）
│   │
│   ├─ 2.2 取得各頻道詳細資訊（用於自動分類）
│   │   ├─ 技術：三層策略（yt-dlp 優先）★ 改進
│   │   │
│   │   ├─ 優先：yt-dlp（最完整，含 tags）★ 新增
│   │   │   ├─ 命令：yt-dlp --dump-json --playlist-end 10 CHANNEL_URL
│   │   │   ├─ 獲取：title, description, tags（完整數據）
│   │   │   ├─ 優點：無配額限制、數據最豐富
│   │   │   └─ 超時：120 秒
│   │   │
│   │   ├─ 備用：YouTube RSS Feed（快速、無配額）
│   │   │   ├─ URL：https://www.youtube.com/feeds/videos.xml?channel_id=XXX
│   │   │   ├─ 解析：feedparser.parse()
│   │   │   ├─ 獲取：title（只有標題，無 tags）
│   │   │   └─ 限制：最新 15 個影片
│   │   │
│   │   └─ 可選：YouTube Data API v3（需要 topicCategories 時）
│   │       ├─ 端點：channels.list(id=channel_id)
│   │       └─ 配額：每個 API Key 10,000 單位/天
│   │
│   ├─ 2.3 讀取本地配置
│   │   ├─ 從 [0] Config 讀取 channels_VX.yaml（當前版本）
│   │   ├─ 路徑：config/channels/channels_vX.yaml
│   │   └─ 技術：yaml.safe_load()
│   │
│   ├─ 2.4 差異比對與合併
│   │   ├─ 技術：集合運算 + 字典比對
│   │   ├─ 比對：API 資料 vs 本地配置
│   │   │   └─ 使用：set() 差集、交集運算
│   │   ├─ 新增頻道 → 直接加入，套用預設模板（靠 added_at 判斷新舊）
│   │   │   └─ 🆕 自動分類（[2.4.1]）
│   │   ├─ 移除頻道 → 直接刪除（不保留）
│   │   └─ 名稱變更 → 直接更新名稱並記錄歷史（name_history）
│   │
│   ├─ 2.4.1 自動分類（Auto Categorization）★ 2025-11 改進
│   │   ├─ 技術：多層級語義分析
│   │   │   ├─ 分類器：SemanticCategorizer
│   │   │   ├─ 文本分析：關鍵字匹配 + Counter 頻率統計
│   │   │   └─ 配置：config/auto_categorize.yaml（22 個分類）
│   │   │
│   │   ├─ 分析維度（多層級加權）★ 權重調整
│   │   │   ├─ 影片標題 + 描述前200字（權重 50%）★ 提高
│   │   │   │   └─ 技術：關鍵字匹配（繁體+簡體）
│   │   │   ├─ 影片標籤分析（權重 30%）★ 提高
│   │   │   │   └─ 技術：Counter 頻率統計（改進）
│   │   │   ├─ 頻道描述分析（權重 20%）
│   │   │   │   └─ 技術：關鍵字匹配
│   │   │   └─ YouTube API topicCategories（權重 0%，可選）
│   │   │       └─ 使用：Freebase Topic IDs 映射
│   │   │
│   │   ├─ 分類流程
│   │   │   ├─ 1. 收集頻道數據（yt-dlp 優先）
│   │   │   │   ├─ 頻道資訊（name, description）
│   │   │   │   └─ 最近 10 個影片（title, description, tags）
│   │   │   ├─ 2. 多維度評分
│   │   │   │   ├─ 每個分類計算加權分數
│   │   │   │   └─ 正規化到 0-1 範圍
│   │   │   ├─ 3. 選擇最佳分類
│   │   │   │   └─ 取最高分數的分類
│   │   │   └─ 4. 計算信心度
│   │   │       ├─ >= 0.8: semantic_high
│   │   │       ├─ >= 0.4: semantic_medium ★ 閾值降低
│   │   │       └─ < 0.4: semantic_low → 使用預設分類
│   │   │
│   │   ├─ 分類定義（22 個分類）★ 擴充
│   │   │   ├─ 科技3C、遊戲電玩、財經投資、新聞時事
│   │   │   ├─ 教育學習、生活風格、美食烹飪、旅遊探險
│   │   │   ├─ 音樂MV、影視娛樂、動漫ACG、體育運動
│   │   │   ├─ 汽車機車、寵物動物、親子家庭、健康醫療
│   │   │   ├─ 美妝時尚、搞笑幽默、知識科普、政治評論
│   │   │   ├─ 宗教心靈、其他
│   │   │   └─ 每個分類 17-28 個關鍵字（繁體+簡體）
│   │   │
│   │   ├─ 寫入分類結果
│   │   │   ├─ category: 分類名稱（如"財經投資"）
│   │   │   ├─ category_confidence: 信心度（0-1）
│   │   │   └─ category_method: 分類方法
│   │   │
│   │   ├─ 可配置選項
│   │   │   ├─ enabled: true/false（插件式開關）
│   │   │   ├─ confidence_threshold: 0.4（閾值）★ 降低
│   │   │   └─ default_category: "未分類"
│   │   │
│   │   └─ 終端顯示
│   │       └─ [🏷️] 自動分類: 财经冷眼 → 財經投資 (信心度: 0.57)
│   │
│   ├─ 2.5 寫入新配置檔（原子性寫入）
│   │   ├─ 技術：原子性檔案操作
│   │   ├─ 寫入臨時檔：channels_v(X+1).yaml.tmp
│   │   │   └─ 使用：yaml.safe_dump()
│   │   ├─ 驗證 YAML 格式
│   │   │   └─ 重新載入：yaml.safe_load() 測試
│   │   ├─ 原子性重命名：.tmp → .yaml
│   │   │   └─ 使用：Path.replace()
│   │   └─ 版本即備份：每個版本獨立文件，不會被覆蓋
│   │
│   ├─ 2.6 更新資料庫與報告
│   │   ├─ INSERT OR REPLACE INTO channels（批次更新）
│   │   ├─ 生成同步報告：sync_report_YYYYMMDD_HHMMSS.json
│   │   └─ 發送事件：EventBus.emit('sync_completed', report)
│   │
│   └─ 2.7 獨立排程循環 ★ 新增（與 [0.5][1] 一致）
│       ├─ 技術：APScheduler（獨立實例）
│       │
│       ├─ 觸發時機（雙重觸發）
│       │   ├─ 啟動時檢查（Startup Check）★ 新增
│       │   │   ├─ main.py 啟動時立即執行一次
│       │   │   ├─ 目的：確保即時同步，避免等待定時任務
│       │   │   └─ 場景：系統關機數天後重啟、用戶新訂閱頻道後重啟
│       │   └─ 定時檢查（Scheduled Check）
│       │       ├─ 每 24 小時執行一次（凌晨 2 點）
│       │       └─ CronTrigger(hour=2, minute=0)
│       │
│       ├─ 條件式更新策略 ★ 新增
│       │   ├─ 設計原則：有變更才更新 YAML，無變更不寫入
│       │   ├─ 比對邏輯
│       │   │   ├─ 從 YouTube API 取得訂閱頻道列表
│       │   │   ├─ 與本地 channels_vX.yaml 比對
│       │   │   └─ 計算差異：新增、移除、更名
│       │   ├─ 更新條件
│       │   │   ├─ 有新增頻道 → 更新 YAML（版本號 +1）
│       │   │   ├─ 有移除頻道 → 更新 YAML（版本號 +1）
│       │   │   ├─ 有更名頻道 → 更新 YAML（版本號 +1）
│       │   │   └─ 無任何變更 → 不寫入，保持原狀
│       │   └─ 優點
│       │       ├─ 減少不必要的 I/O 操作
│       │       ├─ 版本號不會無意義增長
│       │       └─ 符合冪等性原則
│       │
│       ├─ 獨立運行理由
│       │   ├─ 故障隔離：同步失敗不影響業務處理層（IndexingService、DownloadService）
│       │   ├─ 生命週期不同：同步頻率 vs 下載頻率
│       │   ├─ 資源需求不同：API 調用 vs 下載帶寬
│       │   └─ 符合架構模式：與 [0.5][1] 保持一致
│       │
│       └─ 終端顯示
│           ├─ 啟動時（有變更）
│           │   ├─ [SubscriptionSync] 啟動中...
│           │   ├─ [🔄] 啟動時訂閱同步檢查...
│           │   ├─ [✓] 從 API 取得 156 個訂閱頻道
│           │   ├─ [📊] 差異: 新增 2 個頻道
│           │   ├─ [💾] 已更新配置: channels_v4.yaml
│           │   ├─ [📅] 每日訂閱同步: 下次執行 02:00:00
│           │   └─ [✓] [SubscriptionSync] 已啟動
│           ├─ 啟動時（無變更）
│           │   ├─ [SubscriptionSync] 啟動中...
│           │   ├─ [🔄] 啟動時訂閱同步檢查...
│           │   ├─ [✓] 訂閱同步完成：無變更
│           │   ├─ [📅] 每日訂閱同步: 下次執行 02:00:00
│           │   └─ [✓] [SubscriptionSync] 已啟動
│           └─ 定時任務觸發
│               └─ [🔄] 定時訂閱同步執行中...
│
├─ [3] Watch Folder（手動輸入源）★ 新增區塊
│   │
│   ├─ 技術實施：檔案監控 + 正則表達式
│   │   ├─ 檔案監控：watchdog 3.0+
│   │   │   ├─ Observer：watchdog.observers.Observer
│   │   │   └─ Handler：FileSystemEventHandler
│   │   ├─ 備援掃描：threading.Timer（防止 watchdog 漏事件）
│   │   ├─ 正則解析：re 模組
│   │   └─ URL 解析：urllib.parse
│   │
│   ├─ 3.1 監控檔案掃描
│   │   ├─ 技術：雙重策略
│   │   │   ├─ 主要：watchdog 事件驅動（檔案變更即觸發）
│   │   │   └─ 備援：定時掃描（每 60 秒，防止 watchdog 漏事件）
│   │   ├─ 監控路徑
│   │   │   ├─ .watch/vip.txt（VIP 插隊，priority=100）
│   │   │   ├─ .watch/normal.txt（普通佇列，priority=50）
│   │   │   └─ .watch/playlist.txt（播放清單，priority=50）
│   │   │
│   │   └─ 掃描機制
│   │       ├─ watchdog 事件監聽
│   │       │   └─ 事件：on_created, on_modified
│   │       ├─ 備援定時掃描
│   │       │   └─ 實作：threading.Timer(60, scan_all_files)
│   │       ├─ 檢測檔案變更（新增內容）
│   │       │   └─ 比對：上次讀取的行數 vs 當前行數
│   │       └─ 讀取新連結
│   │           └─ 使用：open().readlines()
│   │
│   ├─ 3.2 連結解析與驗證
│   │   ├─ 技術：正則表達式 + yt-dlp 驗證
│   │   ├─ 支援格式
│   │   │   ├─ YouTube 影片：youtube.com/watch?v=xxx, youtu.be/xxx
│   │   │   │   └─ 正則：r'(?:youtube\.com/watch\?v=|youtu\.be/)([a-zA-Z0-9_-]{11})'
│   │   │   ├─ YouTube 播放清單：youtube.com/playlist?list=xxx
│   │   │   │   └─ 正則：r'youtube\.com/playlist\?list=([a-zA-Z0-9_-]+)'
│   │   │   ├─ YouTube 頻道（4 種格式）
│   │   │   │   ├─ Handle URL：youtube.com/@handle
│   │   │   │   ├─ Custom URL：youtube.com/c/channelname
│   │   │   │   ├─ Channel ID：youtube.com/channel/UCxxxxxx
│   │   │   │   ├─ User URL：youtube.com/user/username
│   │   │   │   └─ 正則：r'youtube\.com/(?:@|c/|channel/|user/)([a-zA-Z0-9_-]+)'
│   │   │   └─ YouTube Shorts：youtube.com/shorts/xxx
│   │   │       └─ 正則：r'youtube\.com/shorts/([a-zA-Z0-9_-]{11})'
│   │   │
│   │   ├─ 連結清理
│   │   │   ├─ 技術：urllib.parse.urlparse + urlunparse
│   │   │   ├─ 移除追蹤參數（&t=, &feature=, etc.）
│   │   │   │   └─ 保留：v=, list= 等核心參數
│   │   │   ├─ 移除空行和註解
│   │   │   │   └─ 過濾：line.strip() and not line.startswith('#')
│   │   │   └─ 去除重複連結
│   │   │       └─ 使用：set() 去重
│   │   │
│   │   └─ 連結驗證
│   │       ├─ 技術：yt-dlp --dump-json（輕量驗證）
│   │       │   └─ 輸出：每個影片一行 JSON（JSON Lines 格式）
│   │       ├─ 檢查格式有效性
│   │       │   └─ 正則匹配 + URL 解析
│   │       ├─ 檢查影片是否存在（可選）
│   │       │   └─ 執行：yt-dlp --skip-download --dump-json URL
│   │       └─ 記錄無效連結到 error/
│   │           └─ 寫入：error/invalid_YYYYMMDD.txt
│   │
│   ├─ 3.3 寫入資料庫
│   │   ├─ 技術：yt-dlp + SQLite
│   │   ├─ 解析影片資訊（使用 yt-dlp --dump-json）
│   │   │   └─ 執行：subprocess.run(['yt-dlp', '--dump-json', url])
│   │   ├─ 寫入 videos 表
│   │   │   ├─ source = 'vip' 或 'manual'
│   │   │   │   └─ vip: VIP 插隊, manual: 手動普通
│   │   │   ├─ priority = 100（vip）或 50（manual）
│   │   │   └─ status = 'pending'
│   │   ├─ 寫入 watch_history 表（處理歷史記錄）
│   │   │   ├─ file_name: 來源檔案名稱
│   │   │   ├─ video_count: 處理的影片數量
│   │   │   ├─ priority: 優先級
│   │   │   └─ processed_at: 處理時間
│   │   └─ 批次寫入（提升效能）
│   │       └─ 使用：executemany() 每 100 筆一次
│   │
│   ├─ 3.4 處理後清理
│   │   ├─ 技術：檔案操作 + 定時清理
│   │   ├─ 移動已處理檔案
│   │   │   ├─ 移到 processed/vip_YYYYMMDD_HHMMSS.txt
│   │   │   └─ 使用：shutil.move()
│   │   ├─ 重新建立空檔案（讓用戶可繼續追加）
│   │   │   └─ 使用：Path(file).touch()
│   │   └─ 保留歷史記錄（30 天）
│   │       └─ 定時清理：刪除 > 30 天的檔案
│   │
│   └─ 3.5 發送事件與通知
│       ├─ 技術：事件總線 + Apprise
│       ├─ 發送事件：EventBus.emit('watch_folder_processed', video_info)
│       │   └─ 實作：自訂 EventBus 類別或使用 PyPubSub
│       ├─ 發送通知：「發現 3 個新連結，已加入 VIP 佇列」
│       │   └─ 使用：apprise.notify()
│       └─ 終端顯示：[👁️] Watch Folder: 發現 3 個新連結
│           └─ 使用：rich.console.print()

================================================================================
處理層：核心流程
================================================================================

├─ [4] 影片索引
│   │
│   ├─ 技術實施：並行處理 + yt-dlp
│   │   ├─ 並行：concurrent.futures.ThreadPoolExecutor
│   │   ├─ 索引器：yt-dlp (nightly)
│   │   ├─ RSS 解析：feedparser 6.0+
│   │   └─ 正則過濾：re 模組
│   │
│   ├─ 4.1 並行索引策略
│   │   ├─ 技術：ThreadPoolExecutor(max_workers=3)
│   │   │   └─ 使用：executor.submit(index_channel, channel)
│   │   ├─ 建立工作池：ThreadPoolExecutor(max_workers=3)
│   │   ├─ 依優先順序排序頻道
│   │   │   └─ 排序：sorted(channels, key=lambda x: x.priority, reverse=True)
│   │   └─ 並行處理多個頻道
│   │       └─ 等待：concurrent.futures.as_completed()
│   │
│   ├─ 4.2 索引影片列表
│   │   ├─ 技術：雙重策略（RSS 優先）
│   │   ├─ 快速索引：YouTube RSS Feed（< 1秒/頻道，限制：最新 15 個影片）
│   │   │   ├─ URL：https://www.youtube.com/feeds/videos.xml?channel_id=XXX
│   │   │   ├─ 解析：feedparser.parse(url)
│   │   │   └─ 提取：entry.yt_videoid, entry.title, entry.published
│   │   ├─ 完整索引：yt-dlp --flat-playlist（3-5秒/頻道，支援分頁，無數量限制）
│   │   │   ├─ 命令：yt-dlp --flat-playlist --dump-json CHANNEL_URL
│   │   │   ├─ 分頁：--playlist-start 1 --playlist-end 100
│   │   │   └─ 輸出：JSON Lines 格式
│   │   └─ 觸發條件：首次索引或需要歷史影片時使用完整索引
│   │
│   ├─ 4.3 解析影片元數據
│   │   ├─ 技術：yt-dlp --dump-json（不下載影片）
│   │   │   └─ 命令：yt-dlp --skip-download --dump-json VIDEO_URL
│   │   ├─ 基本資訊：video_id, title, upload_date, duration
│   │   ├─ 統計資訊：view_count, like_count, comment_count
│   │   ├─ 內容資訊：description, tags, categories
│   │   ├─ 技術資訊：resolution, fps, codec, filesize_approx
│   │   └─ 特殊標記：is_live, is_upcoming, is_short
│   │       └─ 判斷：檢查 JSON 中的對應欄位
│   │
│   ├─ 4.4 過濾引擎（多層級過濾）
│   │   ├─ 技術：規則引擎 + 正則表達式
│   │   ├─ 基礎過濾
│   │   │   ├─ 已下載檢查 (download_archive.txt)
│   │   │   │   └─ 檢查：video_id in open('download_archive.txt').read()
│   │   │   ├─ 日期範圍 (last_N_days 或 date_after/before)
│   │   │   │   └─ 比對：datetime.now() - timedelta(days=N)
│   │   │   ├─ 時長限制 (min_duration / max_duration)
│   │   │   │   └─ 比對：min_duration <= duration <= max_duration
│   │   │   └─ 檔案大小限制 (max_filesize)
│   │   │       └─ 比對：filesize_approx <= max_filesize
│   │   │
│   │   ├─ 進階過濾
│   │   │   ├─ 技術：re.search() + 自訂函數
│   │   │   ├─ 標題過濾 (title_filter_regex)
│   │   │   │   └─ 匹配：re.search(pattern, title, re.IGNORECASE)
│   │   │   ├─ 描述過濾 (description_filter)
│   │   │   │   └─ 匹配：keyword in description.lower()
│   │   │   ├─ 觀看數過濾 (min_views / max_views)
│   │   │   │   └─ 比對：min_views <= view_count <= max_views
│   │   │   ├─ 按讚率過濾 (min_like_ratio)
│   │   │   │   └─ 計算：like_count / (like_count + dislike_count)
│   │   │   └─ 標籤過濾 (required_tags / excluded_tags)
│   │   │       └─ 檢查：set(required_tags).issubset(set(tags))
│   │   │
│   │   ├─ 內容類型過濾
│   │   │   ├─ 技術：條件判斷
│   │   │   ├─ shorts_behaviour: include/exclude/only
│   │   │   │   └─ 判斷：duration < 60 or 'shorts' in url
│   │   │   ├─ livestream_behaviour: include/exclude/only
│   │   │   │   └─ 判斷：is_live == True
│   │   │   └─ premiere_behaviour: include/exclude/only
│   │   │       └─ 判斷：is_upcoming == True
│   │   │
│   │   └─ 條件式過濾
│   │       ├─ 技術：動態規則引擎
│   │       └─ 根據影片資訊動態套用不同規則
│   │           └─ 實作：if/elif/else 條件鏈或規則表
│   │
│   ├─ 4.5 優先順序計算 ★ 2025-11 增強（全量下載支援）
│   │   ├─ 技術：加權計算
│   │   ├─ 基礎優先順序：頻道設定的 priority (20-90)
│   │   │   ├─ 最愛頻道 (80-90)
│   │   │   ├─ 喜歡頻道 (60-70)
│   │   │   ├─ 普通頻道 (40-50)
│   │   │   └─ 低優先頻道 (20-30)
│   │   ├─ 時間加成：根據發布日期計算 (0-30) ★ 增強
│   │   │   ├─ 今天發布：+30
│   │   │   ├─ 昨天發布：+25
│   │   │   ├─ 一週內：+20
│   │   │   ├─ 一個月內：+10
│   │   │   └─ 更早：+0
│   │   │   └─ 計算：time_bonus = calculate_time_bonus(upload_date)
│   │   ├─ 新發現加成：新發現的影片 +50 ★ 新增
│   │   │   ├─ 觸發條件：首次索引發現的影片
│   │   │   ├─ 目的：確保新影片優先下載
│   │   │   └─ 計算：if is_newly_discovered: bonus += 50
│   │   ├─ 熱度加成：高觀看數 +5
│   │   │   └─ 計算：if view_count > 100000: bonus += 5
│   │   ├─ 類型調整：直播 -5, Shorts -5
│   │   │   └─ 計算：if is_live: bonus -= 5; if is_short: bonus -= 5
│   │   └─ 最終優先順序：base + time + new + popularity + type
│   │       ├─ 公式：final_priority = base + time_bonus + new_bonus + popularity_bonus + type_adjustment
│   │       └─ 範圍：0-150（擴展以支援新發現加成）
│   │
│   ├─ 4.6 寫入資料庫與報告
│   │   ├─ 技術：SQLite 批次寫入
│   │   ├─ 寫入 videos 表
│   │   │   ├─ source = 'auto'（自動索引來源）
│   │   │   ├─ priority = 計算後的優先順序
│   │   │   └─ status = 'pending'
│   │   ├─ 批次寫入（每 100 筆一次）
│   │   │   └─ 使用：cursor.executemany(sql, data_batch)
│   │   ├─ 更新頻道統計：last_indexed_at, video_count
│   │   │   └─ SQL：UPDATE channels SET last_indexed_at=?, video_count=?
│   │   ├─ 生成索引報告：indexed_videos_YYYYMMDD.json
│   │   │   └─ 格式：{"date": "...", "total": 245, "by_channel": {...}}
│   │   └─ 發送事件：EventBus.emit('videos_indexed', count)
│   │       └─ 觸發：[5] 佇列管理開始處理
│   │
│   └─ 4.7 全量歷史索引（Full Archive Indexing）★ 2025-11 新增
│       ├─ 技術：yt-dlp --flat-playlist + 分頁處理
│       ├─ 觸發條件
│       │   ├─ 首次訂閱頻道（channels.first_indexed_at IS NULL）
│       │   ├─ 手動觸發（CLI: ytauto index --full CHANNEL_ID）
│       │   └─ 配置啟用（channel.full_archive: true）
│       │
│       ├─ 索引策略（從最新到最舊）
│       │   ├─ 命令：yt-dlp --flat-playlist --playlist-reverse CHANNEL_URL
│       │   │   └─ --playlist-reverse：確保最新影片先被索引
│       │   ├─ 分頁處理（避免超時）
│       │   │   ├─ 每批次：100 個影片
│       │   │   ├─ 參數：--playlist-start N --playlist-end N+99
│       │   │   └─ 迴圈：直到沒有更多影片
│       │   └─ 輸出：JSON Lines 格式（每行一個影片）
│       │
│       ├─ 增量索引優化
│       │   ├─ 檢查：video_id 是否已存在於資料庫
│       │   │   └─ SQL：SELECT 1 FROM videos WHERE video_id = ?
│       │   ├─ 跳過：已存在的影片（避免重複處理）
│       │   └─ 停止條件：連續 N 個已存在影片（預設 N=15）
│       │       └─ 邏輯：表示已到達上次索引的位置
│       │
│       ├─ 優先順序處理
│       │   ├─ 新發現影片：priority = base + time_bonus + 50
│       │   │   └─ 新發現加成 +50 確保新影片優先
│       │   ├─ 歷史影片：priority = base + time_bonus + 0
│       │   │   └─ 無新發現加成，按時間排序下載
│       │   └─ 結果：最新影片優先，歷史影片按發布日期排序
│       │
│       ├─ 資源控制
│       │   ├─ 並行限制：每次只索引 1 個頻道的全量
│       │   ├─ 速率限制：每批次間隔 2 秒（避免被封鎖）
│       │   └─ 超時設定：單頻道最長 30 分鐘
│       │
│       └─ 終端顯示
│           ├─ [📚] 全量索引: @TechChannel (已發現 1,234 個影片)
│           ├─ [📚] 進度: 500/1234 (40.5%)
│           └─ [✓] 全量索引完成: 新增 1,100 個影片到佇列

├─ [5] 佇列管理（核心調度）★ V3 已合併到 [4+5] IndexingService
│   │
│   ├─ 技術實施：優先佇列 + 並發控制
│   │   ├─ 佇列：queue.PriorityQueue 或 SQLite
│   │   ├─ 並發：threading.Semaphore
│   │   ├─ 監控：psutil（系統資源）
│   │   └─ 斷點續傳：yt-dlp 內建支援
│   │
│   ├─ 5.1 佇列來源整合
│   │   ├─ 技術：統一資料庫佇列
│   │   ├─ 自動佇列（AUTO Queue）
│   │   │   ├─ 來源：[4] 影片索引
│   │   │   ├─ source：'auto'（自動索引）
│   │   │   ├─ 優先順序：20-90（根據頻道設定）
│   │   │   ├─ 特性：背景下載，慢慢處理
│   │   │   └─ SQL：INSERT INTO videos (source='auto', priority=50)
│   │   │
│   │   ├─ VIP 佇列（VIP Queue）
│   │   │   ├─ 來源：[3] Watch Folder (vip.txt)
│   │   │   ├─ source：'vip'（VIP 插隊）
│   │   │   ├─ 優先順序：100（固定最高）
│   │   │   ├─ 特性：立即下載，插隊處理
│   │   │   └─ SQL：INSERT INTO videos (source='vip', priority=100)
│   │   │
│   │   └─ 手動佇列（Manual Queue）
│   │       ├─ 來源：[3] Watch Folder (normal.txt, playlist.txt)
│   │       ├─ source：'manual'（手動普通）
│   │       ├─ 優先順序：50（普通）
│   │       ├─ 特性：手動添加，正常排隊
│   │       └─ SQL：INSERT INTO videos (source='manual', priority=50)
│   │
│   ├─ 5.2 統一佇列管理 ★ 2025-11 增強（全量下載排序）
│   │   ├─ 技術：SQLite 作為佇列後端
│   │   ├─ 從資料庫讀取
│   │   │   ├─ SQL：SELECT * FROM videos WHERE status='pending' ORDER BY priority DESC, upload_date DESC, created_at ASC
│   │   │   └─ 定期輪詢：每 5 秒檢查一次
│   │   │
│   │   ├─ 佇列模式選擇
│   │   │   ├─ Sequential: 一次一個（適合低階硬體）
│   │   │   │   └─ 實作：max_workers=1
│   │   │   ├─ Limited: 限制並行數（預設 3，推薦）
│   │   │   │   └─ 實作：max_workers=3
│   │   │   └─ Concurrent: 無限制並行（高階硬體）
│   │   │       └─ 實作：max_workers=cpu_count * 2
│   │   │
│   │   └─ 排序策略（多層級排序）★ 增強
│   │       ├─ SQL：ORDER BY priority DESC, upload_date DESC, created_at ASC
│   │       ├─ 第一層：優先順序 (priority DESC)
│   │       │   └─ VIP(100) > 新發現(base+50) > 普通(base)
│   │       ├─ 第二層：發布日期 (upload_date DESC) ★ 新增
│   │       │   └─ 同優先級時，最新發布的影片優先下載
│   │       ├─ 第三層：加入時間 (created_at ASC)
│   │       │   └─ 同發布日期時，先加入佇列的優先
│   │       └─ 效果：實現「從最新往後下載」的全量下載策略
│   │
│   ├─ 5.3 VIP 插隊機制
│   │   ├─ 技術：動態優先順序 + 任務暫停
│   │   ├─ 偵測 VIP 任務（priority=100）
│   │   │   └─ 輪詢：每 5 秒檢查 VIP 佇列
│   │   ├─ 暫停當前下載（如果設定 pause_on_vip=true）
│   │   │   ├─ 發送信號：os.kill(pid, signal.SIGSTOP)
│   │   │   └─ 保存下載進度（支援斷點續傳）
│   │   │       └─ yt-dlp 自動保留 .part 檔案
│   │   ├─ 優先處理 VIP 任務
│   │   │   └─ 插入佇列最前面
│   │   └─ 完成後恢復原本下載
│   │       └─ 發送信號：os.kill(pid, signal.SIGCONT)
│   │
│   ├─ 5.4 系統資源檢查
│   │   ├─ 技術：psutil 系統監控
│   │   ├─ 磁碟空間：>10GB 繼續, <10GB 警告, <5GB 暫停
│   │   │   └─ 檢查：psutil.disk_usage('/').free
│   │   ├─ 網路連線：測試連線與速度，速度慢時降低並行數
│   │   │   └─ 測試：requests.get('https://www.youtube.com', timeout=5)
│   │   ├─ CPU/記憶體：高負載時降低並行數或暫停
│   │   │   ├─ CPU：psutil.cpu_percent() > 80%
│   │   │   └─ 記憶體：psutil.virtual_memory().percent > 85%
│   │   └─ yt-dlp 健康：檢查版本、更新、FFmpeg 可用性
│   │       └─ 檢查：subprocess.run(['yt-dlp', '--version'])
│   │
│   ├─ 5.5 並發控制
│   │   ├─ 技術：Semaphore + 動態調整
│   │   ├─ 建立信號量：Semaphore(max_concurrent_downloads)
│   │   │   └─ 實作：semaphore = threading.Semaphore(3)
│   │   ├─ 動態調整：根據系統負載自動調整
│   │   │   └─ 邏輯：if cpu > 80%: reduce_workers()
│   │   ├─ 頻道限制：每個頻道最多 1 個並行下載
│   │   │   └─ 追蹤：channel_locks = {channel_id: Lock()}
│   │   └─ 全域限制：總並行數 = min(config, cpu_count * 2)
│   │       └─ 計算：max_workers = min(config_value, os.cpu_count() * 2)
│   │
│   └─ 5.6 生成下載任務配置 ★ 2025-11 增強：整合 Preset 格式選擇
│       ├─ 技術：字典配置 + yt-dlp 選項 + Preset 系統
│       │
│       ├─ ★ Preset 選擇邏輯（優先順序）
│       │   ├─ 1. 頻道 preset（channel.preset）
│       │   ├─ 2. 分類 preset（category_presets[category]）
│       │   └─ 3. 預設 preset（tv_show）
│       │
│       ├─ 基本資訊：task_id, video_url, video_id, channel_id, source, priority
│       ├─ 輸出配置：output_path, filename_template（從 Preset 讀取）
│       │   └─ 模板：preset.output_template 或 '%(channel)s/%(title)s [%(id)s].%(ext)s'
│       │
│       ├─ ★ 格式配置（根據 Preset 的 download_type 決定）
│       │   ├─ download_type: 'video' 或 'audio'
│       │   ├─ 影片模式：video_format, merge_format
│       │   │   └─ 格式：'bestvideo[height<=1080]+bestaudio/best' → mp4
│       │   └─ 音訊模式：audio_codec, audio_quality
│       │       └─ 格式：'bestaudio' → mp3/m4a/flac @ 320k/192k
│       │
│       ├─ 元數據配置（從 Preset.metadata 讀取）
│       │   └─ embed_thumbnail, embed_chapters, embed_subs, sub_langs
│       ├─ SponsorBlock：remove/mark 設定
│       │   └─ 選項：--sponsorblock-remove "sponsor,selfpromo"
│       └─ 進階選項：retries, timeout, throttled_rate
│           └─ 選項：--retries 3 --fragment-retries 10 --throttled-rate 500K

├─ [6] 下載執行 ★ V3 已合併到 [6+7+8] DownloadService
│   │
│   ├─ 技術實施：yt-dlp + rich 終端介面
│   │   ├─ 下載器：yt-dlp (nightly)
│   │   ├─ 終端 UI：rich 13.7+
│   │   │   ├─ Progress：rich.progress.Progress
│   │   │   ├─ Live：rich.live.Live
│   │   │   └─ Console：rich.console.Console
│   │   ├─ 進程管理：subprocess.Popen
│   │   └─ 正則解析：re（解析 yt-dlp 輸出）
│   │
│   ├─ 6.1 建立下載工作池
│   │   ├─ 技術：ThreadPoolExecutor
│   │   │   └─ 實作：executor = ThreadPoolExecutor(max_workers=3)
│   │   ├─ ThreadPoolExecutor 或 multiprocessing.Pool
│   │   ├─ 並行數量：根據 config.max_concurrent（預設 3）
│   │   └─ 每個 Worker 獨立的 yt-dlp 進程
│   │       └─ 執行：subprocess.Popen(['yt-dlp', ...], stdout=PIPE)
│   │
│   ├─ 6.2 終端顯示設計（使用 Python rich 庫）
│   │   ├─ 技術：rich.progress + rich.live
│   │   ├─ 自動模式顯示
│   │   │   ├─ 主顯示區：狀態摘要、並行進度條、最近活動
│   │   │   ├─ 狀態：[⚙️ 自動] 背景下載中 (3/240)
│   │   │   └─ 實作：Progress(SpinnerColumn(), BarColumn(), TextColumn())
│   │   │
│   │   ├─ VIP 模式顯示
│   │   │   ├─ 主顯示區：VIP 任務進度、已暫停任務列表
│   │   │   ├─ 狀態：[🚀 VIP] 立即下載中 (1/1)
│   │   │   └─ 實作：Panel("[red]VIP 模式[/red]", border_style="red")
│   │   │
│   │   └─ 控制選項：[P]暫停 [R]繼續 [S]跳過 [Q]退出 [L]日誌
│   │       └─ 實作：keyboard 監聽或 input() 非阻塞
│   │
│   ├─ 6.3 組建 yt-dlp 命令 ★ 2025-11 增強：支援 Preset 格式選擇
│   │   ├─ 技術：命令列參數組建 + Preset 配置
│   │   │
│   │   ├─ ★ 根據 Preset 決定下載格式（參考 ytdl-sub 設計）
│   │   │   ├─ 讀取頻道/分類的 preset 設定
│   │   │   │   └─ preset = config['presets'][channel['preset']]
│   │   │   ├─ 判斷 download_type
│   │   │   │   ├─ "video" → 影片模式
│   │   │   │   └─ "audio" → 音訊模式
│   │   │   └─ 組建對應命令
│   │   │
│   │   ├─ 影片模式 (download_type: "video")
│   │   │   ├─ 格式選擇：--format "bestvideo[height<=1080]+bestaudio/best"
│   │   │   ├─ 合併格式：--merge-output-format mp4
│   │   │   ├─ 嵌入章節：--embed-chapters
│   │   │   └─ 嵌入字幕：--embed-subs --sub-langs "zh-TW,en"
│   │   │
│   │   ├─ 音訊模式 (download_type: "audio") ★ 新增
│   │   │   ├─ 提取音訊：-x (--extract-audio)
│   │   │   ├─ 音訊格式：--audio-format mp3/m4a/flac
│   │   │   ├─ 音訊品質：--audio-quality 320 (kbps)
│   │   │   └─ 嵌入封面：--embed-thumbnail
│   │   │   └─ 範例：yt-dlp -x --audio-format mp3 --audio-quality 320 URL
│   │   │
│   │   ├─ 輸出路徑：--output "/downloads/{category}/{channel}/%(title)s"
│   │   │   └─ 模板變數：%(title)s, %(id)s, %(channel)s, %(upload_date)s
│   │   ├─ 元數據選項：--write-info-json, --embed-thumbnail
│   │   ├─ SponsorBlock：--sponsorblock-remove "sponsor,selfpromo"
│   │   │   └─ API：https://sponsor.ajay.app
│   │   └─ 重試選項：--retries 3, --fragment-retries 10, --throttled-rate 500K
│   │
│   ├─ 6.4 執行下載與進度追蹤
│   │   ├─ 技術：subprocess + 正則解析
│   │   ├─ 解析 yt-dlp 輸出：[download] 12.5% of 125.3MiB at 2.3MiB/s
│   │   │   └─ 正則：r'\[download\]\s+(\d+\.?\d*)%.*?(\d+\.?\d*\w+iB).*?(\d+\.?\d*\w+iB/s)'
│   │   ├─ 更新進度資訊：percent, downloaded_bytes, speed, eta, status
│   │   │   └─ 解析：match.group(1), match.group(2), match.group(3)
│   │   ├─ 終端即時更新：使用 ANSI 控制碼或 rich.Live 刷新
│   │   │   └─ 實作：progress.update(task_id, completed=percent)
│   │   └─ 發送事件：EventBus.emit('download_progress', progress_data)
│   │       └─ 資料：{"video_id": "...", "percent": 12.5, "speed": "2.3MiB/s"}
│   │
│   ├─ 6.5 錯誤處理（分類處理）
│   │   ├─ 技術：異常捕獲 + 錯誤分類
│   │   ├─ 可重試錯誤：網路錯誤、HTTP 429/503、片段失敗（指數退避重試）
│   │   │   ├─ 偵測：檢查 stderr 輸出或 returncode
│   │   │   └─ 重試：time.sleep(2 ** retry_count)
│   │   ├─ 不可重試錯誤：HTTP 404/403、私人影片、地區限制（標記並跳過）
│   │   │   ├─ 偵測：'Video unavailable', 'Private video', 'not available'
│   │   │   └─ 處理：UPDATE videos SET status='failed', error_msg=...
│   │   ├─ 格式錯誤：降級到次佳格式（1080p→720p→480p→best）
│   │   │   └─ 重試：--format "bestvideo[height<=720]+bestaudio/best"
│   │   └─ 系統錯誤：磁碟空間不足、FFmpeg 錯誤（記錄並處理）
│   │       └─ 偵測：'No space left', 'ffmpeg not found'
│   │
│   └─ 6.6 完成處理與清理
│       ├─ 技術：檔案驗證 + 資料庫更新
│       ├─ 檔案完整性驗證：檢查檔案大小、可讀性、FFprobe 驗證
│       │   ├─ 大小：os.path.getsize(file) > 0
│       │   ├─ 可讀：open(file, 'rb').read(1024)
│       │   └─ FFprobe：subprocess.run(['ffprobe', '-v', 'error', file])
│       ├─ 更新資料庫：UPDATE videos SET status='completed', file_path=...
│       │   └─ SQL：UPDATE videos SET status='completed', file_path=?, completed_at=?
│       ├─ 寫入 download_archive.txt（防重複下載）
│       │   └─ 格式：youtube VIDEO_ID
│       ├─ 清理暫存檔：刪除 .part, .ytdl 檔案，清理空目錄
│       │   └─ 清理：os.remove('*.part'), os.rmdir(empty_dir)
│       └─ 發送事件：EventBus.emit('download_completed', video_info)
│           └─ 觸發：[7] 後處理開始
│
├─ [7] 後處理 ★ V3 已合併到 [6+7+8] DownloadService
│   │
│   ├─ 技術實施：FFmpeg + mutagen + Pillow
│   │   ├─ 影片處理：FFmpeg 6.0+
│   │   ├─ 音樂標籤：mutagen 1.47+
│   │   ├─ 字幕處理：pysubs2 1.6+
│   │   ├─ 圖片處理：Pillow 10.0+
│   │   └─ NFO 生成：xml.etree.ElementTree
│   │
│   ├─ 7.1 檔案命名標準化
│   │   ├─ 技術：字串模板 + 正則清理
│   │   ├─ 命名模板系統：支援變數替換 ({channel}, {title}, {upload_date}, ...)
│   │   │   └─ 實作：template.format(channel=..., title=..., upload_date=...)
│   │   ├─ 預設模板：[{channel}] {title} [{upload_date}].{ext}
│   │   ├─ TV Show 模板：{channel}/Season {year}/s{year}e{month}{day} - {title}
│   │   │   └─ 範例：科技頻道/Season 2025/s2025e1119 - AI發展.mp4
│   │   ├─ 檔名清理：移除特殊字元、限制長度、Unicode 正規化
│   │   │   ├─ 移除：re.sub(r'[<>:"/\\|?*]', '', filename)
│   │   │   ├─ 限制：filename[:255]（檔案系統限制）
│   │   │   └─ 正規化：unicodedata.normalize('NFC', filename)
│   │   └─ 終端顯示：[→] 重命名: video.mp4 → [科技] AI發展 [20251116].mp4
│   │
│   ├─ 7.2 元數據處理
│   │   ├─ 技術：FFmpeg + mutagen
│   │   ├─ 讀取 info.json：基本資訊、頻道資訊、統計資訊、技術資訊
│   │   │   └─ 載入：json.load(open('video.info.json'))
│   │   ├─ 嵌入元數據到影片檔：標題、藝術家、日期、描述、縮圖（使用 FFmpeg）
│   │   │   └─ 命令：ffmpeg -i video.mp4 -i thumb.jpg -metadata title="..." -c copy output.mp4
│   │   ├─ 音樂標籤處理：ID3v2.4 (MP3), MP4 標籤, Vorbis Comment（使用 mutagen）
│   │   │   ├─ MP3：mutagen.id3.ID3(file)
│   │   │   ├─ MP4：mutagen.mp4.MP4(file)
│   │   │   └─ 標籤：TIT2 (title), TPE1 (artist), TDRC (date), APIC (cover)
│   │   └─ 終端顯示：[✎] 寫入元數據: 標題, 藝術家, 日期, 縮圖
│   │
│   ├─ 7.3 字幕處理
│   │   ├─ 技術：pysubs2 或 FFmpeg
│   │   ├─ 字幕格式轉換：VTT→SRT, ASS→SRT（使用 pysubs2 或 FFmpeg）
│   │   │   ├─ pysubs2：subs = pysubs2.load('video.vtt'); subs.save('video.srt')
│   │   │   └─ FFmpeg：ffmpeg -i video.vtt video.srt
│   │   ├─ 字幕檔案命名：video.zh-TW.srt, video.zh-Hans.srt, video.en.srt
│   │   │   └─ 格式：{basename}.{lang_code}.{ext}
│   │   ├─ 可選：嵌入硬字幕到影片
│   │   │   └─ 命令：ffmpeg -i video.mp4 -vf subtitles=video.srt output.mp4
│   │   └─ 終端顯示：[CC] 處理字幕: zh-TW, zh-Hans, en
│   │
│   ├─ 7.4 檔案整理與分類
│   │   ├─ 技術：原子性檔案操作
│   │   ├─ 目錄結構：扁平/頻道/日期/TV Show 結構（可配置）
│   │   │   ├─ 扁平：/downloads/video.mp4
│   │   │   ├─ 頻道：/downloads/科技頻道/video.mp4
│   │   │   ├─ 日期：/downloads/2025/11/19/video.mp4
│   │   │   └─ TV Show：/downloads/科技頻道/Season 2025/s2025e1119.mp4
│   │   ├─ 原子性移動：先移到 .tmp，驗證成功，重命名到最終位置
│   │   │   ├─ 移動：shutil.move(src, dst + '.tmp')
│   │   │   ├─ 驗證：os.path.exists(dst + '.tmp')
│   │   │   └─ 重命名：os.rename(dst + '.tmp', dst)
│   │   ├─ 相關檔案一起移動：video.mp4, info.json, description, jpg, srt
│   │   │   └─ 批次：for ext in ['.mp4', '.json', '.jpg', '.srt']: move(...)
│   │   └─ 終端顯示：[📁] 移動到: /downloads/tech/科技頻道/
│   │
│   ├─ 7.5 NFO 檔案生成（可選，用於 Kodi/Plex/Jellyfin/Emby）
│   │   ├─ 技術：XML 生成
│   │   │   └─ 使用：xml.etree.ElementTree
│   │   ├─ TV Show NFO：episodedetails（標題、季數、集數、播出日期、描述）
│   │   │   └─ 格式：<episodedetails><title>...</title><season>...</season></episodedetails>
│   │   ├─ TV Show 目錄 NFO：tvshow.nfo（頻道資訊）
│   │   │   └─ 格式：<tvshow><title>科技頻道</title><plot>...</plot></tvshow>
│   │   ├─ 海報/背景圖：poster.jpg, fanart.jpg, banner.jpg
│   │   │   └─ 下載：requests.get(thumbnail_url).content
│   │   └─ 終端顯示：[📄] 生成 NFO: tvshow.nfo, episode.nfo
│   │
│   └─ 7.6 縮圖處理
│       ├─ 技術：Pillow 圖片處理
│       ├─ 下載高解析度縮圖：maxresdefault > sddefault > hqdefault
│       │   ├─ URL：https://i.ytimg.com/vi/{video_id}/maxresdefault.jpg
│       │   └─ 降級：嘗試 maxresdefault → sddefault → hqdefault
│       ├─ 可選：生成方形縮圖（適合音樂，使用 Pillow 裁切/縮放）
│       │   ├─ 載入：Image.open('thumb.jpg')
│       │   ├─ 裁切：img.crop((x, y, x+size, y+size))
│       │   └─ 縮放：img.resize((1000, 1000), Image.LANCZOS)
│       └─ 終端顯示：[🖼️] 處理縮圖: 1280x720 → 1000x1000（方形）

================================================================================
管理層：監控與調度
================================================================================

├─ [8] 統計報告 ★ V3 已合併到 [6+7+8] DownloadService
│   │
│   ├─ 技術實施：JSON + CSV + Apprise
│   │   ├─ 報告格式：json、csv
│   │   ├─ 通知：Apprise 1.9+
│   │   └─ 資料庫：SQLite 統計表
│   │
│   ├─ 8.1 生成執行報告
│   │   ├─ 技術：JSON/CSV 生成
│   │   ├─ 終端摘要顯示：執行時間、下載統計、分類統計、效能統計、錯誤摘要
│   │   │   └─ 使用：rich.table.Table 顯示
│   │   ├─ JSON 報告檔案：execution_id, start/end_time, summary, by_category
│   │   │   ├─ 路徑：./reports/execution_YYYYMMDD_HHMMSS.json
│   │   │   └─ 格式：{"execution_id": "...", "start_time": "...", "summary": {...}}
│   │   └─ CSV 報告（可選）：video_id, channel, title, size, status, error
│   │       └─ 使用：csv.DictWriter
│   │
│   ├─ 8.2 更新統計資料庫
│   │   ├─ 技術：SQLite 聚合查詢
│   │   ├─ 每日統計：INSERT INTO daily_stats (date, downloads, size, speed)
│   │   │   └─ SQL：INSERT INTO daily_stats SELECT date, COUNT(*), SUM(size), AVG(speed) FROM videos
│   │   ├─ 頻道統計：UPDATE channels SET total_videos, total_size, last_download
│   │   │   └─ SQL：UPDATE channels SET total_videos=(SELECT COUNT(*) FROM videos WHERE...)
│   │   ├─ 分類統計：更新每個分類的下載數量、大小、活躍度
│   │   │   └─ 聚合：GROUP BY category
│   │   └─ 終端顯示：[📊] 統計資料已更新
│   │
│   ├─ 8.3 清理作業
│   │   ├─ 技術：檔案系統操作 + SQL 清理
│   │   ├─ 清理臨時檔案：刪除 .part, .ytdl, .temp 檔案，清理空目錄、舊日誌
│   │   │   ├─ 搜尋：glob.glob('**/*.part', recursive=True)
│   │   │   └─ 刪除：os.remove(file)
│   │   ├─ 清理下載佇列：刪除已完成任務 (>30天)，重置失敗任務，移除無效任務
│   │   │   └─ SQL：DELETE FROM videos WHERE status='completed' AND completed_at < date('now', '-30 days')
│   │   ├─ 清理 Watch Folder：刪除 processed/ 中 >30 天的記錄
│   │   │   └─ 檢查：os.path.getmtime(file) < time.time() - 30*24*3600
│   │   ├─ 資料庫維護：VACUUM, ANALYZE, REINDEX, 備份（每週）
│   │   │   ├─ VACUUM：回收空間
│   │   │   ├─ ANALYZE：更新統計資訊
│   │   │   ├─ REINDEX：重建索引
│   │   │   └─ 備份：shutil.copy2('ytauto.db', 'ytauto.db.backup')
│   │   ├─ 舊檔案清理（可選）：根據 retention_days 刪除舊影片
│   │   │   └─ 條件：if config.retention_days and file_age > retention_days
│   │   └─ 終端顯示：[🧹] 清理完成（臨時檔、佇列、資料庫）
│   │
│   └─ 8.4 通知系統（可選，使用 Apprise）
│       ├─ 技術：Apprise 1.9+
│       │   └─ 安裝：pip install apprise
│       ├─ 觸發條件：執行完成、有錯誤、下載數量閾值、磁碟空間不足、VIP 任務完成
│       ├─ 通知渠道：Discord, Telegram, Email, Gotify, Pushover, Slack
│       │   ├─ Discord：apprise://discord://webhook_id/webhook_token
│       │   ├─ Telegram：apprise://tgram://bot_token/chat_id
│       │   └─ Email：apprise://mailto://user:pass@smtp.gmail.com
│       ├─ 通知內容：成功/失敗數量、執行時間、詳細報告連結
│       │   └─ 格式：f"✅ 下載完成：{success_count} 個成功，{fail_count} 個失敗"
│       └─ 終端顯示：[📢] 通知已發送: Discord, Telegram
│
└─ ★ V3 架構說明：[9] 排程循環已移除
    │
    ├─ 移除原因
    │   ├─ V3 採用「每個服務自帶 APScheduler」設計
    │   ├─ 不再需要獨立的排程循環服務
    │   └─ 排程功能已分散到各服務內部
    │
    ├─ 原 [9] 功能歸屬
    │   ├─ 執行模式選擇 → main.py 入口點
    │   ├─ 業務排程 → IndexingService / DownloadService 內部
    │   ├─ 健康檢查 → SystemInitService._setup_schedules()
    │   └─ 優雅關閉 → YTAutoApp.stop()
    │
    └─ 各服務排程職責
        ├─ [0.5] NetworkService → 節點更新(6h)、健康檢查(5min)、節點切換(3h)
        ├─ [1] SystemInitService → 健康檢查(24h)、yt-dlp 更新(3天)
        ├─ [2] SubscriptionSyncService → 每日同步(凌晨2點)
        ├─ [3] WatchFolderService → 備援掃描(60秒)
        ├─ [4+5] IndexingService → 定期索引
        └─ [6+7+8] DownloadService → 佇列輪詢(5秒)


================================================================================
核心組件架構
================================================================================

主應用程式 (Main App)
├─ 配置管理 (Config) - 多層級配置載入與合併
├─ 事件總線 (EventBus) - 事件驅動通訊（解耦各區塊）
├─ 日誌系統 (Logger) - 結構化日誌記錄
└─ 狀態監控 (Monitor) - 系統資源監控

統一服務基類 (BaseService) ★ 2025-11 新增
├─ 設計目的：所有 6 個服務都繼承此基類，實現模塊化
├─ 統一介面
│   ├─ start() - 啟動服務（執行 _startup_check + _setup_schedules）
│   ├─ stop() - 停止服務（優雅關閉）
│   ├─ _startup_check() - 啟動時檢查（子類實現）
│   └─ _setup_schedules() - 設置排程任務（子類實現）
├─ 繼承此基類的服務（全部 6 個）
│   ├─ [0.5] NetworkService - 網路服務層
│   ├─ [1] SystemInitService - 系統初始化
│   ├─ [2] SubscriptionSyncService - 訂閱同步
│   ├─ [3] WatchFolderService - Watch Folder 監控
│   ├─ [4+5] IndexingService - 索引+佇列
│   └─ [6+7+8] DownloadService - 下載+後處理+輸出
└─ main.py 啟動順序
    ├─ 1. NetworkService.start() - 先啟動網路
    ├─ 2. SystemInitService.start() - 再初始化系統
    ├─ 3. SubscriptionSyncService.start() - 再同步訂閱
    ├─ 4. WatchFolderService.start() - 啟動 Watch Folder [3]
    ├─ 5. IndexingService.start() - 啟動索引服務 [4+5]
    └─ 6. DownloadService.start() - 啟動下載服務 [6+7+8]

資料持久層 (Data Layer)
├─ SQLite DB (WAL mode) - 影片、頻道、統計資料
│   └─ videos 表新增欄位：source (auto/vip), priority (20-100)
├─ YAML 配置 - 頻道列表、規則、預設
├─ JSON 快取 - 佇列狀態、臨時資料
└─ 檔案系統 - 下載的媒體檔案、Watch Folder 監控檔案

獨立執行緒 (Independent Threads)
├─ Watch Folder 監控執行緒 - 持續監控 .watch/*.txt
├─ 佇列管理執行緒 - 持續從資料庫讀取並調度任務
├─ 下載執行執行緒池 - 並行下載（預設 3 個 worker）
└─ 後處理執行緒 - 處理下載完成的檔案

================================================================================
資料流向圖
================================================================================

輸入層（兩個獨立來源）
┌─────────────────────┐         ┌─────────────────────┐
│ [2] 訂閱同步         │         │ [3] Watch Folder    │
│ (自動輸入)          │         │ (手動輸入)          │
└──────────┬──────────┘         └──────────┬──────────┘
           │                               │
           │ 寫入資料庫                     │ 寫入資料庫
           │ source='auto'                 │ source='vip'
           │ priority=20-90                │ priority=100
           │                               │
           └───────────┬───────────────────┘
                       ↓
              ┌────────────────┐
              │   資料庫        │
              │  (videos 表)   │
              └────────┬───────┘
                       ↓
處理層（統一處理）     │ 讀取並排序
           ┌───────────┴───────────┐
           │                       │
           ↓                       ↓
    ┌─────────────┐         ┌─────────────┐
    │ [4] 影片索引 │         │ [5] 佇列管理 │
    │ (處理 [2])  │         │ (統一調度)   │
    └──────┬──────┘         └──────┬───────┘
           │                       │
           │ 寫入資料庫             │ 按 priority 排序
           │                       │
           └───────────┬───────────┘
                       ↓
              ┌────────────────┐
              │ [6] 下載執行    │
              │ (實際下載)      │
              └────────┬────────┘
                       ↓
              ┌────────────────┐
              │ [7] 後處理      │
              │ (整理檔案)      │
              └────────┬────────┘
                       ↓
管理層（監控與報告）   │
              ┌────────────────┐
              │ [8] 統計報告    │
              │ (報告與清理)    │
              └─────────────────┘

（V3 已移除調度層 [9]，每個服務自帶 APScheduler）

================================================================================
區塊獨立性設計
================================================================================

【所有服務】繼承 BaseService ★ 2025-11 更新
├─ [0.5] NetworkService → 獨立運行（節點更新6h、健康檢查5min、節點切換3h）
├─ [1] SystemInitService → 獨立運行（健康檢查24h、yt-dlp更新3天）
├─ [2] SubscriptionSyncService → 獨立運行（啟動時檢查 + 每日凌晨2點同步）
├─ [3] WatchFolderService → 獨立運行（watchdog監控 + 備援掃描60秒）
├─ [4+5] IndexingService → 業務處理（定期索引）
└─ [6+7+8] DownloadService → 業務處理（佇列輪詢5秒）

【輸入層】完全獨立，互不依賴
├─ [2] 訂閱同步 ─┐
│                ├─→ 資料庫 ←─ [5] 佇列管理
├─ [3] Watch Folder ─┘
│
└─ 通訊方式：透過資料庫 + EventBus

【處理層】鬆耦合，事件驅動
├─ [4] 影片索引 → 發送事件 → [5] 佇列管理監聽
├─ [5] 佇列管理 → 發送事件 → [6] 下載執行監聽
├─ [6] 下載執行 → 發送事件 → [7] 後處理監聽
└─ [7] 後處理 → 發送事件 → [8] 統計報告監聽

【基礎設施層排程詳情】
├─ [0.5] NetworkService
│   ├─ _startup_check(): 啟動 Clash、初始化節點池
│   └─ _setup_schedules(): 節點更新(6h)、健康檢查(5min)、節點切換(3h)
├─ [1] SystemInitService
│   ├─ _startup_check(): 初始化資料庫、檢查 FFmpeg
│   └─ _setup_schedules(): 健康檢查(24h)、yt-dlp 更新(3天)
└─ [2] SubscriptionSyncService ★ 條件式更新
    ├─ _startup_check(): 執行訂閱同步（有變更才更新 YAML）
    └─ _setup_schedules(): 每日凌晨2點同步

【管理層】獨立運行
└─ [8] 統計報告 → 監聽所有事件，獨立生成報告
    （V3 已移除 [9] 排程循環，每個服務自帶 APScheduler）

================================================================================
V2 版本主要變更
================================================================================

1. ✅ 新增 [3] Watch Folder 區塊
   - 手動輸入源，監控 .watch/*.txt
   - 支援 VIP 插隊下載
   - 獨立執行緒，不影響自動下載

2. ✅ 重新編號所有區塊
   - 輸入層：[2][3] 並列
   - 處理層：[4+5] IndexingService、[6+7+8] DownloadService
   - 管理層：[8] 獨立（V3 已移除 [9]）

3. ✅ IndexingService [4+5] 整合 VIP 和自動佇列
   - 統一從資料庫讀取
   - 按 priority 排序（VIP=100 最高）
   - 支援插隊機制

4. ✅ 資料庫新增欄位
   - source: 'auto' 或 'vip'
   - priority: 20-100（可動態調整）

5. ✅ 事件驅動架構
   - 使用 EventBus 解耦各區塊
   - 每個區塊可獨立開發和測試

6. ✅ 所有服務繼承 BaseService ★ 2025-11 新增
   - 所有 6 個服務都繼承 BaseService 基類
   - [0.5] [1] [2] [3] [4+5] [6+7+8] 統一 start()/stop() 介面
   - 各自有獨立的 APScheduler 實例
   - [2] 訂閱同步採用條件式更新（有變更才寫入 YAML）
   - V3 已移除 [9] 排程循環，每個服務自帶 APScheduler

================================================================================
參考架構
================================================================================

- Pinchflat (Elixir/Phoenix/Oban) - 任務佇列與錯誤處理
- TubeArchivist (Django/Celery/Elasticsearch) - 微服務架構
- ytdl-sub (Python/CLI) - 預設模板與腳本引擎
- YTPTube (Python/aiohttp/aiocron) - 事件驅動與通知系統
- yt-dlp-web-ui-go (Go/Chi) - 高效能與並發控制

================================================================================
結束
================================================================================

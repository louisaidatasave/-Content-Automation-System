# YTAUTO V2 架構總覽 (V3 - 按職責分組)

> 2025-11 優化版本：基於網路技術資料驗證，採用 Modular Monolith 最佳實踐

---

## 🎯 架構設計理念

| 設計決策 | 業界驗證 | 理由 |
|----------|----------|------|
| **Modular Monolith** | ✅ 2024 共識 | Martin Fowler、ByteByteGo 推薦 |
| **獨立守護進程** | ✅ 故障隔離 | 網路掛了不影響已排隊的下載 |
| **服務合併** | ✅ 高內聚 | 減少 9 個區塊 → 6 個服務 |
| **SQLite WAL** | ✅ 性能提升 6-10x | 並發讀寫最佳實踐 |
| **APScheduler** | ✅ 輕量級 | 避免 Celery 過度工程 |

---

## 🏗️ 系統架構圖

```
YTAUTO V2 (方案2 - 按職責分組)
│
├─ [0] Config（配置中心）
│   └─ YAML 配置 + 熱重載
│
├─══════════════════════════════════════════════════════════════════╗
│  基礎設施層（獨立守護進程，各自排程）                              ║
├─══════════════════════════════════════════════════════════════════╝
│
├─ [0.5] NetworkService（網路服務）★ 獨立守護
│   ├─ Clash.Meta (mihomo) 核心管理
│   ├─ 節點池管理（每 6h 更新）
│   ├─ 節點切換（每 3h 輪換）
│   ├─ 健康檢查（每 5min）
│   └─ 環境注入（代理變數）
│
├─ [1] SystemInitService（系統初始化）★ 獨立守護
│   ├─ 資料庫初始化（SQLite WAL）
│   ├─ FFmpeg/yt-dlp 檢查
│   ├─ yt-dlp 自動更新（每 3 天）
│   └─ 系統健康檢查（每 24h）
│
├─ [2] SubscriptionSyncService（訂閱同步）★ 獨立守護
│   ├─ YouTube API 訂閱同步
│   ├─ 自動分類（22 個分類）
│   ├─ 條件式更新（有變更才寫入）
│   └─ 每日同步（凌晨 2 點）
│
├─ [3] WatchFolderService（Watch Folder）★ 獨立守護
│   ├─ watchdog 檔案監控
│   ├─ VIP/普通/播放清單 解析
│   ├─ 連結驗證（yt-dlp）
│   └─ 備援掃描（每 60 秒）
│
├─══════════════════════════════════════════════════════════════════╗
│  業務處理層（統一調度）                                           ║
├─══════════════════════════════════════════════════════════════════╝
│
├─ [4+5] IndexingService（索引+佇列）★ 合併
│   ├─ 影片索引
│   │   ├─ RSS 快速索引（< 1秒/頻道）
│   │   ├─ yt-dlp 完整索引（支援全量）
│   │   └─ 元數據解析
│   ├─ 過濾引擎
│   │   ├─ 時長/日期/觀看數過濾
│   │   ├─ 標題/標籤正則過濾
│   │   └─ Shorts/直播/首播過濾
│   ├─ 優先級計算
│   │   ├─ 基礎優先級（20-90）
│   │   ├─ 時間加成（0-30）
│   │   └─ 新發現加成（+50）
│   └─ 佇列管理
│       ├─ SQLite 後端佇列
│       ├─ VIP 插隊機制
│       └─ 並發控制（Semaphore）
│
└─ [6+7+8] DownloadService（下載+後處理+輸出）★ 合併
    ├─ 下載執行
    │   ├─ yt-dlp 命令封裝
    │   ├─ ★ Preset 格式選擇（影片/音訊）
    │   │   ├─ video → bestvideo+bestaudio → mp4/mkv
    │   │   └─ audio → -x --audio-format mp3/m4a/flac
    │   ├─ 進度追蹤（rich UI）
    │   ├─ 錯誤處理與重試
    │   └─ 斷點續傳
    ├─ 後處理
    │   ├─ 元數據處理（FFmpeg + mutagen）
    │   ├─ 縮圖處理（Pillow）
    │   ├─ 字幕處理（pysubs2）
    │   └─ NFO 生成（Plex/Jellyfin）
    └─ 輸出管理
        ├─ 檔案命名標準化
        ├─ 目錄整理（依 presets）
        ├─ 媒體庫通知
        └─ 統計報告（Apprise）
```

---

## 📊 技術棧總覽

| 組件 | 技術選型 | 版本 | 驗證狀態 |
|------|----------|------|----------|
| **核心語言** | Python | 3.12+ | ✅ |
| **下載器** | yt-dlp | nightly | ✅ (注意: 未來可能需 Deno) |
| **資料庫** | SQLite | 3.x (WAL) | ✅ 性能提升 6-10x |
| **排程器** | APScheduler | 3.10+ | ✅ 輕量級最佳選擇 |
| **檔案監控** | watchdog | 3.0+ | ✅ |
| **終端 UI** | rich | 13.7+ | ✅ |
| **通知系統** | Apprise | 1.9+ | ✅ 50M+ 下載量 |
| **代理核心** | Clash.Meta (mihomo) | latest | ✅ |

### 未來擴展預留

```
tools/bin/
├─ yt-dlp.exe      # 現有
├─ ffmpeg.exe      # 現有
├─ mihomo.exe      # 現有
└─ deno.exe        # ← 未來 yt-dlp 可能需要（放進去就好）
```

---

## 🔄 啟動流程

```python
# main.py 啟動順序
# 所有 6 個服務都繼承 BaseService，統一 start/stop 介面
class YTAutoApp:
    def start(self):
        # [0] 載入配置
        self.config = ConfigLoader().load_all()
        
        # 所有服務（都繼承 BaseService）
        self.services = {
            # 基礎設施層
            'network': NetworkService(self.config),           # [0.5]
            'system': SystemInitService(self.config),         # [1]
            'subscription': SubscriptionSyncService(self.config),  # [2]
            'watcher': WatchFolderService(self.config),       # [3]
            # 業務處理層
            'indexing': IndexingService(self.config),         # [4+5]
            'download': DownloadService(self.config),         # [6+7+8]
        }
        
        # 依序啟動（有依賴順序）
        for name in ['network', 'system', 'subscription', 'watcher', 'indexing', 'download']:
            self.services[name].start()
    
    def stop(self):
        # 反向順序停止
        for service in reversed(list(self.services.values())):
            service.stop()
```

---

## 📁 目錄結構（精簡版）

```
YTAUTO_V2/
├── main.py                     # 系統入口
├── config/                     # [0] 配置中心
│   ├── config.yaml             # 全域配置
│   ├── channels_v1.yaml        # 頻道列表（版本化）
│   ├── rules.yaml              # 過濾規則
│   ├── presets.yaml            # 輸出模板
│   ├── network.yaml            # 網路配置
│   └── auto_categorize.yaml    # 自動分類
│
├── src/
│   ├── core/                   # 核心基礎設施
│   │   ├── base_service.py     # 服務基類
│   │   ├── config_loader.py    # 配置載入
│   │   ├── database.py         # SQLite WAL
│   │   ├── event_bus.py        # 事件匯流排
│   │   └── logger.py           # 日誌模組
│   │
│   ├── network/                # [0.5] 網路服務
│   │   ├── service.py          # NetworkService
│   │   ├── daemon.py           # Clash 守護
│   │   ├── node_pool.py        # 節點池管理
│   │   └── health_checker.py   # 健康檢查
│   │
│   └── services/               # 業務服務（子目錄結構，所有服務繼承 BaseService）
│       ├── system_init/        # [1] SystemInitService
│       │   ├── service.py      # 服務入口
│       │   ├── db_init.py      # 資料庫初始化
│       │   └── ...
│       ├── subscription/       # [2] SubscriptionSyncService
│       │   ├── service.py
│       │   ├── syncer.py
│       │   └── ...
│       ├── watcher/            # [3] WatchFolderService
│       │   ├── service.py
│       │   └── ...
│       ├── indexing/           # [4+5] IndexingService
│       │   ├── service.py
│       │   └── ...
│       └── download/           # [6+7+8] DownloadService
│           ├── service.py
│           ├── preset_selector.py  # ★ Preset 格式選擇
│           └── ...
│
├── tools/bin/                  # 外部工具（便攜式）
│   ├── yt-dlp.exe
│   ├── ffmpeg.exe
│   ├── mihomo.exe
│   └── deno.exe                # 未來預留
│
├── data/                       # 運行時數據
│   ├── ytauto.db               # SQLite 主資料庫
│   ├── nodes_pool.json         # [0.5.2] 可用代理節點清單
│   ├── nodes_history.json      # [0.5.2] 節點歷史統計
│   ├── verified_nodes.json     # [0.5.2] 已驗證可用節點池
│   ├── clash_config.yaml       # [0.5] Clash 運行配置
│   └── download_archive.txt    # yt-dlp 下載歷史
│
├── .watch/                     # Watch Folder
│   ├── vip.txt                 # VIP 插隊
│   ├── normal.txt              # 普通佇列
│   └── playlist.txt            # 播放清單
│
└── downloads/                  # 下載成品
```

---

## 🔗 服務間通信

```
EventBus 事件流
│
├─ config_reloaded          → 所有服務重新載入配置
├─ network_ready            → 業務層開始工作
├─ subscription_synced      → IndexingService 開始索引
├─ videos_indexed           → DownloadService 開始下載
├─ download_completed       → 後處理 + 通知
├─ watch_folder_processed   → IndexingService 處理新連結
├─ vip_link_added           → IndexingService 優先處理 VIP 連結
└─ preset_applied           → 記錄使用的 Preset（影片/音訊格式）
```

## 🎯 Preset 格式選擇流程

```
影片進入下載佇列
    │
    ├─ 1. 檢查頻道 preset（channel.preset）
    │   └─ 有 → 使用頻道指定的 preset
    │
    ├─ 2. 檢查分類 preset（category_presets[category]）
    │   └─ 有 → 使用分類對應的 preset
    │
    └─ 3. 使用預設 preset（tv_show）

Preset 決定下載格式：
├─ download_type: "video" → bestvideo+bestaudio → mp4/mkv
└─ download_type: "audio" → -x --audio-format → mp3/m4a/flac
```

---

## 📈 設計優勢

| 優勢 | 說明 |
|------|------|
| **故障隔離** | 網路層掛了，已排隊任務繼續下載 |
| **易於維護** | 「索引出問題」→ 看 IndexingService |
| **高內聚** | 索引+佇列是「發現→排隊」連續流程 |
| **低耦合** | 服務間通過 EventBus 通信 |
| **可擴展** | 未來加 Deno 只需放入 tools/bin/ |

---

## 📚 相關文件

- `YTAUTO_V2_技術架構.md` - 詳細技術實作
- `YTAUTO_系統流程圖_樹狀版_V2.txt` - 完整流程圖
- `資料夾架構.md` - 目錄結構說明

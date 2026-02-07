# YTAUTO V2 專案目錄架構

> V3 版本：2025-11 優化，採用「按職責分組」架構（Modular Monolith 最佳實踐）

本文件定義了 YTAUTO V2 的標準目錄結構。此架構遵循 **領域驅動設計 (DDD)** 與 **按職責分組** 原則，旨在實現高內聚、低耦合與易維護性。

## 🎯 架構變更摘要（V3）

| 變更項目 | V2 | V3 | 理由 |
|----------|----|----|------|
| **服務數量** | 9 個區塊 | 6 個服務 | 降低複雜度 |
| **[4]+[5]** | 分開 | 合併為 IndexingService | 高內聚（發現→排隊） |
| **[6]+[7]+[8]** | 分開 | 合併為 DownloadService | 高內聚（下載→處理→輸出） |
| **目錄結構** | modules/ 細分 | services/ 合併 | 更易維護 |

## 📂 根目錄結構

```plaintext
YTAUTO_V2/
├── .venv/                      # [環境] 專案專用虛擬環境 (Python 3.12+)
│   └── ... (Python 依賴庫)
│
├── .git/                       # [版本控制] Git 倉庫
│
├── .docs/                      # [文檔] 系統文檔
│   ├── YTAUTO_系統流程圖_樹狀版_V2.txt  # 核心邏輯定義
│   ├── YTAUTO_V2_技術架構.md            # 技術棧與實施細節
│   └── 資料夾架構.md                    # 本文件
│
├── main.py                     # [入口] 系統啟動腳本 (Wrapper for src/main.py)
│
├── config/                     # [0] 配置中心 (Config Center)
│   ├── config.yaml             # 全域主配置文件 (資料庫路徑、並發數、輸出路徑等)
│   ├── channels_v1.yaml        # 頻道訂閱列表 (版本化管理：V1, V2, V3...)
│   ├── rules.yaml              # [4] 過濾規則定義 (全域、分類、頻道規則)
│   ├── presets.yaml            # [7] 預設模板 (TV Show, Music, Podcast, Custom)
│   ├── auto_categorize.yaml    # [2.4.1] 自動分類配置 (分類定義、權重、閾值) ★ 新增
│   ├── node_sources.yaml       # [0.5.2] 免費節點源配置 (GitHub 節點源列表)
│   └── network.yaml            # [0.5] 網路服務層配置 (Clash、節點池、切換、健康檢查)
│
├── data/                       # [數據] 運行時數據 (Runtime Data)
│   ├── ytauto.db               # SQLite 主資料庫 (核心數據存儲)
│   │   │                       #   - videos 表: 影片資訊 (source: auto/vip/manual)
│   │   │                       #   - channels 表: 頻道資訊
│   │   │                       #   - stats 表: 統計資訊
│   │   │                       #   - watch_history 表: Watch Folder 處理歷史 ★ 新增
│   │   │                       #   - node_stats 表: 節點統計
│   ├── nodes_pool.json         # [0.5.2] 可用代理節點清單 (自動更新)
│   ├── nodes_history.json      # [0.5.2] 節點歷史統計 (質量追蹤)
│   ├── verified_nodes.json     # [0.5.2] 已驗證可用節點池 (YouTube 訪問驗證通過)
│   ├── clash_config.yaml       # [0.5] Clash 運行配置 (動態生成)
│   ├── download_archive.txt    # yt-dlp 下載歷史記錄 (防重複)
│   └── stats/                  # 統計數據目錄
│       └── ... (JSON 格式統計報告)
│
├── logs/                       # [日誌] 系統日誌
│   ├── system.log              # 主程式運行日誌
│   ├── network/                # [0.5] 網路服務層日誌
│   │   ├── daemon.log          # 核心守護日誌
│   │   ├── node_pool.log       # 節點清單更新日誌
│   │   ├── node_switch.log     # 節點切換日誌
│   │   └── health_check.log    # 健康檢查日誌
│   ├── download.log            # [6] 下載執行詳細日誌
│   └── error/                  # 錯誤日誌存檔
│       └── YYYYMMDD.log
│
├── src/                        # [源碼] 核心代碼庫
│   ├── __init__.py
│   ├── main.py                 # [1] 系統入口 (Entry Point)
│   │
│   ├── core/                   # 核心基礎設施 (Infrastructure)
│   │   ├── __init__.py
│   │   ├── base_service.py     # 服務基類（統一 start/stop 介面）★ 新增
│   │   ├── config_loader.py    # [0] 配置載入與驗證
│   │   ├── database.py         # [1.1] 資料庫連接與 ORM
│   │   ├── event_bus.py        # 事件匯流排 (區塊間通信核心)
│   │   └── logger.py           # 統一日誌模組
│   │
│   ├── network/                # [0.5] 網路服務層 (Network Service) ★ 基礎設施
│   │   ├── __init__.py
│   │   ├── service.py          # 服務入口 (start/stop/restart) ★ 含可用池管理
│   │   ├── daemon.py           # [0.5.1] 核心守護進程 (Clash Process Manager)
│   │   ├── node_pool_manager.py# [0.5.2] 節點清單管理器 (免費節點) ★ 含可用池驗證
│   │   ├── node_switcher.py    # [0.5.3] 節點切換器 (3小時定時切換)
│   │   ├── env_injector.py     # [0.5.4] 環境注入
│   │   ├── routing_rules.py    # [0.5.5] 分流規則
│   │   ├── health_checker.py   # [0.5.6] 健康檢查
│   │   └── clash_api.py        # Clash RESTful API 客戶端
│   │
│   ├── services/               # ★ V3 新增：合併後的業務服務
│   │   ├── __init__.py
│   │   │
│   │   ├── system_init/        # [1] SystemInitService ★ 獨立守護（繼承 BaseService）
│   │   │   ├── __init__.py
│   │   │   ├── service.py      # 服務入口（繼承 BaseService）
│   │   │   ├── db_init.py      # 資料庫初始化（SQLite WAL）
│   │   │   ├── tool_checker.py # FFmpeg/yt-dlp 檢查
│   │   │   └── updater.py      # yt-dlp 自動更新
│   │   │
│   │   ├── subscription/       # [2] SubscriptionSyncService ★ 獨立守護（繼承 BaseService）
│   │   │   ├── __init__.py
│   │   │   ├── service.py      # 服務入口（繼承 BaseService）
│   │   │   ├── syncer.py       # 同步邏輯（條件式更新）
│   │   │   ├── diff_checker.py # 差異比對器
│   │   │   ├── youtube_api.py  # YouTube API 封裝
│   │   │   └── categorizer.py  # 自動分類（22 個分類）
│   │   │
│   │   ├── watcher/            # [3] WatchFolderService ★ 獨立守護（繼承 BaseService）
│   │   │   ├── __init__.py
│   │   │   ├── service.py      # 服務入口（繼承 BaseService）
│   │   │   ├── observer.py     # watchdog 檔案監控
│   │   │   └── parser.py       # 連結解析與驗證
│   │   │
│   │   ├── indexing/           # [4+5] IndexingService ★ 合併：索引+佇列（繼承 BaseService）
│   │   │   ├── __init__.py
│   │   │   ├── service.py      # 服務入口（繼承 BaseService）
│   │   │   ├── indexer.py      # 影片索引（RSS + yt-dlp）
│   │   │   ├── filter.py       # 過濾規則引擎
│   │   │   ├── priority.py     # 優先順序計算器
│   │   │   ├── queue.py        # 佇列管理（SQLite 後端）
│   │   │   └── vip_handler.py  # VIP 插隊機制
│   │   │
│   │   └── download/           # [6+7+8] DownloadService ★ 合併：下載+後處理+輸出（繼承 BaseService）
│   │       ├── __init__.py
│   │       ├── service.py      # 服務入口（繼承 BaseService）
│   │       ├── executor.py     # 下載執行器（yt-dlp 封裝）
│   │       ├── preset_selector.py # ★ Preset 選擇器（影片/音訊格式）
│   │       ├── progress.py     # 進度追蹤（rich UI）
│   │       ├── processor.py    # 後處理（元數據、縮圖、字幕）
│   │       ├── organizer.py    # 檔案整理與命名
│   │       ├── nfo.py          # NFO 生成（Plex/Jellyfin）
│   │       └── notifier.py     # 通知系統（Apprise）
│   │
│   └── utils/                  # 通用工具庫 (Utilities)
│       ├── __init__.py
│       ├── file_ops.py         # 原子性檔案操作
│       ├── string_ops.py       # 字串處理與檔名清理
│       └── time_ops.py         # 時間格式轉換
│
├── tools/                      # [工具] 外部工具集 (Portable)
│   ├── bin/                    # 二進制執行檔
│   │   ├── mihomo.exe          # [0.5] Clash.Meta 核心
│   │   ├── yt-dlp.exe          # [6+7+8] 下載器核心
│   │   ├── ffmpeg.exe          # [6+7+8] 轉檔/合併工具
│   │   ├── ffprobe.exe         # [6+7+8] 媒體分析工具
│   │   ├── atomicparsley.exe   # [6+7+8] 封面嵌入工具 (可選)
│   │   └── deno.exe            # ★ 未來預留：yt-dlp 可能需要的 JS 運行時
│   └── scripts/                # 維護與輔助腳本
│       ├── update_tools.bat    # 更新 bin/ 下的工具
│       ├── update_ytdlp.bat    # 更新 yt-dlp 到 nightly 版本
│       ├── backup_db.bat       # 備份資料庫
│       ├── maintain_db.bat     # 資料庫維護 (VACUUM/ANALYZE/REINDEX)
│       └── setup_env.bat       # 初始化開發環境
│
├── .watch/                     # [3] 監控資料夾 (Watch Folders)
│   ├── vip.txt                 # VIP 插隊任務 (高優先)
│   ├── normal.txt              # 普通任務 (低優先)
│   ├── playlist.txt            # 播放清單任務
│   ├── processed/              # 已處理記錄 (保留 30 天)
│   │   ├── vip_YYYYMMDD_HHMMSS.txt
│   │   └── normal_YYYYMMDD_HHMMSS.txt
│   └── error/                  # 無效連結記錄
│       └── invalid_YYYYMMDD.txt
│
├── downloads/                  # [輸出] 下載成品目錄
│   ├── .temp/                  # 下載中暫存區 (隱藏目錄)
│   └── (分類目錄)/...          # 最終成品 (依 presets.yaml 歸檔)
│
├── reports/                    # [8] 統計報告輸出
│   ├── execution/              # 執行報告
│   │   └── execution_YYYYMMDD_HHMMSS.json
│   └── sync/                   # 同步報告
│       └── sync_report_YYYYMMDD_HHMMSS.json
│
├── requirements.txt            # Python 依賴清單
└── README.md                   # 專案說明與使用手冊
```

## 💡 設計理念

1.  **依賴隔離 (Isolation)**
    *   使用專案級 `.venv`，確保依賴庫版本獨立，不受系統或其他專案影響。

2.  **基礎設施分離 (Infrastructure Separation)**
    *   `src/network/` 被獨立於 `src/services/` 之外。這強調了網路層是整個系統的「地基」，所有業務服務都依賴它，但它不依賴業務服務。

3.  **所有服務繼承 BaseService (All Services Inherit BaseService)** ★ 2025-11 V3 更新
    *   所有 6 個服務都繼承 `BaseService` 基類，統一 start/stop 介面：
        *   `[0.5] NetworkService` → 獨立運行（節點更新、健康檢查、節點切換）
        *   `[1] SystemInitService` → 獨立運行（健康檢查、yt-dlp 更新）
        *   `[2] SubscriptionSyncService` → 獨立運行（訂閱同步、頻道更新檢查）
        *   `[3] WatchFolderService` → 獨立運行（檔案監控）
        *   `[4+5] IndexingService` → 業務處理（索引+佇列）
        *   `[6+7+8] DownloadService` → 業務處理（下載+後處理+輸出）

    *   設計優點：故障隔離、獨立擴展、符合「關注點分離」原則、統一生命週期管理。

4.  **配置與數據分離 (Config vs Data)**
    *   `config/` 存放靜態配置（人寫給程式看的）。
    *   `data/` 存放動態數據（程式運行產生的）。
    *   這種分離極大簡化了備份策略：備份 `config/` + `data/` 即備份全系統。

4.  **工具便攜性 (Tool Portability)**
    *   `tools/bin/` 集中管理所有外部 exe。
    *   `yt-dlp` 會自動優先使用同目錄下的 `ffmpeg.exe`，無需額外配置環境變數。
    *   整個專案資料夾可直接複製到另一台 Windows 電腦運行，無需重新安裝 FFmpeg。

6.  **模組化業務 (Modular Business Logic)** ★ V3 更新
    *   V3 架構合併後，服務對應目錄（子目錄結構）：
        *   `[1] SystemInitService` → `src/services/system_init/`
        *   `[2] SubscriptionSyncService` → `src/services/subscription/`
        *   `[3] WatchFolderService` → `src/services/watcher/`
        *   `[4+5] IndexingService` → `src/services/indexing/`
        *   `[6+7+8] DownloadService` → `src/services/download/`
    *   維護時可快速定位代碼，例如「索引出問題」直接看 `src/services/indexing/`。

7.  **區塊職責分層 (Block Responsibility Layering)** ★ 2025-11 V3 更新
    *   **基礎設施層**：`[0.5]` `[1]` `[2]` `[3]` → 獨立守護進程，各自排程
    *   **業務處理層**：`[4+5]` `[6+7+8]` → 合併為 2 個高內聚服務
    *   **設計理念**：按職責分組，而非按技術分層

8.  **統一服務基類 (Unified Service Base Class)** ★ 2025-11 新增
    *   **所有 6 個服務都繼承 `BaseService` 基類**
    *   統一介面：`start()`, `stop()`, `_startup_check()`, `_setup_schedules()`
    *   main.py 依序啟動：網路 → 系統 → 訂閱 → Watch → 索引 → 下載
    *   優雅關閉：反向順序停止，確保資源正確釋放
    *   繼承服務列表：
        *   `[0.5] NetworkService` - 網路服務
        *   `[1] SystemInitService` - 系統初始化
        *   `[2] SubscriptionSyncService` - 訂閱同步
        *   `[3] WatchFolderService` - Watch Folder 監控
        *   `[4+5] IndexingService` - 索引+佇列
        *   `[6+7+8] DownloadService` - 下載+後處理+輸出

9.  **服務合併原則 (Service Consolidation)** ★ 2025-11 V3 新增
    *   **[4+5] IndexingService**：索引 + 佇列 = 「發現 → 排隊」連續流程
    *   **[6+7+8] DownloadService**：下載 + 後處理 + 輸出 = 「取得 → 處理 → 輸出」連續流程
    *   **優勢**：6 個服務 vs 原本 9 個區塊，降低複雜度，提高內聚性

10. **未來擴展預留 (Future Extensibility)** ★ 2025-11 V3 新增
    *   `tools/bin/deno.exe`：yt-dlp 未來可能需要的 JS 運行時
    *   yt-dlp 會自動偵測同目錄下的 deno.exe，無需改代碼
    *   便攜式設計：整個 `tools/bin/` 複製到新電腦就能跑

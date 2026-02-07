# L:\YT_AUTO 項目完整樹狀圖

## 📁 頂層文件
```
L:\YT_AUTO\
├── main.py                         # 主程序入口
├── requirements.txt                # Python 依賴
├── temp_py_files.txt              # 臨時文件列表
├── .gitignore                     # Git 忽略文件
└── README.md                      # 項目說明文檔
```

## 📁 .watch/ - 監控目錄
```
.watch/
├── error/
│   └── error_20251129_191358.txt
├── normal.txt                     # 正常監控列表
├── playlist.txt                  # 播放列表
└── vip.txt                        # VIP 列表
```

## 📁 config/ - 配置文件
```
config/
├── auto_categorize.yaml           # 自動分類配置
├── config.yaml                    # 主配置文件 [BLOCK-6-7-8 下載設置]
├── network.yaml                   # 網絡配置
├── node_sources.yaml              # 節點來源配置
├── presets.yaml                   # 預設配置 [BLOCK-6-7-8 下載預設]
├── rules.yaml                     # 規則配置 [BLOCK-6-7-8 下載規則]
├── youtube_api_keys.json          # YouTube API 密鑰
└── youtube_credentials.json       # YouTube 憑證
```

## 📁 data/ - 數據目錄
```
data/
├── download_archive.txt           # [BLOCK-6-7-8] 下載存檔
├── youtube_monitor.db            # YouTube 監控數據庫
├── youtube_token.pickle           # YouTube 令牌
├── ytauto.db                      # [BLOCK-6-7-8] 主數據庫（videos表）
├── ytauto.db-shm                  # SQLite 共享內存文件
├── ytauto.db-wal                  # SQLite 預寫日誌
├── ytauto.db.backup_20251216     # 數據庫備份 (2025-12-16)
├── ytauto (1).db-shm             # 舊版共享內存文件
├── ytauto (1).db-wal              # 舊版預寫日誌
├── network/
│   ├── clash_config.yaml          # Clash 配置
│   ├── nodes_pool.json            # 節點池
│   ├── node_stats.json            # 節點統計
│   ├── verified_nodes.json        # 已驗證節點
│   ├── cache.db                   # 網絡緩存數據庫
│   └── geoip.metadb              # GeoIP 數據庫
├── reports/                       # 報告目錄 (已排除，包含大量 JSON 文件)
└── stats/                         # 統計數據目錄
```

## 📁 debug/ - 調試文件
```
debug/
├── docs/                          # 調試文檔
└── 區塊0/
    ├── check_queue.py
    ├── check_queue2.py
    ├── check_queue3.py
    ├── concurrent_test_report.md
    ├── diagnose.py
    ├── diagnose_download_failure.py  # BLOCK-6-7-8
    ├── diagnose_ratelimit.py         # BLOCK-6-7-8
    ├── quick_test.py
    ├── test_concurrent_detailed.py   # BLOCK-6-7-8
    └── test_download_video.py        # BLOCK-6-7-8
```


## 📁 src/ - 源代碼
```
src/
├── core/                          # 核心模塊
│   ├── base_service.py
│   ├── config_loader.py
│   ├── database.py
│   ├── event_bus.py
│   ├── health_check.py
│   ├── logger.py
│   ├── repositories.py
│   ├── scheduled_checks.py
│   ├── thread_manager.py          # BLOCK-6 (下載執行緒管理)
│   └── __init__.py
├── modules/                       # 功能模塊
│   ├── downloader/               # [區塊 6.7.8] 下載模塊
│   │   ├── auth/
│   │   │   ├── manager.py        # BLOCK-8 (認證管理)
│   │   │   └── __init__.py       # BLOCK-8
│   │   ├── completion.py         # BLOCK-8
│   │   ├── error_handler.py      # BLOCK-6-7-8 共用
│   │   ├── executor.py           # BLOCK-6
│   │   ├── nfo_generator.py      # BLOCK-8
│   │   ├── processor.py          # BLOCK-7
│   │   ├── progress_tracker.py   # BLOCK-6-7-8 共用
│   │   ├── service.py            # BLOCK-6-7-8 (整合服務層)
│   │   ├── ui.py                 # BLOCK-6-7-8 (UI顯示層)
│   │   ├── ytdlp_wrapper.py      # BLOCK-8
│   │   └── __init__.py
│   ├── indexer/                   # 索引模塊
│   │   ├── filter.py
│   │   ├── manager.py
│   │   ├── metadata.py
│   │   ├── priority.py
│   │   ├── service.py
│   │   ├── worker.py
│   │   └── __init__.py
│   ├── notification/              # 通知模塊
│   │   ├── notifier.py
│   │   └── __init__.py
│   ├── queue/                     # 隊列模塊
│   │   ├── concurrency.py        # BLOCK-5-6 (並發控制)
│   │   ├── config_loader.py      # BLOCK-5-6 (配置載入)
│   │   ├── manager.py            # BLOCK-5-6 (佇列管理)
│   │   ├── resource_monitor.py   # BLOCK-5-6 (資源監控)
│   │   ├── task_builder.py       # BLOCK-5-6 (任務建構)
│   │   ├── vip_handler.py        # BLOCK-5-6 (VIP處理)
│   │   └── __init__.py           # BLOCK-5-6
│   ├── reporter/                  # 報告模塊
│   │   ├── cleaner.py
│   │   ├── generator.py
│   │   ├── notifier.py
│   │   ├── stats_updater.py
│   │   └── __init__.py
│   ├── reporting/                # 報告生成
│   │   ├── report_generator.py
│   │   └── __init__.py
│   ├── scheduler/                 # 調度模塊
│   │   ├── health_checker.py
│   │   ├── manager.py
│   │   ├── mode_selector.py
│   │   ├── recovery.py
│   │   └── __init__.py
│   ├── subscription/              # 訂閱模塊
│   │   ├── api_key_manager.py
│   │   ├── categorization/
│   │   │   ├── semantic_analyzer.py
│   │   │   └── __init__.py
│   │   ├── daemon.py
│   │   ├── rss_fetcher.py
│   │   ├── syncer.py
│   │   ├── youtube_api.py
│   │   └── __init__.py
│   └── watcher/                   # 監控模塊
│       ├── observer.py
│       ├── parser.py
│       ├── service.py
│       └── __init__.py
├── network/                       # 網絡模塊
│   ├── clash_api.py
│   ├── daemon.py
│   ├── env_injector.py
│   ├── health_checker.py
│   ├── node_pool_manager.py
│   ├── node_switcher.py
│   ├── routing_rules.py
│   ├── service.py
│   └── __init__.py
├── ui/                            # 用戶界面
│   ├── blocks/                    # UI 區塊
│   │   ├── download_block.py     # BLOCK-6-7-8 (下載區塊UI)
│   │   ├── process_block.py
│   │   ├── stats_block.py
│   │   ├── system_block.py
│   │   └── __init__.py
│   ├── event_router.py
│   ├── terminal_app.py
│   └── __init__.py
├── utils/                         # 工具函數
│   ├── file_ops.py
│   ├── string_ops.py
│   ├── time_ops.py
│   └── __init__.py
├── main.py                        # 源代碼主入口
├── logs/                          # 日誌目錄
│   ├── network/
│   └── system/
└── __init__.py
```

## 📁 tests/ - 測試目錄
```
tests/
├── core/
│   ├── block4_5/                  # 區塊 4.5 測試
│   │   ├── conftest.py
│   │   ├── test_indexer_worker.py
│   │   ├── test_integration.py
│   │   ├── test_queue_manager.py
│   │   ├── test_recovery_manager.py
│   │   ├── test_repositories.py
│   │   ├── test_vip_handler.py
│   │   └── __init__.py
│   ├── block6_7_8/                # [區塊 6.7.8] 測試
│   │   ├── conftest.py
│   │   ├── test_error_handler.py  # BLOCK-6-7-8
│   │   ├── test_executor.py       # BLOCK-6
│   │   ├── test_nfo_generator.py  # BLOCK-8
│   │   ├── test_processor.py      # BLOCK-7
│   │   ├── test_progress_tracker.py # BLOCK-6-7-8
│   │   ├── test_ytdlp_wrapper.py  # BLOCK-8
│   │   └── __init__.py
│   ├── test_block1_core_standalone.py
│   ├── test_block2_subscription_standalone.py
│   ├── test_block3_watcher_standalone.py
│   └── test_network_service_standalone.py
├── downloads/                      # 下載測試
│   └── .temp/
├── fixtures/                      # 測試配置
│   └── test_clash_config.yaml
├── integration/                   # 集成測試
│   ├── test_api_key_integration.py
│   ├── test_block2_config_only.py
│   ├── test_block2_full_simulation.py
│   ├── test_block2_real.py
│   ├── test_block2_real_categorization.py
│   ├── test_block2_subscription_sync.py
│   ├── test_clash_daemon.py
│   ├── test_improved_categorization.py
│   ├── test_network_service.py
│   ├── test_new_channel_categorize.py
│   ├── test_node_pool.py
│   ├── test_vpn_network.py
│   └── test_youtube_oauth.py
└── unit/                          # 單元測試
    ├── categorization/
    │   ├── test_semantic_analyzer.py
    │   └── __init__.py
    ├── config/
    │   ├── test_config_encoding.py
    │   ├── test_config_loader.py
    │   └── __init__.py
    ├── network/
    │   ├── test_clash_config_gen.py
    │   ├── test_env_injector.py
    │   ├── test_routing_rules.py
    │   └── __init__.py
    ├── subscription/
    │   ├── test_api_key_manager.py
    │   ├── test_sync_subscriptions.py
    │   ├── test_youtube_api.py
    │   ├── test_youtube_oauth_real.py
    │   └── __init__.py
    ├── test_queue_integration.py
    ├── test_sponsorblock_integration.py
    └── test_task_builder.py
```

## 📁 scripts/ - 腳本目錄
```
scripts/
├── cleanup_temp_files.py         # 清理腳本
├── README.md                      # 腳本說明
├── maintenance/                   # 維護腳本
│   ├── merge_categories.py
│   ├── migrate_add_live_status.py
│   ├── migrate_yaml_to_db.py
│   └── reset_download_status.py   # BLOCK-6-7-8
├── queries/                       # 查詢腳本
│   ├── check_95_detail.py
│   ├── check_95_now.py
│   ├── check_95_status.py
│   ├── check_duplicates.py
│   ├── check_evelyn.py
│   ├── check_priority.py
│   ├── check_sample.py
│   └── check_uncategorized.py
├── updates/                       # 更新腳本
│   ├── enable_all_channels.py
│   ├── update_category.py
│   ├── update_evelyn.py
│   └── update_priority_95.py
└── verification/                  # 驗證腳本
    ├── verify_completed_files.py  # BLOCK-6-7-8
    ├── verify_english_logs.py
    ├── verify_migration.py
    └── verify_v2.py
```

## 📁 tools/ - 工具目錄
```
tools/
├── bin/                           # 二進制工具
├── debug/                         # 調試工具
│   ├── analyze_path_bug.py
│   ├── check_failed_videos.py     # BLOCK-6-7-8
│   ├── check_nested_paths.py      # BLOCK-6-7-8
│   ├── deep_nested_analysis.py    # BLOCK-6-7-8
│   ├── query_errors.py
│   └── reset_completed_videos.py  # BLOCK-6-7-8
├── manual/                        # 手動工具
│   └── force_switch_node.py
├── plugins/                       # 插件
│   ├── yt_dlp_plugins/            # [BLOCK-8] yt-dlp 插件
│   │   └── extractor/
│   │       ├── getpot.py          # BLOCK-8
│   │       ├── getpot_bgutil.py   # BLOCK-8
│   │       ├── getpot_bgutil_http.py # BLOCK-8
│   │       ├── getpot_bgutil_script.py # BLOCK-8
│   │       └── getpot_client.py   # BLOCK-8
│   └── (其他插件目錄)
└── scripts/                       # 腳本工具
    ├── backup_db.bat             # BLOCK-1 (數據庫備份)
    ├── maintain_db.bat            # BLOCK-1 (數據庫維護)
    ├── setup_env.bat              # BLOCK-1 (環境初始化)
    ├── update_tools.bat           # BLOCK-1 (批量工具更新)
    └── update_ytdlp.bat           # BLOCK-1 (yt-dlp工具更新)
```

## 📁 其他目錄
```
├── logs/                          # 系統日誌
│   ├── network/
│   └── system/
├── reports/                       # 報告輸出 (多個 JSON 文件)
├── .specs/                        # 規格文件目錄
└── .gitignore                     # Git 忽略文件
```


## 📊 統計信息
- **總 Python 文件**: 150+ 個
- **配置文件**: 10+ 個 YAML/JSON
- **文檔文件**: 40+ 個 MD
- **測試文件**: 40+ 個測試
- **腳本文件**: 20+ 個工具腳本

## 🏗️ 架構特點
1. **模組化設計**: 核心功能分離到獨立模組
2. **四區塊架構**: Block1-Block4 的 UI 設計
3. **完整測試**: 單元測試 + 集成測試
4. **自動化**: 大量維護和查詢腳本
5. **網絡管理**: VPN 節點池和自動切換
6. **智能分類**: 語義分析和自動分類

---

# 🎯 區塊完整文件索引

> **注意**: 區塊 6、7、8 已合併為統一的下載執行模塊

---

## BLOCK-1: 系統初始化與維護

> **說明**: 系統初始化、健康檢查、工具更新、環境管理

### 核心代碼
- `src/core/config_loader.py` - 配置載入器
- `src/core/database.py` - 資料庫管理
- `src/core/logger.py` - 日誌系統
- `src/core/event_bus.py` - 事件總線
- `src/core/health_check.py` - 健康檢查（即時）
- `src/core/scheduled_checks.py` - 定期檢查（24h健康檢查、3天yt-dlp更新）
- `src/core/base_service.py` - 服務基類
- `src/core/repositories.py` - 資料庫存取層
- `src/main.py` - 系統主入口

### 維護工具
- `tools/scripts/setup_env.bat` - 環境初始化腳本
- `tools/scripts/update_ytdlp.bat` - yt-dlp 工具更新
- `tools/scripts/update_tools.bat` - 批量工具更新
- `tools/scripts/backup_db.bat` - 數據庫備份
- `tools/scripts/maintain_db.bat` - 數據庫維護

### 測試代碼
- `tests/core/test_block1_core_standalone.py` - Block 1 獨立測試

---

## BLOCK-6: 下載執行器

### 核心代碼
- `src/modules/downloader/executor.py` - 下載執行器主文件
- `src/modules/downloader/error_handler.py` - 錯誤處理（共用）
- `src/modules/downloader/progress_tracker.py` - 進度追蹤（共用）
- `src/modules/downloader/service.py` - 下載服務整合層
- `src/modules/downloader/ui.py` - 下載 UI 顯示層
- `src/core/thread_manager.py` - 執行緒管理器（下載執行緒池）

### 測試代碼
- `tests/core/block6_7_8/conftest.py` - 測試配置
- `tests/core/block6_7_8/test_executor.py` - 執行器測試
- `tests/core/block6_7_8/test_error_handler.py` - 錯誤處理測試
- `tests/core/block6_7_8/test_progress_tracker.py` - 進度追蹤測試

### UI 組件
- `src/ui/blocks/download_block.py` - 下載區塊 UI

### 調試工具
- `debug/區塊0/test_download_video.py` - 下載測試腳本
- `debug/區塊0/diagnose_download_failure.py` - 下載失敗診斷
- `debug/區塊0/diagnose_ratelimit.py` - 速率限制診斷
- `debug/區塊0/test_concurrent_download.py` - 並發下載測試
- `debug/區塊0/test_concurrent_detailed.py` - 詳細並發測試
- `tools/debug/check_failed_videos.py` - 檢查失敗影片
- `tools/debug/check_nested_paths.py` - 檢查嵌套路徑
- `tools/debug/deep_nested_analysis.py` - 深度嵌套分析
- `tools/debug/reset_completed_videos.py` - 重置已完成影片

---

## BLOCK-7: 下載處理器

### 核心代碼
- `src/modules/downloader/processor.py` - 下載處理器主文件
- `src/modules/downloader/error_handler.py` - 錯誤處理（共用）
- `src/modules/downloader/progress_tracker.py` - 進度追蹤（共用）
- `src/modules/downloader/service.py` - 下載服務整合層

### 測試代碼
- `tests/core/block6_7_8/test_processor.py` - 處理器測試
- `tests/core/block6_7_8/test_error_handler.py` - 錯誤處理測試

---

## BLOCK-8: yt-dlp 包裝器

### 核心代碼
- `src/modules/downloader/ytdlp_wrapper.py` - yt-dlp 包裝器主文件
- `src/modules/downloader/nfo_generator.py` - NFO 文件生成器
- `src/modules/downloader/completion.py` - 下載完成處理
- `src/modules/downloader/auth/manager.py` - YouTube 認證管理器
- `src/modules/downloader/auth/__init__.py` - 認證模組初始化

### 測試代碼
- `tests/core/block6_7_8/test_ytdlp_wrapper.py` - yt-dlp 包裝器測試
- `tests/core/block6_7_8/test_nfo_generator.py` - NFO 生成器測試

### yt-dlp 插件
- `tools/plugins/yt_dlp_plugins/extractor/getpot.py` - 主插件文件
- `tools/plugins/yt_dlp_plugins/extractor/getpot_bgutil.py` - bgutil 支持
- `tools/plugins/yt_dlp_plugins/extractor/getpot_bgutil_http.py` - HTTP 支持
- `tools/plugins/yt_dlp_plugins/extractor/getpot_bgutil_script.py` - Script 支持
- `tools/plugins/yt_dlp_plugins/extractor/getpot_client.py` - 客戶端支持

---

## BLOCK-6-7-8 共用資源

### 配置文件
- `config/config.yaml` - 主配置文件（下載設置部分）
  - `download.max_concurrent` - 最大並發數
  - `download.quality` - 下載畫質
  - `download.format` - 下載格式
  - `download.sponsorblock` - SponsorBlock 設置
  - `download.subtitle` - 字幕設置
  - `download.thumbnail` - 縮圖設置
- `config/presets.yaml` - 下載預設配置
- `config/rules.yaml` - 下載規則配置

### 數據文件
- `data/download_archive.txt` - yt-dlp 下載存檔
- `data/ytauto.db` - 主數據庫（videos 表）
- `data/youtube_token.pickle` - YouTube 認證令牌

### 下載目錄
- `downloads/` - 主下載目錄
  - `downloads/.temp/` - 臨時下載目錄
  - `downloads/科技/` - 科技類影片
  - `downloads/科普知識/` - 科普類影片
  - `downloads/財經投資/` - 財經類影片
  - `downloads/健康醫療/` - 健康類影片
  - `downloads/政論評論/` - 政論類影片
  - `downloads/教育/` - 教育類影片
  - `downloads/歷史人文/` - 人文類影片
  - `downloads/生活日常/` - 生活類影片
  - `downloads/商業管理/` - 商業類影片
  - `downloads/新聞時事/` - 新聞類影片

### 維護腳本
- `scripts/maintenance/reset_download_status.py` - 重置下載狀態
- `scripts/verification/verify_completed_files.py` - 驗證已完成文件

### 技術文檔
- `.docs/技術文件/20260123/05_6.7.8_V1.md` - 區塊 6.7.8 技術文檔

---

## BLOCK-5-6: 佇列管理與下載執行橋接層

> **說明**: 此區塊連接佇列管理（Block 5）與下載執行（Block 6），負責任務分發和下載調度

### 核心代碼
- `src/modules/queue/manager.py` - 佇列管理器（從佇列取任務，提交給下載執行器）
- `src/modules/queue/task_builder.py` - 任務建構器（生成下載任務配置）
- `src/modules/queue/config_loader.py` - 配置載入器（載入下載配置）
- `src/modules/queue/concurrency.py` - 並發控制（管理並發下載數量）
- `src/modules/queue/resource_monitor.py` - 資源監控（監控系統資源）
- `src/modules/queue/vip_handler.py` - VIP 處理器（優先級任務處理）
- `src/modules/queue/__init__.py` - 模組初始化

### 測試代碼
- `tests/core/block4_5/test_queue_manager.py` - 佇列管理器測試
- `tests/core/block4_5/test_vip_handler.py` - VIP 處理器測試
- `tests/unit/test_task_builder.py` - 任務建構器測試

### 連接關係
```
[Block 3] Watch Folder (監控文件夾)
    ↓
[Block 4] Video Indexer (影片索引)
    ↓
[Block 5] Queue Manager (佇列管理) ← BLOCK-5-6 開始
    ↓
[Block 6] Download Executor (下載執行) ← BLOCK-5-6 結束
```

---

## 📊 區塊文件統計總覽

### BLOCK-1: 系統初始化
| 類別 | 數量 | 說明 |
|------|------|------|
| **核心代碼** | 9 個 | config_loader, database, logger, event_bus, health_check 等 |
| **維護工具** | 5 個 | setup_env, update_ytdlp, update_tools, backup_db, maintain_db |
| **測試代碼** | 1 個 | test_block1_core_standalone.py |
| **總計** | **15 個** | 系統初始化與維護基礎設施 |

### BLOCK-6.7.8: 下載執行系統
| 類別 | 數量 | 說明 |
|------|------|------|
| **核心代碼** | 14 個 | executor, processor, ytdlp_wrapper, auth, service, ui 等 |
| **測試代碼** | 7 個 | 完整的單元測試覆蓋 |
| **UI 組件** | 1 個 | download_block.py |
| **配置文件** | 3 個 | config.yaml, presets.yaml, rules.yaml |
| **數據文件** | 3 個 | download_archive.txt, ytauto.db, token |
| **調試工具** | 9 個 | 診斷和測試腳本 |
| **yt-dlp 插件** | 5 個 | getpot 系列插件 |
| **維護腳本** | 2 個 | 重置、驗證腳本 |
| **技術文檔** | 1 個 | 區塊說明文檔 |
| **下載目錄** | 10+ 個 | 分類下載目錄 |
| **佇列模組** | 7 個 | BLOCK-5-6 橋接層 |
| **總計** | **62+ 個** | 完整的下載執行系統（含佇列管理）|

---

## 🔗 區塊關係圖

```
BLOCK-1 (系統初始化)
    ├── ConfigLoader (載入配置)
    ├── Database (初始化資料庫)
    ├── Logger (設置日誌系統)
    ├── EventBus (啟動事件總線)
    ├── HealthChecker (健康檢查 24h)
    └── ScheduledChecks (yt-dlp更新 3天)

BLOCK-5-6 (佇列管理 → 下載執行)
    ├── QueueManager (從佇列取任務)
    ├── TaskBuilder (建構下載任務)
    └── 提交給 → BLOCK-6 (DownloadExecutor)

BLOCK-6 (執行器)
    ├── 調用 → BLOCK-7 (處理器)
    ├── 調用 → BLOCK-8 (yt-dlp包裝器)
    └── 使用 → ThreadManager (執行緒管理)

BLOCK-7 (處理器)
    ├── 調用 → BLOCK-8 (yt-dlp包裝器)
    └── 使用 → 共用組件 (錯誤處理、進度追蹤)

BLOCK-8 (yt-dlp包裝器)
    ├── 使用 → yt-dlp 插件
    ├── 使用 → AuthManager (認證管理器)
    └── 使用 → NFO 生成器

共用資源
    ├── BLOCK-1 維護工具 (tools/scripts/*.bat)
    ├── 配置文件 (config/)
    ├── 數據庫 (ytauto.db)
    └── 下載目錄 (downloads/)
```

---
*文檔版本: v6.0 - 完整標記版（含 BLOCK-1 與 BLOCK-5-6）*
*更新時間: 2026-01-25*
*路徑: L:\YT_AUTO*

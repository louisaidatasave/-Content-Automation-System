# Scripts 目錄說明

本目錄包含 YTAUTO V2 的各種工具腳本，已按用途分類整理。

## 目錄結構

```
scripts/
├── queries/         # 查詢/檢查腳本
├── updates/         # 更新/修改腳本
├── maintenance/     # 維護/遷移腳本
└── verification/    # 驗證腳本
```

---

## 📊 queries/ - 查詢檢查腳本

用於查詢資料庫狀態、統計信息等（只讀操作）。

| 腳本 | 用途 | 使用方式 |
|------|------|---------|
| `check_95_detail.py` | 查詢 priority=95 頻道詳細狀態 | `python scripts/queries/check_95_detail.py` |
| `check_95_now.py` | 檢查 priority=95 當前狀態 | `python scripts/queries/check_95_now.py` |
| `check_95_status.py` | 檢查 priority=95 整體狀態 | `python scripts/queries/check_95_status.py` |
| `check_duplicates.py` | 檢查重複頻道 | `python scripts/queries/check_duplicates.py` |
| `check_evelyn.py` | 查詢特定頻道 "Evelyn" | `python scripts/queries/check_evelyn.py` |
| `check_priority.py` | 檢查優先權重分佈 | `python scripts/queries/check_priority.py` |
| `check_sample.py` | 抽樣檢查記錄 | `python scripts/queries/check_sample.py` |
| `check_uncategorized.py` | 查詢未分類頻道 | `python scripts/queries/check_uncategorized.py` |

⚠️ **注意：** 這些腳本只讀取資料，不會修改資料庫。

---

## ✏️ updates/ - 更新修改腳本

用於批量修改資料庫中的頻道設置（寫操作）。

| 腳本 | 用途 | 使用方式 |
|------|------|---------|
| `enable_all_channels.py` | 啟用所有頻道 | `python scripts/updates/enable_all_channels.py` |
| `update_category.py` | 更新頻道分類 | `python scripts/updates/update_category.py` |
| `update_evelyn.py` | 更新 Evelyn 頻道設置 | `python scripts/updates/update_evelyn.py` |
| `update_priority_95.py` | 批次更新 priority=95 | `python scripts/updates/update_priority_95.py` |

⚠️ **警告：** 這些腳本會修改資料庫，執行前請確認操作內容！

---

## 🔧 maintenance/ - 維護遷移腳本

用於資料庫維護、遷移、清理等操作。

| 腳本 | 用途 | 狀態 | 使用方式 |
|------|------|------|---------|
| `migrate_add_live_status.py` | 遷移：新增 live_status 欄位 | ✅ 已執行 | `python scripts/maintenance/migrate_add_live_status.py` |
| `migrate_yaml_to_db.py` | 一次性遷移：YAML → DB | ✅ 已執行 | `python scripts/maintenance/migrate_yaml_to_db.py` |
| `merge_categories.py` | 合併相似分類 | 備用 | `python scripts/maintenance/merge_categories.py` |
| `reset_download_status.py` | 重設下載狀態（清理已刪除檔案） | 備用 | `python scripts/maintenance/reset_download_status.py` |

⚠️ **警告：** 這些是維護工具，執行前請備份資料庫！

---

## ✅ verification/ - 驗證檢查腳本

用於驗證系統完整性、代碼質量等。

| 腳本 | 用途 | 使用方式 |
|------|------|---------|
| `verify_completed_files.py` | 驗證 completed 記錄的檔案是否存在 | `python scripts/verification/verify_completed_files.py [--fix]` |
| `verify_english_logs.py` | 檢測日誌中的中文字符 | `python scripts/verification/verify_english_logs.py` |
| `verify_migration.py` | 驗證資料庫遷移結果 | `python scripts/verification/verify_migration.py` |
| `verify_v2.py` | 精確驗證 completed 記錄 | `python scripts/verification/verify_v2.py` |

💡 **建議：** 定期運行 `verify_completed_files.py` 檢查檔案完整性。

---

## 使用注意事項

### 1. 備份資料庫
執行任何修改操作前，請先備份資料庫：
```bash
cp data/ytauto.db data/ytauto.db.backup
```

### 2. 虛擬環境
某些腳本需要使用項目的虛擬環境：
```bash
.venv\Scripts\python.exe scripts/xxx/xxx.py
```

### 3. 工作目錄
大部分腳本需要在項目根目錄執行：
```bash
cd L:\YT_AUTO
python scripts/xxx/xxx.py
```

### 4. 預覽模式
有些腳本支援預覽模式（不實際修改），建議先預覽：
```bash
python scripts/verification/verify_completed_files.py        # 預覽
python scripts/verification/verify_completed_files.py --fix  # 實際修改
```

---

## 維護建議

### 定期清理
這些腳本大多是臨時工具，建議定期檢查並刪除不再使用的腳本。

### 歸檔策略
- **已完成的遷移腳本：** 可以移到 `archive/` 目錄
- **特定場景的臨時腳本：** 完成後建議刪除（如 check_evelyn.py）

### 推薦保留
以下腳本建議長期保留：
- ✅ `verify_completed_files.py` - 定期驗證檔案完整性
- ✅ `verify_english_logs.py` - 代碼質量檢查
- ✅ `reset_download_status.py` - 修復資料庫狀態

---

**最後更新：** 2026-01-24
**維護者：** YTAUTO V2 Development Team

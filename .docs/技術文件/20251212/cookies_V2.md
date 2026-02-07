# YTAUTO_V2 Cookies/Auth 優化設計文檔 V2

> 整理日期：2025-11-30
> 狀態：設計階段（待實施）
> 目標：實現 24H 不中斷自動化下載

---

## 一、問題背景

### 1.1 YouTube 反爬蟲機制

YouTube 近期加強了反爬蟲機制，常見錯誤：
- `Sign in to confirm you're not a bot`
- `HTTP Error 429` (Too Many Requests)
- `HTTP Error 403` (Forbidden)
- `This video is age-restricted`

### 1.2 核心需求

- **自動化**：不需要手動更新 cookies
- **24H 運作**：程式不中斷
- **穩定性**：有備援機制

---

## 二、技術方案研究

### 2.1 方案比較

| 方案 | 原理 | 自動化 | 24H 可行 | 複雜度 |
|------|------|--------|---------|--------|
| `--cookies-from-browser` | 從瀏覽器讀取最新 cookies | ✅ | ✅ | 低 |
| PO Token Plugin | 自動生成 Proof-of-Origin Token | ✅ | ✅ | 中 |
| cookies.txt 文件 | 靜態文件 | ❌ 需手動 | ❌ 會過期 | 低 |
| Browser Impersonation | 模擬瀏覽器指紋 | ✅ | ⚠️ 部分 | 低 |

### 2.2 官方推薦：雙保險方案

根據 **yt-dlp 官方 PO Token Guide**：

> "The PO Token used for web GVS requests is tied to your YouTube session, so you will need to provide cookies."

**結論：PO Token 和 Cookies 應該一起使用，不是二選一。**

### 2.3 最終方案

```bash
# 雙保險組合
yt-dlp --cookies-from-browser firefox --plugin-dirs ./tools/plugins "URL"
```

**工作原理：**
1. `--cookies-from-browser firefox`：提供 YouTube session（自動讀取最新）
2. PO Token 插件：利用 session 生成有效 token，繞過 bot 檢測

**備援機制：**
- 即使 cookies 有問題 → PO Token 兜底
- 即使 PO Token 有問題 → Cookies 兜底

---

## 三、架構設計

### 3.1 設計決策

**不需要新區塊**，在 [6+7+8] DownloadService 內建立 `auth/` 子模組：

```
src/modules/downloader/
├── auth/                    # ← 新增：Auth 子模組
│   ├── __init__.py
│   └── manager.py           # 統一管理 cookies + PO Token
├── ytdlp_wrapper.py         # 調用 auth.manager
├── error_handler.py         # 調用 auth.manager（錯誤重試）
└── ...
```

**設計理由：**
- ✅ Auth 邏輯集中在一個地方
- ✅ 還是屬於 [6+7+8]，不需要新區塊
- ✅ 維護時只看 `auth/manager.py`
- ✅ 職責清晰：「Auth 是下載的一部分」

### 3.2 模組職責

| 文件 | 職責 |
|------|------|
| `auth/manager.py` | Auth 策略管理、參數生成 |
| `ytdlp_wrapper.py` | 調用 manager 獲取 auth 參數 |
| `error_handler.py` | 檢測 auth 錯誤，觸發重試 |

---

## 四、詳細設計

### 4.1 auth/manager.py

```python
"""
Auth Manager - 統一管理 Cookies 和 PO Token
"""

class AuthManager:
    """Auth 策略管理器"""
    
    # 觸發 auth 重試的錯誤關鍵字
    AUTH_ERROR_KEYWORDS = [
        "sign in to confirm you're not a bot",
        "age-restricted",
        "login required",
        "cookies",
    ]
    
    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.cookies_config = config.get('cookies', {})
        
    def get_auth_params(self) -> List[str]:
        """
        獲取 yt-dlp auth 相關參數
        
        Returns:
            命令行參數列表
        """
        params = []
        
        # 1. Cookies from browser
        browser = self.cookies_config.get('browser', 'firefox')
        if browser:
            params.extend(['--cookies-from-browser', browser])
        
        # 2. Plugin directory (PO Token)
        plugin_dir = self.cookies_config.get('plugin_dir', './tools/plugins')
        if plugin_dir and Path(plugin_dir).exists():
            params.extend(['--plugin-dirs', plugin_dir])
        
        return params
    
    def should_retry_with_auth(self, error_message: str) -> bool:
        """
        判斷是否應該用 auth 重試
        
        Args:
            error_message: 錯誤訊息
            
        Returns:
            是否應該重試
        """
        error_lower = error_message.lower()
        return any(kw in error_lower for kw in self.AUTH_ERROR_KEYWORDS)
```

### 4.2 config.yaml 新增配置

```yaml
# ========== Cookies/Auth 配置 ==========
cookies:
  # 啟用 auth 功能
  enabled: true
  
  # 瀏覽器（用於 --cookies-from-browser）
  browser: "firefox"  # firefox | chrome | edge | null
  
  # 插件目錄（用於 PO Token）
  plugin_dir: "./tools/plugins"
  
  # Node.js 路徑（PO Token 插件需要）
  node_path: "./tools/bin/node.exe"
  
  # 錯誤重試
  retry_on_auth_error: true
  max_auth_retries: 2
```

### 4.3 ytdlp_wrapper.py 修改

```python
def _build_command(self, task: Dict[str, Any]) -> list:
    # ... 現有代碼 ...
    
    # ========== Auth 參數 ==========
    from .auth.manager import AuthManager
    auth_manager = AuthManager(self.config)
    auth_params = auth_manager.get_auth_params()
    cmd.extend(auth_params)
    
    # ... 其餘代碼 ...
```

### 4.4 error_handler.py 擴展

```python
# 在 ErrorType 中已有 AGE_RESTRICTED，擴展處理邏輯

elif error_type == ErrorType.AGE_RESTRICTED:
    # 檢查是否應該用 auth 重試
    from .auth.manager import AuthManager
    auth_manager = AuthManager(self.config)
    
    if auth_manager.should_retry_with_auth(error) and retry_count < 2:
        logger.info(f"[ErrorHandler] Retrying with auth: {video_id}")
        return {
            'should_retry': True,
            'retry_count': retry_count + 1,
            'error_type': error_type.value,
            'use_auth': True  # 標記需要 auth
        }
    else:
        return {
            'should_retry': False,
            'error_type': error_type.value,
            'reason': 'auth_failed'
        }
```

---

## 五、安裝步驟

### 5.1 安裝 PO Token 插件

**步驟 1：下載 Node.js 便攜版**

```bash
# 從 https://nodejs.org/en/download/ 下載 Windows Binary (.zip)
# 解壓後將 node.exe 放入 tools/bin/
```

**步驟 2：創建插件目錄並安裝**

```bash
# 1. 創建插件目錄
mkdir YTAUTO_V2\tools\plugins

# 2. 下載 bgutil-ytdlp-pot-provider
# 從 https://github.com/Brainicism/bgutil-ytdlp-pot-provider/releases
# 解壓到 tools/plugins/bgutil-ytdlp-pot-provider/

# 3. 安裝依賴（在 bgutil-ytdlp-pot-provider/server 目錄）
cd tools\plugins\bgutil-ytdlp-pot-provider\server
npm install --frozen-lockfile
npx tsc
```

**或使用 pip 安裝（更簡單）：**

```bash
# 自動安裝插件框架和 provider
pip install yt-dlp-get-pot bgutil-ytdlp-pot-provider
```

**目錄結構：**
```
YTAUTO_V2/tools/
├── bin/
│   ├── yt-dlp.exe          ✅ 現有
│   ├── ffmpeg.exe          ✅ 現有
│   ├── ffprobe.exe         ✅ 現有
│   ├── mihomo.exe          ✅ 現有
│   ├── atomicparsley.exe   ✅ 現有
│   └── node.exe            ⬜ 待新增（PO Token 插件需要）
│
└── plugins/                 ⬜ 待新增
    └── bgutil-ytdlp-pot-provider/
        └── ...
```

### 5.2 確保 Firefox 登入 YouTube

1. 開啟 Firefox
2. 登入 YouTube 帳號
3. 保持 Firefox 安裝（不需要一直開著）

### 5.3 測試

```bash
# 進入專案目錄
cd YTAUTO_V2

# 測試 cookies + PO Token（使用便攜版 yt-dlp）
.\tools\bin\yt-dlp.exe -v --cookies-from-browser firefox --plugin-dirs .\tools\plugins "https://www.youtube.com/watch?v=dQw4w9WgXcQ"

# 或使用 pip 安裝的插件（自動生效）
.\tools\bin\yt-dlp.exe -v --cookies-from-browser firefox "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
```

**成功標誌：**
- `[youtube] Extracting cookies from firefox`
- `[youtube] [pot:bgutil] Generating PO Token...`

**如果看到以下錯誤，表示需要安裝插件：**
- `Sign in to confirm you're not a bot`

---

## 六、實施計劃

### 6.1 階段一：環境準備

- [ ] 下載 Node.js 便攜版，放入 `tools/bin/node.exe`
- [ ] 創建 `tools/plugins/` 目錄
- [ ] 下載並安裝 bgutil-ytdlp-pot-provider 插件
- [ ] 測試插件是否正常運作

### 6.2 階段二：代碼實現

- [ ] 創建 `src/modules/downloader/auth/` 子模組
- [ ] 實現 `auth/manager.py`
- [ ] 修改 `ytdlp_wrapper.py` 加入 auth 參數
- [ ] 更新 `config/config.yaml` 加入 cookies 配置

### 6.3 階段三：錯誤處理

- [ ] 擴展 `error_handler.py` 的 auth 錯誤處理
- [ ] 實現 auth 重試邏輯
- [ ] 整合測試驗證

---

## 七、開源工具參考

### 7.1 Pinchflat 的三級模式

```elixir
# 來源：tool/pinchflat/lib/pinchflat/sources/source.ex
field :cookie_behaviour, Ecto.Enum, 
  values: [:disabled, :when_needed, :all_operations], 
  default: :disabled
```

- **disabled**: 不使用 cookies
- **when_needed**: 僅在索引和錯誤恢復時使用
- **all_operations**: 所有操作都使用

### 7.2 Pinchflat 的智能重試

```elixir
# 來源：tool/pinchflat/lib/pinchflat/downloading/media_downloader.ex
defp maybe_retry_with_cookies(url, item, output_filepath, override_opts, err) do
  {:error, message, _} = err
  message_contains_cookie_error = String.contains?(to_string(message), recoverable_cookie_errors())

  if Sources.use_cookies?(source, :error_recovery) && message_contains_cookie_error do
    download_with_options(url, item, output_filepath, 
      Keyword.put(override_opts, :force_use_cookies, true))
  else
    err
  end
end
```

---

## 八、常見問題

### Q1: Firefox 需要一直開著嗎？
不需要。`--cookies-from-browser` 是讀取 Firefox 的 cookies 數據庫文件，不需要瀏覽器運行。

### Q2: Chrome 可以嗎？
可以，但 Windows 上 Chrome 運行時會鎖定 cookies 數據庫。建議用 Firefox。

### Q3: PO Token 插件需要 Node.js？
是的，bgutil-ytdlp-pot-provider 需要 Node.js 來執行 JavaScript。

### Q4: 會不會被封號？
- 使用 cookies 下載自己有權限的內容是安全的
- 建議配合速率控制（已在 rate_control 配置）
- PO Token 方案不需要登入，更安全

---

## 九、參考資源

- [yt-dlp FAQ - Cookies](https://github.com/yt-dlp/yt-dlp/wiki/FAQ#how-do-i-pass-cookies-to-yt-dlp)
- [yt-dlp PO Token Guide](https://github.com/yt-dlp/yt-dlp/wiki/PO-Token-Guide)
- [bgutil-ytdlp-pot-provider](https://github.com/Brainicism/bgutil-ytdlp-pot-provider)
- [Pinchflat Source Code](https://github.com/kieraneglin/pinchflat)

# YTAUTO_V2 Cookies 優化研究文檔

> 整理日期：2025-11-30
> 目的：解決 YouTube 下載時的認證問題（"Sign in to confirm you're not a bot"）

---

## 一、問題背景

YouTube 近期加強了反爬蟲機制，常見錯誤：
- `Sign in to confirm you're not a bot`
- `HTTP Error 429` (Too Many Requests)
- `HTTP Error 403` (Forbidden)
- `This video is age-restricted`

---

## 二、開源工具研究

### 2.1 研究的工具

| 工具 | 語言 | Cookies 策略 | 特點 |
|------|------|-------------|------|
| **pinchflat** | Elixir | 三級模式 | 智能切換，錯誤時自動重試 |
| **ytptube** | Python | 每任務獨立 cookies | 支援 API 傳入 cookies 字串 |
| **metube** | Python | 全局配置 | 簡單但不靈活 |
| **tubearchivist** | Python | 簡單 cookies | 基本功能 |

### 2.2 Pinchflat 的三級模式（值得借鑒）

```elixir
# 來源：tool/pinchflat/lib/pinchflat/sources/source.ex
field :cookie_behaviour, Ecto.Enum, 
  values: [:disabled, :when_needed, :all_operations], 
  default: :disabled
```

- **disabled**: 不使用 cookies（預設）
- **when_needed**: 僅在索引和錯誤恢復時使用
- **all_operations**: 所有操作都使用

**智能重試邏輯：**
```elixir
# 來源：tool/pinchflat/lib/pinchflat/downloading/media_downloader.ex
defp maybe_retry_with_cookies(url, item_with_preloads, output_filepath, override_opts, err) do
  {:error, message, _} = err
  source = item_with_preloads.source
  message_contains_cookie_error = String.contains?(to_string(message), recoverable_cookie_errors())

  if Sources.use_cookies?(source, :error_recovery) && message_contains_cookie_error do
    download_with_options(
      url,
      item_with_preloads,
      output_filepath,
      Keyword.put(override_opts, :force_use_cookies, true)
    )
  else
    err
  end
end
```

### 2.3 Pinchflat 的 Cookies 文件處理

```elixir
# 來源：tool/pinchflat/lib/pinchflat/yt_dlp/command_runner.ex
defp add_cookie_file do
  base_dir = Application.get_env(:pinchflat, :extras_directory)
  filename_options_map = %{cookies: "cookies.txt"}

  Enum.reduce(filename_options_map, [], fn {opt_name, filename}, acc ->
    filepath = Path.join(base_dir, filename)

    if FSUtils.exists_and_nonempty?(filepath) do
      [{opt_name, filepath} | acc]
    else
      acc
    end
  end)
end
```

---

## 三、yt-dlp 官方 Cookies 方式

### 3.1 方式一：從瀏覽器自動提取（推薦）

```bash
# 直接從瀏覽器讀取，每次都是最新的！
yt-dlp --cookies-from-browser chrome "URL"
yt-dlp --cookies-from-browser firefox "URL"
yt-dlp --cookies-from-browser edge "URL"

# 指定 profile
yt-dlp --cookies-from-browser "chrome:Default" "URL"
yt-dlp --cookies-from-browser "firefox:default-release" "URL"
```

**Python API：**
```python
ydl_opts = {
    'cookiesfrombrowser': ('chrome',),  # 或 'firefox', 'edge'
}

# 指定 profile
ydl_opts = {
    'cookiesfrombrowser': ('firefox', 'default'),
}
```

**優點：**
- ✅ 完全自動，不需要手動導出
- ✅ 只要瀏覽器保持登入，cookies 永遠有效

**缺點：**
- ⚠️ Chrome 運行時可能鎖定數據庫（Windows 問題）
- ⚠️ 需要本機有瀏覽器

### 3.2 方式二：Cookies 文件

```bash
yt-dlp --cookies /path/to/cookies.txt "URL"
```

**Netscape 格式範例：**
```
# Netscape HTTP Cookie File
.youtube.com	TRUE	/	TRUE	0	VISITOR_INFO1_LIVE	xxxxx
.youtube.com	TRUE	/	TRUE	0	LOGIN_INFO	xxxxx
.youtube.com	TRUE	/	TRUE	0	SID	xxxxx
```

**獲取方式：**
1. 瀏覽器擴展：「Get cookies.txt LOCALLY」
2. yt-dlp 導出：`yt-dlp --cookies-from-browser chrome --cookies cookies.txt "URL"`

### 3.3 方式三：Browser Impersonation

```bash
# 需要安裝 curl-cffi
pip install yt-dlp[curl-cffi]

yt-dlp --impersonate chrome "URL"
yt-dlp --impersonate chrome-120 "URL"  # 指定版本
```

**Python API：**
```python
ydl_opts = {
    'impersonate': 'chrome',
}
```

---

## 四、自動化方案（不需要手動更新）

### 4.1 方案比較

| 方案 | 自動程度 | 複雜度 | 需要登入 | 推薦度 |
|------|---------|--------|---------|--------|
| `--cookies-from-browser` | ⭐⭐⭐⭐⭐ | 簡單 | 是 | ✅ 最推薦 |
| PO Token Plugin | ⭐⭐⭐⭐⭐ | 中等 | 否 | ✅ 推薦 |
| Browser Impersonation | ⭐⭐⭐⭐ | 簡單 | 否 | ✅ 備選 |
| 手動 cookies.txt | ⭐⭐ | 簡單 | 是 | ❌ 不推薦 |

### 4.2 PO Token Plugin（最強大的自動化方案）

**原理：** 使用 Botguard 庫自動生成 Proof-of-Origin Token，完全繞過 bot 檢測！

**安裝：**
```bash
# 安裝 PO Token 框架
pip install yt-dlp-get-pot

# 安裝 Botguard Provider
pip install bgutil-ytdlp-pot-provider
```

**使用：**
```bash
# 安裝後自動生效，不需要額外參數！
yt-dlp "https://www.youtube.com/watch?v=xxx"
```

**Docker 部署（服務器推薦）：**
```yaml
services:
  pot-server:
    image: brainicism/bgutil-ytdlp-pot-provider
    ports:
      - "8080:8080"
```

**優點：**
- ✅ 完全自動，不需要任何 cookies
- ✅ 繞過 "Sign in to confirm you're not a bot"
- ✅ 不需要登入帳號
- ✅ 適合服務器部署

### 4.3 Chrome 鎖定問題解決

Windows 上 Chrome 運行時會鎖定 cookies 數據庫，解決方案：

```bash
# 方案 A：使用 Firefox（不鎖定）
--cookies-from-browser firefox

# 方案 B：安裝解鎖插件
# https://github.com/AustinBrunkworst/yt-dlp-ChromeCookieUnlock

# 方案 C：啟動 Chrome 時禁用鎖定
chrome --disable-features=LockProfileCookieDatabase
```

---

## 五、YTAUTO_V2 建議配置

### 5.1 config.yaml 新增配置

```yaml
# ========== Cookies 配置 ==========
cookies:
  # 啟用模式：disabled | when_needed | all_operations
  mode: "when_needed"
  
  # 自動化策略（按優先順序）
  strategies:
    # 1. PO Token（完全自動，推薦）
    - type: "po_token"
      enabled: true
      
    # 2. 從瀏覽器讀取
    - type: "browser"
      enabled: true
      browser: "firefox"  # firefox 不會鎖定
      
    # 3. Browser Impersonation
    - type: "impersonate"
      enabled: true
      target: "chrome"
      
    # 4. Cookies 文件（備用）
    - type: "file"
      enabled: false
      path: "./config/cookies.txt"
  
  # 錯誤自動重試
  error_recovery:
    enabled: true
    trigger_errors:
      - "Sign in to confirm you're not a bot"
      - "HTTP Error 403"
      - "HTTP Error 429"
      - "age-restricted"
      - "login required"
```

### 5.2 ytdlp_wrapper.py 修改建議

```python
def _build_command(self, task: Dict[str, Any]) -> list:
    # ... 現有代碼 ...
    
    # ========== Cookies 支援 ==========
    cookies_config = self.config.get('cookies', {})
    
    if cookies_config.get('mode') != 'disabled':
        for strategy in cookies_config.get('strategies', []):
            if not strategy.get('enabled', True):
                continue
                
            strategy_type = strategy.get('type')
            
            if strategy_type == 'browser':
                browser = strategy.get('browser', 'firefox')
                cmd.extend(['--cookies-from-browser', browser])
                break
                
            elif strategy_type == 'impersonate':
                target = strategy.get('target', 'chrome')
                cmd.extend(['--impersonate', target])
                break
                
            elif strategy_type == 'file':
                path = strategy.get('path')
                if path and Path(path).exists():
                    cmd.extend(['--cookies', path])
                    break
    
    # ... 其餘代碼 ...
```

---

## 六、快速開始指南

### 6.1 最簡單方案（推薦）

```bash
# 1. 安裝 PO Token 插件
pip install yt-dlp-get-pot bgutil-ytdlp-pot-provider

# 2. 直接使用，完全自動！
yt-dlp "URL"
```

### 6.2 使用瀏覽器 Cookies

```bash
# 確保 Firefox 已登入 YouTube
yt-dlp --cookies-from-browser firefox "URL"
```

### 6.3 測試 Cookies 是否有效

```bash
# 測試年齡限制影片
yt-dlp --cookies-from-browser firefox -F "https://www.youtube.com/watch?v=AGE_RESTRICTED_VIDEO"

# 測試私人影片（需要有權限）
yt-dlp --cookies-from-browser firefox -F "https://www.youtube.com/watch?v=PRIVATE_VIDEO"
```

---

## 七、常見問題

### Q1: Cookies 多久過期？
YouTube cookies 通常 1-2 週過期，但使用 `--cookies-from-browser` 會自動讀取最新的。

### Q2: 需要登入哪個帳號？
任何 YouTube 帳號都可以，不需要 Premium。

### Q3: 會不會被封號？
- 使用 cookies 下載自己有權限的內容是安全的
- 建議配合速率控制，避免過於頻繁的請求
- PO Token 方案不需要登入，更安全

### Q4: 服務器沒有瀏覽器怎麼辦？
使用 PO Token Plugin 或 Browser Impersonation，不需要瀏覽器。

---

## 八、參考資源

- [yt-dlp FAQ - Cookies](https://github.com/yt-dlp/yt-dlp/wiki/FAQ#how-do-i-pass-cookies-to-yt-dlp)
- [yt-dlp PO Token Guide](https://github.com/yt-dlp/yt-dlp/wiki/PO-Token-Guide)
- [bgutil-ytdlp-pot-provider](https://github.com/Brainicism/bgutil-ytdlp-pot-provider)
- [YouTube Authentication - DeepWiki](https://deepwiki.com/yt-dlp/yt-dlp-wiki/3.2-youtube-authentication)

---

## 九、待辦事項

- [ ] 實現 CookiesManager 類
- [ ] 整合到 ytdlp_wrapper.py
- [ ] 測試 PO Token Plugin
- [ ] 測試 `--cookies-from-browser firefox`
- [ ] 更新 config.yaml

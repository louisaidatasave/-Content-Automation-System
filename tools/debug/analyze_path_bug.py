"""
深度分析 yt-dlp --paths 路徑 Bug

目的：理解 yt-dlp 的 --paths 參數行為，找出 Bug 根因
"""
from pathlib import Path

print("=" * 80)
print("yt-dlp --paths 參數行為分析")
print("=" * 80)

# ========== 1. 模擬當前代碼邏輯 ==========
print("\n【1. 當前代碼邏輯模擬】")

# 配置值
config_output_path = './downloads'  # config.yaml 中的設定

# YtdlpWrapper._build_command() 中的邏輯
downloads_root = Path(config_output_path)  # = Path('./downloads')
category = "科技"
output_path = downloads_root / category     # = Path('./downloads/科技')

# 路徑設定
temp_dir = downloads_root / '.temp'         # = Path('./downloads/.temp')

print(f"downloads_root = {downloads_root}")
print(f"category = {category}")
print(f"output_path = {output_path}")
print(f"temp_dir = {temp_dir}")

# 構建的命令
print("\n構建的 yt-dlp 命令參數:")
print(f"  --paths home:{downloads_root}")
print(f"  --paths temp:{temp_dir}")

relative_output = output_path.relative_to(downloads_root)  # = '科技'
outtmpl = '%(channel)s/Videos/%(title)s [%(id)s].%(ext)s'
print(f"  --output {relative_output / outtmpl}")

# ========== 2. yt-dlp 的路徑解析邏輯 ==========
print("\n" + "=" * 80)
print("【2. yt-dlp 的路徑解析邏輯】")
print("=" * 80)

print("""
根據 yt-dlp 官方文檔和源碼：

--paths [TYPES:]PATH
  - home: 最終檔案的存放位置（預設）
  - temp: 暫存檔案的存放位置

關鍵行為：
1. 如果 temp 路徑是「相對路徑」，它會相對於「home」路徑
2. 如果 temp 路徑是「絕對路徑」，它會直接使用該路徑

範例：
  --paths home:/data/downloads
  --paths temp:.temp
  
  → temp 實際路徑 = /data/downloads/.temp ✓

  --paths home:/data/downloads
  --paths temp:/data/downloads/.temp
  
  → temp 實際路徑 = /data/downloads/.temp ✓ (絕對路徑直接使用)
""")

# ========== 3. Bug 分析 ==========
print("\n" + "=" * 80)
print("【3. Bug 分析】")
print("=" * 80)

print("""
當前代碼：
  downloads_root = Path('./downloads')
  temp_dir = downloads_root / '.temp'  # = './downloads/.temp'
  
  cmd.extend(['--paths', f'home:{downloads_root}'])  # home:./downloads
  cmd.extend(['--paths', f'temp:{temp_dir}'])        # temp:./downloads/.temp

問題：
  - temp_dir = './downloads/.temp' 是「相對路徑」
  - yt-dlp 會將它解析為相對於 home 的路徑
  - 實際 temp 路徑 = home + temp = ./downloads + ./downloads/.temp
  - 結果 = ./downloads/downloads/.temp ❌ 路徑重複！
""")

# ========== 4. 驗證假設 ==========
print("\n" + "=" * 80)
print("【4. 驗證假設】")
print("=" * 80)

# 模擬 yt-dlp 的路徑解析
home_path = Path('./downloads')
temp_path_current = Path('./downloads/.temp')  # 當前代碼傳入的值

# yt-dlp 的解析邏輯（簡化版）
def simulate_ytdlp_path_resolution(home, temp):
    """模擬 yt-dlp 的路徑解析"""
    if temp.is_absolute():
        return temp
    else:
        # 相對路徑會相對於 home
        return home / temp

resolved_temp = simulate_ytdlp_path_resolution(home_path, temp_path_current)
print(f"home 路徑: {home_path}")
print(f"傳入的 temp 路徑: {temp_path_current}")
print(f"yt-dlp 解析後的 temp 路徑: {resolved_temp}")
print(f"路徑是否重複: {'是 ❌' if 'downloads/downloads' in str(resolved_temp) or 'downloads\\downloads' in str(resolved_temp) else '否 ✓'}")

# ========== 5. 正確的做法 ==========
print("\n" + "=" * 80)
print("【5. 正確的做法】")
print("=" * 80)

print("""
方案 A：使用相對路徑（推薦）
  cmd.extend(['--paths', f'home:{downloads_root}'])
  cmd.extend(['--paths', 'temp:.temp'])  # 只傳 '.temp'，不含 downloads_root
  
  → yt-dlp 解析: home + .temp = ./downloads/.temp ✓

方案 B：使用絕對路徑
  temp_dir = downloads_root.resolve() / '.temp'  # 轉為絕對路徑
  cmd.extend(['--paths', f'home:{downloads_root.resolve()}'])
  cmd.extend(['--paths', f'temp:{temp_dir}'])
  
  → yt-dlp 直接使用絕對路徑 ✓

方案 C：不設定 temp 路徑
  # 讓 yt-dlp 使用預設的 temp 路徑（與 home 相同）
  cmd.extend(['--paths', f'home:{downloads_root}'])
  # 不設定 temp
  
  → 暫存檔案會在 home 路徑下 ✓
""")

# ========== 6. 實際錯誤路徑驗證 ==========
print("\n" + "=" * 80)
print("【6. 實際錯誤路徑驗證】")
print("=" * 80)

# 從日誌中提取的實際錯誤路徑
error_paths = [
    "downloads\\downloads\\.temp\\科技\\Professor Ming's Strategic Insights 韜略天下\\Videos\\...",
    "downloads\\downloads\\.temp\\財經投資\\國民大會\\Videos\\...",
    "downloads\\downloads\\.temp\\科技\\腦洞大開\\Videos\\...",
]

print("日誌中的錯誤路徑:")
for p in error_paths:
    print(f"  {p}")
    # 分析路徑結構
    parts = p.split('\\')
    print(f"    → 路徑結構: {' / '.join(parts[:5])}...")
    if parts[0] == 'downloads' and parts[1] == 'downloads':
        print(f"    → 確認：路徑重複 (downloads 出現兩次)")

# ========== 7. 結論 ==========
print("\n" + "=" * 80)
print("【7. 結論】")
print("=" * 80)

print("""
Bug 根因：
  YtdlpWrapper._build_command() 中的這行代碼：
  
    temp_dir = downloads_root / '.temp'
    cmd.extend(['--paths', f'temp:{temp_dir}'])
  
  傳入了 './downloads/.temp' 作為 temp 路徑，
  但 yt-dlp 將它視為相對路徑，再次加上 home 路徑，
  導致最終路徑變成 './downloads/downloads/.temp'

影響：
  1. 暫存檔案寫入錯誤的目錄
  2. 某些情況下目錄不存在，導致 [Errno 2] 錯誤
  3. 檔案重命名時路徑不匹配，導致 [WinError 5] 錯誤

修正方向：
  將 temp 路徑改為相對路徑 '.temp'，而非 './downloads/.temp'
""")

print("=" * 80)
print("分析完成")
print("=" * 80)

"""
YTAUTO V2 - 主程式入口
這是系統啟動的 Wrapper，實際邏輯在 src/main.py
"""

import sys
from pathlib import Path

# 添加 src 到 Python 路徑
sys.path.insert(0, str(Path(__file__).parent / "src"))

from src.main import main

if __name__ == "__main__":
    main()

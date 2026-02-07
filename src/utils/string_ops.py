"""字串處理工具"""
import re

def clean_filename(filename: str) -> str:
    """清理檔名中的非法字元"""
    return re.sub(r'[<>:"/\\|?*]', '_', filename)

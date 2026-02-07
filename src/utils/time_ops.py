"""時間處理工具"""
from datetime import datetime

def format_timestamp(ts: float) -> str:
    """格式化時間戳"""
    return datetime.fromtimestamp(ts).strftime('%Y-%m-%d %H:%M:%S')

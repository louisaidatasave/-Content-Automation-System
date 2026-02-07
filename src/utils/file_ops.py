"""文件操作工具"""
import shutil
from pathlib import Path

def atomic_move(src: Path, dst: Path) -> None:
    """原子性移動文件"""
    shutil.move(str(src), str(dst))

#!/usr/bin/env python3
"""
[SPEC] Log English Verification Script
Detects Chinese characters in logger statements across the codebase.
"""

import re
import os
from pathlib import Path
from typing import List, Tuple, Dict


# Chinese character Unicode range
CHINESE_PATTERN = re.compile(r'[\u4e00-\u9fff]')

# Logger call pattern
LOGGER_PATTERN = re.compile(r'logger\.(info|error|warning|debug|critical)\s*\(')


def find_chinese_in_logs(file_path: Path) -> List[Tuple[int, str]]:
    """
    Find Chinese characters in logger statements.
    
    Args:
        file_path: Path to the Python file
        
    Returns:
        List of (line_number, line_content) tuples with Chinese characters
    """
    issues = []
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            lines = f.readlines()
            
        for line_num, line in enumerate(lines, 1):
            if LOGGER_PATTERN.search(line):
                if CHINESE_PATTERN.search(line):
                    issues.append((line_num, line.strip()))
    except Exception as e:
        print(f"Error reading {file_path}: {e}")
    
    return issues


def scan_directory(base_path: Path, target_dirs: List[str]) -> Dict[str, List[Tuple[int, str]]]:
    """
    Scan directories for Chinese characters in log statements.
    
    Args:
        base_path: Base path of the project
        target_dirs: List of directories to scan
        
    Returns:
        Dictionary mapping file paths to list of issues
    """
    results = {}
    
    for target_dir in target_dirs:
        dir_path = base_path / target_dir
        if not dir_path.exists():
            print(f"Warning: Directory not found: {dir_path}")
            continue
            
        for py_file in dir_path.rglob('*.py'):
            issues = find_chinese_in_logs(py_file)
            if issues:
                rel_path = str(py_file.relative_to(base_path))
                results[rel_path] = issues
    
    return results


def print_report(results: Dict[str, List[Tuple[int, str]]]) -> int:
    """
    Print scan report.
    
    Args:
        results: Scan results
        
    Returns:
        Total number of issues found
    """
    total_issues = 0
    
    print("\n" + "=" * 60)
    print("Log English Verification Report")
    print("=" * 60)
    
    if not results:
        print("\n✓ No Chinese characters found in log statements!")
        return 0
    
    for file_path, issues in sorted(results.items()):
        print(f"\n📄 {file_path} ({len(issues)} issues)")
        print("-" * 40)
        for line_num, line in issues:
            print(f"  Line {line_num}: {line[:80]}{'...' if len(line) > 80 else ''}")
        total_issues += len(issues)
    
    print("\n" + "=" * 60)
    print(f"Summary: {total_issues} Chinese log messages in {len(results)} files")
    print("=" * 60)
    
    return total_issues


def main():
    """Main entry point."""
    # Get project root (assuming script is in scripts/)
    script_path = Path(__file__).resolve()
    project_root = script_path.parent.parent
    
    # Target directories
    target_dirs = [
        'src/core',
        'src/modules/subscription',
        'src/network',
        'src'  # For main.py
    ]
    
    print(f"Scanning project: {project_root}")
    print(f"Target directories: {target_dirs}")
    
    results = scan_directory(project_root, target_dirs)
    total = print_report(results)
    
    return 0 if total == 0 else 1


if __name__ == '__main__':
    exit(main())

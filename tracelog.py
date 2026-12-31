"""Ghi trace ra màn hình và (tùy chọn) ra file, an toàn khi nhiều thread cùng ghi."""
import sys
import threading
import time

_lock = threading.Lock()
_file = None

if hasattr(sys.stdout, "reconfigure"):          # console Windows mặc định không phải UTF-8
    sys.stdout.reconfigure(encoding="utf-8")


def open_file(path):
    global _file
    _file = open(path, "w", encoding="utf-8")


def _emit(text):
    with _lock:
        print(text, flush=True)
        if _file:
            _file.write(text + "\n")
            _file.flush()


def log(who, text):
    _emit(f"{time.strftime('%H:%M:%S')} [{who}] {text}")


def title(text):
    _emit(f"\n=== {text} ===")

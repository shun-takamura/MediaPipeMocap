"""PyInstaller で --onedir 形式の配布物を作るビルドスクリプト。

使い方:
    pip install pyinstaller
    python build_exe.py

dist/MediaPipeMocap/ にフォルダ一式が生成される。
mediapipe はネイティブライブラリ・内部データを含むため --collect-all で丸ごと
同梱する（デフォルトのフック任せだと一部リソースが欠落することがある）。
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

APP_DIR = Path(__file__).parent

args = [
    sys.executable, "-m", "PyInstaller",
    "--name", "MediaPipeMocap",
    "--onedir",
    "--windowed",
    "--noconfirm",
    "--collect-all", "mediapipe",
    "--collect-all", "cv2",
    str(APP_DIR / "main.py"),
]

print("Running:", " ".join(args))
subprocess.run(args, cwd=APP_DIR, check=True)

# models/ ディレクトリを配布物に同梱（空でも .gitkeep 相当のフォルダとして
# 用意しておき、初回起動時にそこへモデルを自動ダウンロードさせる）
dist_models = APP_DIR / "dist" / "MediaPipeMocap" / "models"
dist_models.mkdir(parents=True, exist_ok=True)

# README/LICENSE も同梱
for name in ("README.md", "LICENSE"):
    src = APP_DIR / name
    if src.exists():
        shutil.copy(src, APP_DIR / "dist" / "MediaPipeMocap" / name)

print("\nDone. Output: dist/MediaPipeMocap/")

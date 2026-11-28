#!/usr/bin/env python3
"""SessionStart フック：起動時に _tools/status.py の 5 行を出す。標準ライブラリのみ（Python 3.9）。

標準出力は Claude の文脈に入る。どんな失敗でも終了コード 0（セッションを止めない）。
.claude/hooks/config.json の session_status が off なら、何も出さない。
プロジェクトのフォルダ：環境変数 CLAUDE_PROJECT_DIR、なければ入力 JSON の cwd、なければこのファイルの 2 つ上のフォルダ。
"""
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def session_status_on():
    try:
        cfg = json.loads((HERE / "config.json").read_text(encoding="utf-8"))
        return str(cfg.get("session_status", "on")).strip().lower() != "off"
    except Exception:
        return True  # 設定が読めなければ既定の on


def project_dir():
    """CLAUDE_PROJECT_DIR、入力の cwd の順で、_tools/status.py のあるフォルダ。なければこのファイルの 2 つ上。"""
    cwd = None
    try:
        data = json.loads(sys.stdin.read())
        cwd = data.get("cwd") if isinstance(data, dict) else None
    except Exception:
        pass
    for cand in (os.environ.get("CLAUDE_PROJECT_DIR"), cwd):
        if isinstance(cand, str) and cand and (Path(cand) / "_tools" / "status.py").exists():
            return Path(cand)
    return HERE.parent.parent


def main():
    if not session_status_on():
        return
    root = project_dir()
    out = "（起動時の点検）\n"
    try:
        r = subprocess.run([sys.executable, str(root / "_tools" / "status.py"), "--root", str(root)],
                           capture_output=True, timeout=15)
        text = r.stdout.decode("utf-8", "replace").strip()
        out += (text or "点検を実行できませんでした（_tools/status.py の出力が空）") + "\n"
    except Exception:
        out += "点検を実行できませんでした（_tools/status.py が動かない）\n"
    sys.stdout.buffer.write(out.encode("utf-8"))
    sys.stdout.buffer.flush()


if __name__ == "__main__":
    try:
        main()
    except BaseException:
        pass
    sys.exit(0)

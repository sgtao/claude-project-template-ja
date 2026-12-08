#!/usr/bin/env python3
"""外から入れるスキル（find-skills）の有無の判定と、入れる手順。標準ライブラリのみ（Python 3.9）。

find-skills はテンプレートに同梱せず、skills-lock.json に記録して `npx skills install` で戻す。
setup.py・doctor.py・.claude/hooks/session_start.py が使う。このファイルは単独では実行しない。
"""
import json
import os
import shutil
import subprocess
from pathlib import Path

NAME = "find-skills"
LOCK = "skills-lock.json"
CLI_VERSION = "1.10.1"  # 使う skills の版。上げるときは、skills-lock.json の commit・computedHash も見直す
INSTALL_ARGS = ["--yes", f"skills@{CLI_VERSION}", "install", "--frozen-lockfile", "-a", "claude-code"]


def install_command():
    """利用者に見せるコマンド（利用状況の送信を止める）。"""
    return "DISABLE_TELEMETRY=1 npx " + " ".join(INSTALL_ARGS)


def locked(root):
    """skills-lock.json に find-skills の記録があるか。外したプロジェクトには知らせない。"""
    try:
        return NAME in json.loads((Path(root) / LOCK).read_text(encoding="utf-8")).get("skills", {})
    except (OSError, ValueError, AttributeError, TypeError):
        return False


def installed(root, name=NAME):
    """プロジェクトか利用者のフォルダに入っているか（プラグインで入れたものは分からない）。"""
    bases = [Path(root) / ".claude", Path(root) / ".agents", Path.home() / ".claude"]
    return any((b / "skills" / name / "SKILL.md").is_file() for b in bases)


def missing(root):
    return locked(root) and not installed(root)


def notice(root):
    """入っていなければ 1 行の知らせ。入っていれば None。"""
    if not missing(root):
        return None
    return f"{NAME} が入っていません（スキルを探すスキル）。承認してから入れる：{install_command()}"


def offer_install(root, ask=None):
    """端末のセットアップの最後の問い。はい（Enter を含む）なら入れる。失敗しても止めない。"""
    if not missing(root):
        return
    ask = ask or input
    later = f"後で入れるときは、このフォルダで実行します：{install_command()}"
    try:
        answer = ask(f"\n{NAME}（スキルを探すスキル）を入れますか？ ネットから取得して実行します [Y/n] ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        print(f"\n{NAME} は入れませんでした。{later}")
        return
    if answer not in ("", "y", "yes", "はい"):
        print(f"{NAME} は入れませんでした。{later}")
        return
    npx = shutil.which("npx")
    if not npx:
        print(f"npx がないので入れられません（Node.js 22.20 以上が要ります）。{later}")
        return
    try:
        code = subprocess.run([npx, *INSTALL_ARGS], cwd=str(root), env={**os.environ, "DISABLE_TELEMETRY": "1"},
                              timeout=300).returncode
    except (OSError, subprocess.SubprocessError):
        code = -1
    if code != 0 or not installed(root):
        if code != 0:
            print(f"{NAME} の取得に失敗しました（終了コード {code}）。{later}")
        else:
            print(f"{NAME} が見つかりません。失敗した可能性があります。{later}")
    else:
        print(f"{NAME} を入れました。")

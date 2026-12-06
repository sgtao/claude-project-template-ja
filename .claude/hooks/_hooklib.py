"""フックの共通部品。標準ライブラリだけで、Python 3.9 でも動く。失敗しても例外を外に出さない。"""
import json
import os
import re
import sys
import time
from pathlib import Path

SPEC_FILES = ("SPEC.md", "BRIEF.md", "PLAYBOOK.md")
CONV_NAME = re.compile(r"^\d{4}-\d{2}_.+\.md$")
PENDING_MAX_AGE = 24 * 3600  # 1 日より古い控えは消す


def read_input():
    try:
        return json.loads(sys.stdin.read() or "{}")
    except ValueError:
        return {}


def project_root(data):
    """プロジェクトのフォルダ。CLAUDE_PROJECT_DIR、入力の cwd、このファイルの場所の順に探す。"""
    for cand in (os.environ.get("CLAUDE_PROJECT_DIR"), data.get("cwd")):
        if cand and Path(cand, ".claude").is_dir():
            return Path(cand)
    return Path(__file__).resolve().parents[2]


def _has_spec(root):
    """今の計画のフォルダに仕様のファイルがあるか（plans.py を使う）。失敗したら直下の SPEC_FILES を見る。"""
    try:
        tools = str(root / "_tools")
        if tools not in sys.path:
            sys.path.insert(0, tools)
        import plans
        d = plans.current_plan_dir(root)
        return d is not None and plans.spec_path(d) is not None
    except Exception:
        return any((root / n).exists() for n in SPEC_FILES)


def is_set_up(root):
    return _has_spec(root) and (root / "02_conversations").is_dir()


def pending_dir(root):
    return root / "02_conversations" / ".pending"


def safe_id(session_id):
    return re.sub(r"[^A-Za-z0-9_-]", "_", session_id or "")[:80]


def config(root):
    try:
        return json.loads((root / ".claude" / "hooks" / "config.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def latest_record_mtime(root):
    """Q&A を 1 つ以上持つ記録ファイルの、いちばん新しい更新時刻。
    conv.py new で作っただけの空のファイルは数えない（まだ質問を記録していないため）。"""
    times = []
    for p in (root / "02_conversations").glob("*.md"):
        try:
            if CONV_NAME.match(p.name) and "\n## Q." in p.read_text(encoding="utf-8", errors="replace"):
                times.append(p.stat().st_mtime)
        except OSError:
            pass
    return max(times, default=0.0)


def clean_old_pending(root, now=None):
    now = now or time.time()
    for p in pending_dir(root).glob("*.json"):
        try:
            if now - json.loads(p.read_text(encoding="utf-8")).get("at", 0) > PENDING_MAX_AGE:
                p.unlink()
        except (OSError, ValueError):
            pass

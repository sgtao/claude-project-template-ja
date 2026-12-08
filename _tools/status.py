#!/usr/bin/env python3
"""今どこまで進んでいるかを 5 行で出す（読むだけ）。標準ライブラリのみで動く（Python 3.9）。

  1 行目 仕様のファイル（SPEC.md・BRIEF.md・PLAYBOOK.md）と、PROGRESS.md の「- 状態」の行
  2 行目 PROGRESS.md の「- 次の一手」の行（「次の一手（…）：」のような括弧つきも拾う）
  3 行目 最新の引き継ぎメモ（handoff.py latest と同じ探し方。なければ「なし」）
  4 行目 待ち（PROGRESS.md の「## 待ち」の表）の件数と、いちばん古い「いつから」
  5 行目 未コミットの件数（外側と、成果物のリポジトリ 03_outputs/.git・03_outputs/<名前>/.git）

セットアップ前（仕様のファイルがない）は 1 行だけ。読み取りに失敗した行には「読めない」と書き、終了コードは常に 0。

使い方:
  python3 _tools/status.py [--root <フォルダ>]   （--root は試し用。既定はこのリポジトリ）
"""
import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common_git as cg  # noqa: E402
import handoff  # noqa: E402  最新のメモの名前の規則（NAME_RE）を使う
import plans  # noqa: E402  今の計画のフォルダ（旧い構成なら root）を探す

DEFAULT_ROOT = Path(__file__).resolve().parent.parent
SPECS = ("SPEC.md", "BRIEF.md", "PLAYBOOK.md")  # doctor.py の CREATED と同じ 3 種
NO_SETUP = "セットアップ前です。/cpt-setup-project から始めてください"
UNREADABLE = "読めない"
MAX_LEN = 200  # 1 行の長さ。超えたら切る（起動時に Claude の文脈へ入るため）
DATE_RE = re.compile(r"(\d{4})\s*[-/.年]\s*(\d{1,2})\s*[-/.月]\s*(\d{1,2})")


def unreadable(why):
    """「読めない」の言い方。理由が「読めない」そのものなら重ねない。"""
    return UNREADABLE if why in (None, UNREADABLE) else f"{UNREADABLE}（{why}）"


def clip(text):
    text = " ".join(text.split())
    return text if len(text) <= MAX_LEN else text[:MAX_LEN - 1] + "…"


def read_progress(root):
    """（今の計画のフォルダの）PROGRESS.md を読む。(本文, None) か (None, 理由)。理由は「なし」か「読めない」。"""
    plan_dir = plans.current_plan_dir(Path(root))
    if plan_dir is None:
        return None, "PROGRESS.md がない"
    p = plan_dir / "PROGRESS.md"
    if not p.is_file():
        return None, "PROGRESS.md がない"
    try:
        text = p.read_text(encoding="utf-8")
    except (OSError, ValueError):
        return None, UNREADABLE
    if "\0" in text:
        return None, UNREADABLE
    return text, None


def find_line(text, key):
    """「- <key>」で始まる最初の行を、先頭の「- 」を外して返す。なければ None。"""
    for line in text.splitlines():
        t = line.strip()
        if t.startswith("-") and t[1:].strip().startswith(key):
            return t[1:].strip()
    return None


def spec_file(root):
    """（今の計画のフォルダの）仕様のファイルの、root からの相対パス（posix）。なければ None。"""
    root = Path(root)
    plan_dir = plans.current_plan_dir(root)
    if plan_dir is None:
        return None
    p = plans.spec_path(plan_dir)
    return p.relative_to(root).as_posix() if p is not None else None


def pending_plan(root):
    """今の計画が承認待ちで、正本が PLAN.md のとき、その root からの相対パス（posix）。それ以外は None。"""
    root = Path(root)
    row = plans.current_row(root)
    if row is None or row["状態"] != "承認待ち":
        return None
    plan_dir = plans.current_plan_dir(root)
    if plan_dir is None:
        return None
    p = plans.plan_doc(plan_dir)
    if p is None or p.name != plans.PLAN_FILE:
        return None
    return p.relative_to(root).as_posix()


def date_key(text):
    """日付として読めれば YYYY-MM-DD にそろえ、読めなければ文字のまま。"""
    m = DATE_RE.search(text)
    return f"{int(m.group(1)):04d}-{int(m.group(2)):02d}-{int(m.group(3)):02d}" if m else text


def wait_rows(text):
    """「## 待ち」の節の表のデータ行（セルのリスト）。表の見出し行・区切り行・空の行は除く。"""
    lines = text.splitlines()
    start = next((i for i, l in enumerate(lines) if re.match(r"^##\s*待ち", l)), None)
    if start is None:
        return []
    tables = [(None, [])]  # (見出しのセル, 行)。区切り行の直前の行が、次の表の見出し
    for l in lines[start + 1:]:
        if re.match(r"^##\s", l):
            break
        t = l.strip()
        if not t.startswith("|"):
            continue
        cells = [c.strip() for c in t.strip("|").split("|")]
        if all(re.fullmatch(r":?-{2,}:?", c) for c in cells):
            rows = tables[-1][1]
            tables.append((rows.pop() if rows else [], []))
        else:
            tables[-1][1].append(cells)
    # 見出しに「内容」がある表を数える（凡例などの別の表を除く）。そういう表がなければ、最初の表
    named = [rows for head, rows in tables if head and "内容" in head]
    first = next((rows for head, rows in tables if head is not None), tables[0][1])
    empty = ("", "—", "-", "--", "なし")
    return [r for rows in (named or [first]) for r in rows if r[0] != "種類" and not all(c in empty for c in r)]


def wait_info(root):
    """(件数, いちばん古い「いつから」か None, 理由か None)。理由があれば読めていない。"""
    text, why = read_progress(root)
    if text is None:
        return 0, None, why
    try:
        rows = wait_rows(text)
    except Exception:  # どんな形でも落とさない
        return 0, None, UNREADABLE
    since = [date_key(r[2]) for r in rows if len(r) > 2 and r[2]]
    return len(rows), (min(since) if since else None), None


def latest_handoff(root):
    d = Path(root) / "06_handoff"
    files = [p for p in d.glob("*.md") if handoff.NAME_RE.match(p.name)] if d.is_dir() else []
    if not files:
        return None
    best = max(files, key=lambda p: (handoff.NAME_RE.match(p.name).group(1, 2), p.stat().st_mtime))
    return best.relative_to(root).as_posix()


def uncommitted(root):
    """(名前, 件数か None) の一覧。None は読めなかった。外側が git でなければ外側の件数は "git なし"。"""
    root = Path(root)
    res = []
    if cg.is_git_root(root):
        res.append(("外側", count(root)))
    else:
        res.append(("外側", "git なし"))
    for d in cg.output_repos(root):
        res.append((cg.rel_posix(root, d), count(d)))
    return res


def count(repo):
    code, out = cg.git(["status", "--porcelain"], repo, timeout=10)
    return len([l for l in out.splitlines() if l.strip()]) if code == 0 else None


def build(root):
    root = Path(root)
    if not root.is_dir():
        return [f"{UNREADABLE}（フォルダがありません: {root}）"]
    spec = spec_file(root)
    pending = None  # 承認待ちの計画の PLAN.md（root からの相対パス）。仕様のファイルがあるときは使わない
    if spec is None:
        pending = pending_plan(root)
        if pending is None:
            return [NO_SETUP]
    text, why = read_progress(root)
    lines = []

    state = nxt = None
    if text is not None:
        state = find_line(text, "状態")
        nxt = find_line(text, "次の一手")
    miss = unreadable(why) if text is None else "見つからない（PROGRESS.md に「- 状態」の行がない）"
    head = f"仕様：承認待ち（{pending}）" if pending else f"仕様：{spec}"
    lines.append(f"{head} ／ " + (clip(state) if state else f"状態：{miss}"))
    lines.append(clip(nxt) if nxt else "次の一手：" + (unreadable(why) if text is None else "見つからない（PROGRESS.md に「- 次の一手」の行がない）"))

    try:
        h = latest_handoff(root)
        lines.append("引き継ぎメモ：" + (h or "なし"))
    except Exception:
        lines.append(f"引き継ぎメモ：{UNREADABLE}")

    n, oldest, why = wait_info(root)
    if why:
        lines.append(f"待ち：{unreadable(why)}")
    else:
        lines.append(f"待ち：{n} 件" + (f"（いちばん古い：{oldest}）" if oldest else ""))

    try:
        parts = [f"{name} {c if isinstance(c, str) else (str(c) + ' 件' if c is not None else UNREADABLE)}"
                 for name, c in uncommitted(root)]
        lines.append("未コミット：" + "／".join(parts))
    except Exception:
        lines.append(f"未コミット：{UNREADABLE}")
    return lines


def main():
    ap = argparse.ArgumentParser(description="今どこまで進んでいるかを 5 行で出す（読むだけ）")
    ap.add_argument("--root", default=str(DEFAULT_ROOT))
    a = ap.parse_args()
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    try:
        lines = build(Path(a.root).resolve())
    except Exception as e:  # 想定外でも落とさない
        lines = [f"{UNREADABLE}（{type(e).__name__}）"]
    print("\n".join(lines))


if __name__ == "__main__":
    main()

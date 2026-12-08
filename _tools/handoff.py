#!/usr/bin/env python3
"""引き継ぎメモの作成と、最新のメモの検索。標準ライブラリのみで動く。

  new <話題> [--date MMDD] : 06_handoff/<MMDD-NN>_<話題>.md を _templates/_HANDOFF.md から作る。
                             NN は同じ日の連番（締めた計画の 04_plans/*/handoff/ と、旧い 04_logs/*/handoff/ のメモも数える。フォルダ名の handoff。cpt-legacy）
  latest                   : 最新のメモのパスを表示する（なければ終了コード 1）
  check [<メモ>]           : 7 節の ```text の枠（次のセッションの最初のメッセージ）に 6 項目があるか点検する。
                             省略すると latest と同じ探し方で最新のメモを見る。欠けや空は項目名を出して終了コード 1
                             6 項目：読む順（やること：より前の空でない行）、やること：、範囲：、確かめ方：、
                             コミットと承認：（コミット：でもよい）、止まる場所：
                             「空でない」は、ラベルと同じ行に値があるか、次のラベルまでに空でない行があること

使い方:
  python3 _tools/handoff.py new v0-0-2-m3
  python3 _tools/handoff.py latest
  python3 _tools/handoff.py check
  python3 _tools/handoff.py check 06_handoff/0101-01_topic.md
"""
import argparse
import datetime
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIR = ROOT / "06_handoff"
NAME_RE = re.compile(r"^(\d{4})-(\d{2})_(.+)\.md$")
SLUG_RE = re.compile(r"^[a-z0-9]+([.\-][a-z0-9]+)*$")


def memos(archive=True):
    files = [p for p in DIR.glob("*.md") if NAME_RE.match(p.name)] if DIR.is_dir() else []
    if archive:
        for base in ("04_plans", "04_logs"):  # cpt-legacy 04_logs は旧い構成。読むだけ
            files += [p for p in (ROOT / base).glob("*/handoff/*.md") if NAME_RE.match(p.name)]  # cpt-legacy 締めた記録のフォルダ名（スキル名ではない）
    return files


def cmd_new(a):
    if not SLUG_RE.match(a.topic):
        sys.exit("話題は英小文字・数字と . - で書いてください。例: v0-0-2-m3")
    date = a.date or datetime.date.today().strftime("%m%d")
    if not re.fullmatch(r"\d{4}", date):
        sys.exit("--date は MMDD（4 桁）で書いてください")
    tpl = ROOT / "_templates" / "_HANDOFF.md"
    if not tpl.exists():
        sys.exit("ひな形がありません: _templates/_HANDOFF.md")
    n = 1 + max([int(m.group(2)) for p in memos() if (m := NAME_RE.match(p.name)).group(1) == date], default=0)
    out = DIR / f"{date}-{n:02d}_{a.topic}.md"
    DIR.mkdir(exist_ok=True)
    out.write_text(tpl.read_text(encoding="utf-8"), encoding="utf-8")
    print(out.relative_to(ROOT).as_posix())


def latest_memo():
    files = memos(archive=False)
    if not files:
        print("引き継ぎメモはありません（06_handoff/ が空。/cpt-handoff で作る）", file=sys.stderr)
        sys.exit(1)
    return max(files, key=lambda p: (NAME_RE.match(p.name).group(1, 2), p.stat().st_mtime))


def cmd_latest(a):
    print(latest_memo().relative_to(ROOT).as_posix())


# 6 項目のラベル。コミットは新旧どちらの書き方も認める
LABELS = [("やること", ("やること：",)), ("範囲", ("範囲：",)), ("確かめ方", ("確かめ方：",)),
          ("コミットと承認", ("コミットと承認：", "コミット：")), ("止まる場所", ("止まる場所：",))]
SEC7_RE = re.compile(r"^##\s*7(?!\d)")
HEAD_RE = re.compile(r"^##\s")
FENCE_RE = re.compile(r"^\s*```")


def message_lines(text):
    """7 節の最初の ``` の枠の中の行。(行のリスト, None) か (None, 理由)。"""
    lines = text.splitlines()
    start = next((i for i, l in enumerate(lines) if SEC7_RE.match(l)), None)
    if start is None:
        return None, "7 節（## 7. 次のセッションの最初のメッセージ）がありません"
    end = next((i for i in range(start + 1, len(lines)) if HEAD_RE.match(lines[i])), len(lines))
    sec = lines[start + 1:end]
    open_i = next((i for i, l in enumerate(sec) if FENCE_RE.match(l)), None)
    if open_i is None:
        return None, "7 節に ```text の枠がありません"
    close_i = next((i for i in range(open_i + 1, len(sec)) if FENCE_RE.match(sec[i])), None)
    if close_i is None:
        return None, "7 節の ```text の枠が閉じていません"
    return sec[open_i + 1:close_i], None


def label_of(line):
    """行頭のラベルなら (項目名, 同じ行の値)。ラベルでなければ None。"""
    t = line.strip()
    for name, forms in LABELS:
        for f in forms:
            if t.startswith(f):
                return name, t[len(f):].strip()
    return None


def check_message(text):
    """問題の一覧（項目名: 理由）を返す。空なら合格。"""
    msg, why = message_lines(text)
    if msg is None:
        return [why]
    marks = [(i, label_of(l)) for i, l in enumerate(msg)]
    marks = [(i, m) for i, m in marks if m]
    problems = []
    first = next((i for i, m in marks if m[0] == "やること"), marks[0][0] if marks else len(msg))
    if not any(l.strip() for l in msg[:first]):
        problems.append("読む順: やること：より前に、読むファイルを順に書いた行がありません")
    found = {}
    for k, (i, (name, val)) in enumerate(marks):
        nxt = marks[k + 1][0] if k + 1 < len(marks) else len(msg)
        found.setdefault(name, bool(val) or any(l.strip() for l in msg[i + 1:nxt]))
    for name, forms in LABELS:
        if name not in found:
            other = f"（{'／'.join(forms[1:])} でもよい）" if len(forms) > 1 else ""
            problems.append(f"{name}: {forms[0]} の行がありません{other}")
        elif not found[name]:
            problems.append(f"{name}: {forms[0]} が空です")
    return problems


def cmd_check(a):
    if a.memo:
        path = Path(a.memo)
        if not path.is_file() and (ROOT / a.memo).is_file():
            path = ROOT / a.memo
    else:
        path = latest_memo()
    if not path.is_file():
        print(f"不合格: メモがありません: {a.memo}", file=sys.stderr)
        sys.exit(1)
    rp = path.resolve()
    shown = rp.relative_to(ROOT).as_posix() if ROOT in rp.parents else str(path)
    problems = check_message(path.read_text(encoding="utf-8"))
    if problems:
        print(f"不合格: {shown}")
        for p in problems:
            print(f"  - {p}")
        sys.exit(1)
    print(f"合格: {shown}（読む順・やること・範囲・確かめ方・コミットと承認・止まる場所）")


def main():
    ap = argparse.ArgumentParser(description="引き継ぎメモ")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("new"); s.add_argument("topic"); s.add_argument("--date"); s.set_defaults(f=cmd_new)
    s = sub.add_parser("latest"); s.set_defaults(f=cmd_latest)
    s = sub.add_parser("check"); s.add_argument("memo", nargs="?"); s.set_defaults(f=cmd_check)
    a = ap.parse_args()
    a.f(a)


if __name__ == "__main__":
    main()

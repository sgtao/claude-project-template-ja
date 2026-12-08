#!/usr/bin/env python3
"""サイクル（版）を締めて、次の版の計画を「承認待ち」で始める。標準ライブラリのみで動く。

1 つのプロジェクトで v0-1-0 → v0-1-1 → … と改修を重ねるときに使う。`/cpt-next-cycle` スキルから呼ぶ。
計画は 04_plans/<YYMMDD>_<テーマ>_v<X>-<Y>-<Z>/ のサブフォルダに置き、状態は 04_plans/README.md の表で決まる
（進行中・承認待ち・締め。表を書き換えるのは plans.py）。

  close          : 今の計画（進行中）を「締め」にする。既定は試し（何も変えずに予定だけ出す）。--apply で実行する。
                   05_evals/cases.csv があれば、その写しを今の計画のフォルダに cases-result.csv として残し、
                   直下の cases.csv の result を「未実行」、evidence を空に戻す（前の版の結果は note に残す。次の版で評価をやり直すため）。
                   会話（02_conversations/）・引き継ぎ（06_handoff/）・評価の実行記録は移さない。
  start          : 次の版のフォルダを「承認待ち」で作り、PLAN.md（_templates/_PLAN.md から）と PROGRESS.md
                   （前の計画のものを写して、現在地を承認待ちに直したもの）を置く。
                   版の既定は、前の版の末尾を 1 つ上げる（v0-1-0 → v0-1-1）。--minor で中、--major で上、--version で指定。
                   テーマの既定は前の計画と同じ（--slug で変える）。
                   承認は `python3 _tools/plans.py approve`（PLAN.md が仕様のファイルになり、「進行中」になる）。
  list           : 計画の一覧（plans.py list と同じ）

使い方:
  python3 _tools/cycle.py close                    # 試し
  python3 _tools/cycle.py close --apply            # 実行
  python3 _tools/cycle.py start [--minor|--major|--version v0-2-0] [--slug <テーマ>] [--summary "<一行の説明>"]
  python3 _tools/plans.py approve                  # 承認の後
"""
import argparse
import csv
import datetime
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import plans  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def roll_cases(root_csv, snap_csv, cycle):
    """締めた後の評価ケース：写し（snap_csv）は締めた時点のまま残し、直下（root_csv）は次の版のために未実行に戻す。"""
    shutil.copy2(root_csv, snap_csv)
    with root_csv.open(encoding="utf-8", newline="") as f:
        rd = csv.DictReader(f)
        cols, rows = rd.fieldnames or [], list(rd)
    if not {"result", "evidence"} <= set(cols):
        return 0
    if "note" not in cols:
        cols = [*cols, "note"]
    nxt = []
    for r in rows:
        old = (r.get("note") or "").strip()
        if (r.get("result") or "").strip() == "未実行" and old.startswith("前の版"):
            nxt.append(r)  # この版で評価していない。前の版への参照をそのまま残す
            continue
        prev = f"前の版 {cycle}: {r.get('result') or '未記入'}"
        if (r.get("evidence") or "").strip():
            prev += "（証拠は cases-result.csv の写しを参照）"
        nxt.append({**r, "result": "未実行", "evidence": "", "note": prev + (f" ｜ {old}" if old else "")})
    with root_csv.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(nxt)
    return len(rows)


def split_folder(folder):
    """'261206_shooting-game_v0-1-0' → ('261206', 'shooting-game', 'v0-1-0')。"""
    date, slug, version = folder.split("_", 2)
    return date, slug, version


def cmd_close(a):
    cur = plans.current_row(ROOT)
    if cur is None:
        sys.exit("今の計画がありません（セットアップ前、または計画がすべて締め）。")
    if cur["状態"] != "進行中":
        sys.exit(f"{cur['フォルダ']} は承認待ちです。締められるのは進行中の計画だけです（承認するなら plans.py approve）。")
    folder = cur["フォルダ"]
    pdir = ROOT / plans.PLANS_DIR / folder
    if not pdir.is_dir():
        sys.exit(f"{plans.PLANS_DIR}/{folder}/ がありません。")
    version = split_folder(folder)[2]
    cases = ROOT / "05_evals" / "cases.csv"
    snap = pdir / "cases-result.csv"
    if cases.is_file() and snap.exists():
        sys.exit(f"{snap.relative_to(ROOT).as_posix()} はすでにあります。")
    print(f"計画 {folder} を締めます（{'実行' if a.apply else '試し。何も変えていません'}）")
    if cases.is_file():
        print(f"  写す  05_evals/cases.csv  →  {snap.relative_to(ROOT).as_posix()}")
        print("  戻す  05_evals/cases.csv（result を「未実行」、evidence を空に。前の版の結果は note に残す）")
    print(f"  締める  {plans.README_REL} の {folder} の状態を「締め」に")
    print("  移さない  02_conversations/・06_handoff/・05_evals/ の実行記録（そのまま直下に残る）")
    if not a.apply:
        print("\n実行するには --apply を付けてください。")
        return
    n = roll_cases(cases, snap, version) if cases.is_file() else 0
    if n:
        print(f"05_evals/cases.csv の {n} 件を「未実行」に戻しました（前の版の結果は note と cases-result.csv にあります）")
    plans.close_plan(ROOT, folder)
    print(f"\n締めました: {plans.PLANS_DIR}/{folder}/")
    print("次の一手: python3 _tools/cycle.py start で、次の版の計画（承認待ち）を作る")


def progress_for_next(prev_text, version, today):
    """前の PROGRESS.md を写し、現在地の「状態」「次の一手」の行を、承認待ちの計画づくりに直す。"""
    text = re.sub(r"^(\s*-\s*)状態.*$", rf"\g<1>状態：{version} の計画づくり（承認待ち。{today}）", prev_text, count=1, flags=re.M)
    text = re.sub(r"^(\s*-\s*)次の一手.*$", r"\g<1>次の一手：PLAN.md を埋めて承認を得る（承認すると PLAN.md が仕様のファイルになる）",
                  text, count=1, flags=re.M)
    return text


def approval_rules(text):
    """仕様のファイルの「承認が必要な操作」の節の中身（コミットの方針を含む）。なければ空。"""
    m = re.search(r"^## (?:\d+\.\s*)?承認が必要な操作[^\n]*\n(.*?)(?=^## |\Z)", text, re.M | re.S)
    return m.group(1).strip() if m else ""


def cmd_start(a):
    if plans.current_row(ROOT) is not None:
        sys.exit("進行中か承認待ちの計画がすでにあります。前の計画を締めてから（cycle.py close --apply）始めてください。")
    prev = plans.latest_row(ROOT)
    if prev is None:
        sys.exit("前の計画がありません（セットアップ前）。python3 _tools/setup.py か /cpt-setup-project を実行してください。")
    tpl = ROOT / "_templates" / "_PLAN.md"
    if not tpl.exists():
        sys.exit("ひな形がありません: _templates/_PLAN.md")
    _, prev_slug, prev_version = split_folder(prev["フォルダ"])
    try:
        version = a.version or plans.next_version(prev_version, "major" if a.major else "minor" if a.minor else "patch")
    except ValueError as e:
        sys.exit(str(e))
    slug = a.slug or prev_slug
    date = a.date or datetime.date.today().strftime("%y%m%d")
    kind = prev["種類"]
    summary = a.summary or f"{version} の計画（承認待ち）"
    try:
        pdir = plans.new_plan(ROOT, slug, date, version, kind, "承認待ち", summary)
    except ValueError as e:
        sys.exit(str(e))
    today = datetime.date.today().isoformat()
    vals = {"CYCLE": version, "DATE": today, "DOC": plans.KIND_DOC[kind], "PREV": f"{plans.PLANS_DIR}/{prev['フォルダ']}/"}
    prev_spec = ROOT / plans.PLANS_DIR / prev["フォルダ"] / plans.KIND_DOC[kind]
    rules = approval_rules(prev_spec.read_text(encoding="utf-8")) if prev_spec.is_file() else ""
    vals["APPROVALS"] = rules or "[要記入: 承認が必要な操作とコミットの方針]"  # 空のまま承認できないようにする
    text = re.sub(r"\{\{([A-Z_]+)\}\}", lambda m: vals.get(m.group(1), f"[要記入: {m.group(1)}]"),
                  tpl.read_text(encoding="utf-8"))
    (pdir / plans.PLAN_FILE).write_text(text, encoding="utf-8")
    prev_progress = ROOT / plans.PLANS_DIR / prev["フォルダ"] / "PROGRESS.md"
    if prev_progress.is_file():
        (pdir / "PROGRESS.md").write_text(progress_for_next(prev_progress.read_text(encoding="utf-8"), version, today), encoding="utf-8")
    print(f"作成しました: {pdir.relative_to(ROOT).as_posix()}/（{plans.PLAN_FILE}"
          + ("・PROGRESS.md" if prev_progress.is_file() else "") + f"。サイクル {version}、状態は承認待ち、前の計画: {vals['PREV']}）")
    print("次の一手: PLAN.md を埋め、要点を示して承認を得る。承認は python3 _tools/plans.py approve")


def cmd_list(a):
    rows = [r for r in plans.read_rows(ROOT) if "_bad" not in r]
    if not rows:
        print("計画はありません（セットアップ前）")
    for r in rows:
        print(f"{r['状態']}　{r['フォルダ']}　{r['種類']}　{r['作成日']}")


def main():
    ap = argparse.ArgumentParser(description="サイクルを締めて、次の版の計画を承認待ちで始める")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("close", help="今の計画（進行中）を締める（既定は試し）")
    s.add_argument("--apply", action="store_true")
    s.set_defaults(f=cmd_close)
    s = sub.add_parser("start", help="次の版の計画を承認待ちで作る")
    g = s.add_mutually_exclusive_group()
    g.add_argument("--version", help="版を指定する（例 v0-2-0）")
    g.add_argument("--minor", action="store_true", help="中の番号を上げる")
    g.add_argument("--major", action="store_true", help="上の番号を上げる")
    s.add_argument("--slug", help="テーマ（既定は前の計画と同じ）")
    s.add_argument("--date", help="YYMMDD（既定は今日）")
    s.add_argument("--summary", help="一行の説明")
    s.set_defaults(f=cmd_start)
    s = sub.add_parser("list", help="計画の一覧")
    s.set_defaults(f=cmd_list)
    a = ap.parse_args()
    a.f(a)


if __name__ == "__main__":
    main()

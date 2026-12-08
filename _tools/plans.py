#!/usr/bin/env python3
"""04_plans/ の計画の一覧を読み書きする。標準ライブラリのみで動く（Python 3.9）。

計画は 04_plans/<YYMMDD>_<テーマ>_v<X>-<Y>-<Z>/ のサブフォルダに置く。
どのフォルダが「今の計画」かは 04_plans/README.md の表の「状態」列で決める。
表を書き換えるのはこのスクリプトだけ（手で直すなら表の形を崩さない）。

  python3 _tools/plans.py new --slug S [--date YYMMDD] [--version v0-1-0] [--kind build]
                              [--status 進行中] [--summary ""] [--root <フォルダ>]
  python3 _tools/plans.py list [--root <フォルダ>]
  python3 _tools/plans.py current [--root <フォルダ>]
  python3 _tools/plans.py close [--folder <フォルダ名>] [--root <フォルダ>]     今の計画（進行中）を「締め」にする
  python3 _tools/plans.py approve [--folder <フォルダ名>] [--root <フォルダ>]   承認待ちの PLAN.md を仕様のファイルにして「進行中」にする

  python3 _tools/plans.py migrate --slug S [--version v0-1-0] [--date YYMMDD] [--root <フォルダ>] [--apply]
                                  旧い構成（直下の仕様・PROGRESS.md・KICKOFF.md と 04_logs/）を 04_plans/ に移す（既定は試し）（cpt-legacy）

  --root は試し用。既定はこのリポジトリ。
"""
import argparse
import datetime
import re
import shutil
import sys
from pathlib import Path

DEFAULT_ROOT = Path(__file__).resolve().parent.parent
PLAN_RE = re.compile(r"^\d{6}_[a-z0-9]+(-[a-z0-9]+)*_v\d+-\d+-\d+$")
STATUSES = ("進行中", "承認待ち", "締め")
ACTIVE = ("進行中", "承認待ち")
KINDS = ("build", "knowledge", "craft")
SPEC_NAMES = ("SPEC.md", "BRIEF.md", "PLAYBOOK.md")
KIND_DOC = {"build": "SPEC.md", "knowledge": "BRIEF.md", "craft": "PLAYBOOK.md"}  # 種類ごとの仕様のファイル
PLAN_FILE = "PLAN.md"  # 承認待ちの計画の本文。承認すると仕様のファイルになる
README_REL = "04_plans/README.md"
PLANS_DIR = "04_plans"
HEADER = ["フォルダ", "種類", "状態", "作成日", "一行の説明"]
SECTION = "## 計画の一覧"
HEADER_LINE = "| " + " | ".join(HEADER) + " |"
SEP_LINE = "|---|---|---|---|---|"
SKELETON = "\n".join([
    "# 04_plans",
    "",
    "版ごとの計画を、このフォルダのサブフォルダに置く。",
    "名前の規則は `YYMMDD_<テーマ>_v<X>-<Y>-<Z>`。テーマは英小文字・数字・ハイフンの 1 語。",
    "状態は 進行中・承認待ち・締め のどれか。進行中か承認待ちの計画は、今の計画としてひとつだけ。種類は build・knowledge・craft。",
    "この表を書き換えるのは `python3 _tools/plans.py` だけ。手で直すなら表の形（5 列）を崩さない。",
    "",
    SECTION,
    "",
    HEADER_LINE,
    SEP_LINE,
]) + "\n"


def _readme(root):
    return Path(root) / README_REL


def _table_row(cells):
    return "| " + " | ".join(cells) + " |"


def _cells(line):
    t = line.strip()
    t = t[1:] if t.startswith("|") else t
    t = t[:-1] if t.endswith("|") else t
    return [c.strip() for c in t.split("|")]


def _is_sep(cells):
    return all(re.fullmatch(r":?-{3,}:?", c) for c in cells)


def _section_span(lines):
    """節の見出しの行番号と、節の終わり（次の ## の行、なければ行数）。なければ (None, None)。"""
    for h, line in enumerate(lines):
        if line.strip() == SECTION:
            for e in range(h + 1, len(lines)):
                if lines[e].strip().startswith("## "):
                    return h, e
            return h, len(lines)
    return None, None


def read_rows(root):
    """「## 計画の一覧」の表のデータ行を辞書のリストで返す。列の数が違う行は {"_bad": 元の行}。"""
    p = _readme(root)
    if not p.is_file():
        return []
    lines = p.read_text(encoding="utf-8").splitlines()
    h, e = _section_span(lines)
    if h is None:
        return []
    rows = []
    for line in lines[h + 1:e]:
        if not line.strip().startswith("|"):
            continue
        cells = _cells(line)
        if cells == HEADER or _is_sep(cells):
            continue
        if len(cells) != 5:
            rows.append({"_bad": line})
        else:
            rows.append(dict(zip(HEADER, cells)))
    return rows


def current_plan_dir(root):
    """今の計画のフォルダ（Path）か、旧い構成なら root 自身。どちらもなければ None。"""
    root = Path(root)
    for r in read_rows(root):
        if "_bad" in r or r["状態"] not in ACTIVE:
            continue
        d = root / PLANS_DIR / r["フォルダ"]
        if d.is_dir():
            return d
        break
    if any((root / n).is_file() for n in SPEC_NAMES):
        return root
    return None


def spec_path(plan_dir):
    """plan_dir の中で SPEC_NAMES のうち最初に存在するファイル。なければ None。"""
    for n in SPEC_NAMES:
        p = Path(plan_dir) / n
        if p.is_file():
            return p
    return None


def add_row(root, folder, kind, status, date, summary):
    """表の最後のデータ行（なければ区切り行）の直後に 1 行足す。README か節がなければ作る。"""
    p = _readme(root)
    text = p.read_text(encoding="utf-8") if p.is_file() else SKELETON
    lines = text.splitlines()
    h, e = _section_span(lines)
    if h is None:
        if lines and lines[-1].strip():
            lines.append("")
        lines += [SECTION, "", HEADER_LINE, SEP_LINE]
        h, e = _section_span(lines)
    table = [i for i in range(h + 1, e) if lines[i].strip().startswith("|")]
    if table:
        at = table[-1] + 1
    else:
        lines[h + 1:h + 1] = ["", HEADER_LINE, SEP_LINE]
        at = h + 4
    created = f"20{date[0:2]}-{date[2:4]}-{date[4:6]}"
    summary = re.sub(r"[\r\n]+", " ", summary.replace("|", "｜"))
    lines.insert(at, _table_row([folder, kind, status, created, summary]))
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")


def new_plan(root, slug, date, version="v0-1-0", kind="build", status="進行中", summary=""):
    """計画のフォルダを作り、表に 1 行足す。作ったフォルダの Path を返す。規則違反は ValueError。"""
    folder = f"{date}_{slug}_{version}"
    if not PLAN_RE.match(folder):
        raise ValueError(
            f"フォルダ名 {folder} が規則に合いません。規則は YYMMDD_<テーマ>_v<X>-<Y>-<Z>"
            "（日付は 6 桁、テーマは英小文字・数字・ハイフンの 1 語、版は v0-1-0 の形）"
        )
    if status not in STATUSES:
        raise ValueError(f"状態は {' / '.join(STATUSES)} のどれかです: {status}")
    if kind not in KINDS:
        raise ValueError(f"種類は {' / '.join(KINDS)} のどれかです: {kind}")
    root = Path(root)
    target = root / PLANS_DIR / folder
    if target.exists():
        raise ValueError(f"{folder} はすでにあります")
    if status in ACTIVE:
        for r in read_rows(root):
            if "_bad" not in r and r["状態"] in ACTIVE:
                raise ValueError(
                    f"進行中・承認待ちの計画がすでにあります: {r['フォルダ']}"
                    "（今の計画は 1 つだけです）"
                )
    target.mkdir(parents=True)
    add_row(root, folder, kind, status, date, summary)
    return target


def current_row(root):
    """今の計画（進行中か承認待ち）の表の行（辞書）。なければ None。"""
    for r in read_rows(root):
        if "_bad" not in r and r["状態"] in ACTIVE:
            return r
    return None


def plan_doc(plan_dir):
    """計画のフォルダの正本：仕様のファイル、なければ承認待ちの PLAN.md。なければ None。"""
    p = spec_path(plan_dir)
    if p is not None:
        return p
    q = Path(plan_dir) / PLAN_FILE
    return q if q.is_file() else None


def latest_row(root):
    """表の最後の行（辞書）。なければ None。"""
    rows = [r for r in read_rows(root) if "_bad" not in r]
    return rows[-1] if rows else None


def next_version(version, part="patch"):
    """v0-1-0 → v0-1-1（patch）、v0-2-0（minor）、v1-0-0（major）。"""
    m = re.fullmatch(r"v(\d+)-(\d+)-(\d+)", version)
    if not m:
        raise ValueError(f"版は v0-1-0 の形で書きます: {version}")
    x, y, z = map(int, m.groups())
    if part == "major":
        x, y, z = x + 1, 0, 0
    elif part == "minor":
        y, z = y + 1, 0
    elif part == "patch":
        z += 1
    else:
        raise ValueError(f"part は patch / minor / major のどれかです: {part}")
    return f"v{x}-{y}-{z}"


def set_status(root, folder, status):
    """表の folder の行の状態を書き換える。行がなければ ValueError。"""
    if status not in STATUSES:
        raise ValueError(f"状態は {' / '.join(STATUSES)} のどれかです: {status}")
    p = _readme(root)
    lines = p.read_text(encoding="utf-8").splitlines() if p.is_file() else []
    h, e = _section_span(lines)
    if h is not None:
        for i in range(h + 1, e):
            if not lines[i].strip().startswith("|"):
                continue
            cells = _cells(lines[i])
            if len(cells) == 5 and cells[0] == folder:
                cells[2] = status
                lines[i] = _table_row(cells)
                p.write_text("\n".join(lines) + "\n", encoding="utf-8")
                return
    raise ValueError(f"{README_REL} の表に {folder} の行がありません")


def close_plan(root, folder=None):
    """今の計画（進行中）を「締め」にし、締めたフォルダ名を返す。承認待ちは締めない。"""
    rows = [r for r in read_rows(root) if "_bad" not in r]
    if folder is None:
        act = [r for r in rows if r["状態"] == "進行中"]
        if not act:
            hint = "（承認待ちの計画は締められません。承認するか、計画を取り下げてください）" if any(r["状態"] == "承認待ち" for r in rows) else ""
            raise ValueError("進行中の計画がありません" + hint)
        folder = act[0]["フォルダ"]
    elif not any(r["フォルダ"] == folder and r["状態"] == "進行中" for r in rows):
        raise ValueError(f"{folder} は進行中の計画ではありません")
    set_status(root, folder, "締め")
    return folder


def approve_plan(root, folder=None):
    """承認待ちの PLAN.md を、同じフォルダの仕様のファイルにして「進行中」にする。仕様のファイルの Path を返す。"""
    root = Path(root)
    rows = [r for r in read_rows(root) if "_bad" not in r]
    pend = [r for r in rows if r["状態"] == "承認待ち" and (folder is None or r["フォルダ"] == folder)]
    if len(pend) != 1:
        raise ValueError("承認待ちの計画がありません" if not pend else f"承認待ちの計画が {len(pend)} つあります。--folder で選んでください")
    row = pend[0]
    running = [r["フォルダ"] for r in rows if r["状態"] == "進行中"]
    if running:
        raise ValueError(f"進行中の計画がすでにあります: {running[0]}（先に plans.py close で締めてください）")
    d = root / PLANS_DIR / row["フォルダ"]
    plan = d / PLAN_FILE
    if not plan.is_file():
        raise ValueError(f"{PLANS_DIR}/{row['フォルダ']}/{PLAN_FILE} がありません")
    existing = spec_path(d)
    if existing is not None:
        raise ValueError(f"{existing.name} がすでにあります（上書きしません）")
    target = d / KIND_DOC[row["種類"]]
    text = plan.read_text(encoding="utf-8")
    unfilled = re.findall(r"\[要記入[^\]]*\]", text)
    if unfilled:
        raise ValueError(f"{PLAN_FILE} に未記入が {len(unfilled)} 箇所あります（例 {unfilled[0]}）。埋めてから承認してください")
    today = datetime.date.today().isoformat()
    text = re.sub(r"^(\|\s*この計画\s*\|[^|]*\|\s*)未承認(\s*\|)", rf"\g<1>承認済み（{today}）\g<2>", text, count=1, flags=re.M)
    target.write_text(text, encoding="utf-8")
    plan.unlink()
    set_status(root, row["フォルダ"], "進行中")
    progress = d / "PROGRESS.md"
    if progress.is_file():  # 現在地が「承認待ち」のままにならないように直す（cycle.py start が書いた行だけ）
        version = row["フォルダ"].split("_", 2)[2]
        t = progress.read_text(encoding="utf-8")
        t = re.sub(r"^(\s*-\s*)状態[^\n]*承認待ち[^\n]*$", rf"\g<1>状態：{version} 進行中（承認済み。{today}）", t, count=1, flags=re.M)
        t = re.sub(r"^(\s*-\s*)次の一手：PLAN\.md を埋めて承認を得る[^\n]*$",
                   rf"\g<1>次の一手：{target.name} の最初のマイルストーンに着手する（/cpt-milestone）", t, count=1, flags=re.M)
        progress.write_text(t, encoding="utf-8")
    return target


LEGACY_ROOT_FILES = ("PROGRESS.md", "KICKOFF.md", "PLAN.md", "MANUAL-CHECK.md")
LEGACY_NAME_RE = re.compile(r"^v?(\d+)[-.](\d+)[-.](\d+)$")
KIND_BY_DOC = {v: k for k, v in KIND_DOC.items()}


def plan_migration(root, slug, version="v0-1-0", date=None):
    """旧い構成を 04_plans/ に移す予定を作る。(動作のリスト, 注意のリスト)。動作は (種類, 元, 先)。
    種類は "計画"（フォルダと表の行を作る）、"移す"（ファイル・フォルダを動かす）。作れないときは ValueError。"""
    root = Path(root)
    date = date or datetime.date.today().strftime("%y%m%d")
    if any(("_bad" in r) or r["状態"] in ACTIVE for r in read_rows(root)):
        raise ValueError("04_plans/README.md の表に、すでに進行中・承認待ちの計画（または崩れた行）があります。移行は旧い構成にだけ使います")
    docs = [n for n in SPEC_NAMES if (root / n).is_file()]
    if len(docs) != 1:
        raise ValueError("直下の仕様のファイル（SPEC.md・BRIEF.md・PLAYBOOK.md）が " +
                         ("ありません" if not docs else f"{len(docs)} 個あります（1 個だけにしてください）") + "。旧い構成ではありません")
    kind = KIND_BY_DOC[docs[0]]
    cur = f"{date}_{slug}_{version}"
    if not PLAN_RE.match(cur):
        raise ValueError(f"フォルダ名 {cur} が規則に合いません（--slug は英小文字・数字・ハイフン、--version は v0-1-0 の形）")
    acts, notes, taken = [], [], {cur}
    logs = root / "04_logs"  # cpt-legacy
    for d in sorted(p for p in logs.iterdir() if p.is_dir()) if logs.is_dir() else []:
        m = LEGACY_NAME_RE.match(d.name)
        if d.name.startswith("pre-setup-"):
            acts.append(("移す", d, root / PLANS_DIR / cur / d.name))
            continue
        if not m:
            notes.append(f"04_logs/{d.name}/ は版の名前（v0-0-1 の形）ではないので移しません（必要なら手で 04_plans/ に移す）")  # cpt-legacy
            continue
        name = "v{}-{}-{}".format(*m.groups())
        rd = d / "README.md"
        dm = re.search(r"締めた日：(\d{4})-(\d{2})-(\d{2})", rd.read_text(encoding="utf-8")) if rd.is_file() else None
        cdate = f"{dm.group(1)[2:]}{dm.group(2)}{dm.group(3)}" if dm else date
        folder = f"{cdate}_{slug}_{name}"
        if folder in taken or (root / PLANS_DIR / folder).exists():
            raise ValueError(f"{PLANS_DIR}/{folder} がすでにあります（04_logs/{d.name}/ の移し先と重なります）")  # cpt-legacy
        taken.add(folder)
        acts.append(("計画", folder, (kind, "締め", cdate, f"旧い構成から移した記録（04_logs/{d.name}/）")))  # cpt-legacy
        acts.append(("移す", d, root / PLANS_DIR / folder))
    acts.insert(0, ("計画", cur, (kind, "進行中", date, "旧い構成から移した今の計画")))
    for n in (docs[0], *LEGACY_ROOT_FILES):
        if (root / n).is_file():
            acts.append(("移す", root / n, root / PLANS_DIR / cur / n))
    # 表の行は、締めた計画を日付順に、今の計画を最後に足す。そのあとにファイルを動かす
    acts = sorted((x for x in acts if x[0] == "計画"), key=lambda x: (x[2][1] == "進行中", x[1])) + [x for x in acts if x[0] == "移す"]
    for k, _, dst in acts:
        if k == "移す" and Path(dst).exists():
            raise ValueError(f"移し先 {_rel(dst, root)} がすでにあります")
    extra_docs = [n for n in ("PLAN.md", "MANUAL-CHECK.md") if (root / n).is_file()]
    if extra_docs:
        notes.append(f"直下の {'・'.join(extra_docs)} も今の計画のフォルダに移します。このテンプレートと関係のない同名の文書なら、"
                     "実行の前に名前を変えてください。PLAN.md に未承認や未反映の内容があれば、移した後に仕様のファイルに取り込んでください")
    hook = root / ".claude" / "hooks" / "_hooklib.py"
    if hook.is_file() and "plan_doc" not in hook.read_text(encoding="utf-8"):
        notes.append(".claude/hooks/_hooklib.py が旧い版です。直下の仕様しか見ないので、移した後はセットアップ前とみなされ、"
                     "会話の記録の確認などのフックが黙って止まります。テンプレートの同じファイルで置き換えてください"
                     "（自分で直した箇所があれば手で取り込む）")
    prompt_hook = root / ".claude" / "hooks" / "record_prompt.py"
    if prompt_hook.is_file() and "parents=True" not in prompt_hook.read_text(encoding="utf-8"):
        notes.append(".claude/hooks/record_prompt.py が旧い版です。.work/ がまだない場所（複製した直後など）では、"
                     "質問の原文の控えが黙って失敗します。テンプレートの同じファイルで置き換えてください")
    if logs.is_dir():
        notes.append("移した後の 04_logs/ には README.md などが残ります。この版では使わないので、不要なら承認を得て消してください")  # cpt-legacy
    return acts, notes


def migrate(root, slug, version="v0-1-0", date=None, apply=False):
    """旧い構成を 04_plans/ に移す。(動作のリスト, 注意のリスト) を返す。apply=False なら何も変えない。"""
    root = Path(root)
    acts, notes = plan_migration(root, slug, version, date)
    if apply:
        for kind, a, b in acts:
            if kind == "計画":
                k, status, cdate, summary = b
                add_row(root, a, k, status, cdate, summary)
            else:
                Path(b).parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(a), str(b))
    return acts, notes


def _rel(path, root):
    rel = Path(path).resolve().relative_to(Path(root).resolve())
    return rel.as_posix() if rel.parts else "."


def _root_arg(p):
    p.add_argument("--root", default=str(DEFAULT_ROOT), help="試し用。既定はこのリポジトリ")


def main(argv=None):
    ap = argparse.ArgumentParser(description="04_plans の計画の一覧を読み書きする（新規・一覧・今の計画）")
    sub = ap.add_subparsers(dest="cmd", required=True)
    pn = sub.add_parser("new", help="計画のフォルダを作り、表に 1 行足す")
    pn.add_argument("--slug", required=True, help="テーマ（英小文字・数字・ハイフン）")
    pn.add_argument("--date", default=datetime.date.today().strftime("%y%m%d"), help="YYMMDD（既定は今日）")
    pn.add_argument("--version", default="v0-1-0")
    pn.add_argument("--kind", default="build", help="build / knowledge / craft")
    pn.add_argument("--status", default="進行中", help="進行中 / 承認待ち / 締め")
    pn.add_argument("--summary", default="", help="一行の説明")
    _root_arg(pn)
    pl = sub.add_parser("list", help="表の行を一覧する")
    _root_arg(pl)
    pc = sub.add_parser("current", help="今の計画のフォルダを表示する（なければ終了コード 1）")
    _root_arg(pc)
    for name, hp in (("close", "今の計画（進行中）を「締め」にする"), ("approve", "承認待ちの PLAN.md を仕様のファイルにして「進行中」にする")):
        pp = sub.add_parser(name, help=hp)
        pp.add_argument("--folder", help="対象のフォルダ名（既定は、進行中／承認待ちの 1 つ）")
        _root_arg(pp)
    pm = sub.add_parser("migrate", help="旧い構成（直下の仕様・04_logs/）を 04_plans/ に移す（既定は試し）")  # cpt-legacy
    pm.add_argument("--slug", required=True, help="テーマ（英小文字・数字・ハイフン）")
    pm.add_argument("--version", default="v0-1-0", help="今の計画の版")
    pm.add_argument("--date", help="今の計画の日付 YYMMDD（既定は今日）")
    pm.add_argument("--apply", action="store_true", help="実行する（なければ試し）")
    _root_arg(pm)
    args = ap.parse_args(argv)
    root = Path(args.root)

    if args.cmd == "new":
        try:
            folder = new_plan(root, args.slug, args.date, args.version, args.kind, args.status, args.summary)
        except ValueError as e:
            sys.exit(str(e))
        print(_rel(folder, root))
        return 0

    if args.cmd == "list":
        rows = [r for r in read_rows(root) if "_bad" not in r]
        if not rows:
            print("計画はありません（セットアップ前）")
        for r in rows:
            print(f"{r['状態']}　{r['フォルダ']}　{r['種類']}　{r['作成日']}")
        return 0

    if args.cmd in ("close", "approve"):
        try:
            if args.cmd == "close":
                print(f"締めました: {PLANS_DIR}/{close_plan(root, args.folder)}")
            else:
                print(f"承認しました: {_rel(approve_plan(root, args.folder), root)}（状態は進行中）")
        except ValueError as e:
            sys.exit(str(e))
        return 0

    if args.cmd == "migrate":
        try:
            acts, notes = migrate(root, args.slug, args.version, args.date, args.apply)
        except ValueError as e:
            sys.exit(str(e))
        print(f"旧い構成を 04_plans/ に移します（{'実行' if args.apply else '試し。何も変えていません'}）")
        for kind, a, b in acts:
            if kind == "計画":
                print(f"  計画  {PLANS_DIR}/{a}/  （{b[1]}。{b[3]}）")
            else:
                print(f"  移す  {_rel(a, root)}  →  {_rel(b, root)}")
        for n in notes:
            print(f"  注意  {n}")
        print("" if args.apply else "\n実行するには --apply を付けてください。")
        return 0

    d = current_plan_dir(root)
    if d is None:
        return 1
    print(_rel(d, root))
    return 0


if __name__ == "__main__":
    sys.exit(main())

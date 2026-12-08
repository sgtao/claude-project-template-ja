#!/usr/bin/env python3
"""既存のプロジェクト（進行中のリポジトリや作業フォルダ）に、このテンプレートの仕組みだけを入れる。標準ライブラリのみで動く。

始め方の「後付け」（adopt）で使う。既存のファイルは上書きしない。既定は試し（予定だけ出す）で、--apply で実行する。

  置くもの      : _tools/、_templates/、_examples/hearing/、_examples/ の 3 つの案内（--update で新しくする）、HISTORY.md、RULE.md（あれば変えない）、.claude/skills/*、.claude/agents/*、.claude/hooks/*、
                  .claude/publish-allow.txt、skills-lock.json（あれば変えない）、00_references/・01_docs/・02_conversations/・03_outputs/・04_plans/・05_evals/・06_handoff/ の README.md
  既存があれば  : そのファイル・フォルダは置かない（「既存のまま」と表示する）
  CLAUDE.md     : なければ置く。あれば CLAUDE.template.md として置き、--link のときだけ、既存の CLAUDE.md の末尾に
                  取り込みの 1 行（@CLAUDE.template.md）を足す
  settings.json : なければ置く。あれば .claude/settings.template.json として置き、足りない権限とフックを表示する（書き換えない）
  .gitignore    : 仕組みが要る行（秘密の情報、個人設定、Python のキャッシュ、一時フォルダ）のうち、足りないものだけを
                  末尾に足す。build/ などの汎用の行は、表示だけする
  名前の衝突    : _tools/ などが、テンプレートのものでない中身で既にあるときは、何も変えずに止める
  README.md     : 触らない
  --update      : 古い版のテンプレートで始めたプロジェクトを新しくする（改名前のスキルがあれば、改名の対応表を出す）。テンプレートが持つもの（_tools/、_templates/、
                  _examples/hearing/ の中のファイル）は同じ名前のファイルを上書きし、足りないスキル・エージェント・
                  フォルダを足す。ファイルは消さない。同じ名前のスキル・エージェント・フックで中身が違うものは、表示だけする。
                  上書きするファイルのうち、プロジェクトで直した可能性があるもの（テンプレートのどの版とも違う）には印を付け、
                  --apply では上書き前の写しを .work/backup/adopt-backup-<日時>/ に残す

使い方:
  python3 _tools/adopt.py --target ../my-app            # 試し
  python3 _tools/adopt.py --target ../my-app --apply --link
  python3 _tools/adopt.py --target ../old-project --update          # 古い版のテンプレートを新しくする（試し）
その後、対象のフォルダで Claude Code を開き、/cpt-setup-project で始め方に「後付け」を選ぶ。
"""
import argparse
import datetime
import filecmp
import json
import re
import shutil
import sys
from pathlib import Path

import harvest

ROOT = Path(__file__).resolve().parent.parent
TREES = ["_tools", "_templates", "_examples/hearing"]
FILES = ["HISTORY.md", "RULE.md", "02_conversations/README.md", "05_evals/README.md", "04_plans/README.md", "00_references/README.md", "01_docs/README.md", "03_outputs/README.md",
         "06_handoff/README.md", ".claude/publish-allow.txt", "skills-lock.json"]
# テンプレートが持つ単独のファイル（なければ置き、--update では新しくする。上書き前の写しは残る）
OWNED_FILES = ["_examples/SETUP-GUIDE.md", "_examples/USAGE-GUIDE.md", "_examples/CONTINUE-GUIDE.md"]
MARK = "# --- claude-project-template-ja ---"
# 改名前のスキル名（cpt- を付ける前）。--update で見つけたら対応表を出す。旧いフォルダは消さず、別名も作らない  # cpt-legacy
OLD_SKILLS = ("setup-project", "milestone", "go", "verify", "handoff", "next-cycle", "retro")  # cpt-legacy
# 既存のフォルダ・ファイルがテンプレートのものかを見分ける目印（ないときは名前がぶつかっているとみなして止める）
OWN = {"_tools": "_tools/setup.py", "_templates": "_templates/_SPEC.md",
       "_examples/hearing": "_examples/hearing/questions.json", "HISTORY.md": None}
# .gitignore に足すのは、仕組みが要る行だけ。ほかの行（build/ など）は、既存の使い方とぶつかりうるので表示だけする
GI_NEED = [".env", ".env.*", "!.env.example", "secrets/", ".claude/settings.local.json", "CLAUDE.local.md",
           "__pycache__/", "*.py[cod]", ".playwright-mcp/", ".work/",
           "00_references/*", "!00_references/README.md",
           ".agents/skills/find-skills/", ".claude/skills/find-skills"]
SKIP = {"__pycache__", ".DS_Store"}


def ignore(_, names):
    return [n for n in names if n in SKIP or n.endswith(".pyc")]


def tree_updates(src_dir, dst_dir):
    """src_dir の中で、dst_dir にないか中身が違うファイルの一覧（消すものはない）。"""
    out = []
    for src in sorted(src_dir.rglob("*")):
        if src.is_dir() or SKIP & set(src.parts) or src.suffix == ".pyc":
            continue
        dst = dst_dir / src.relative_to(src_dir)
        if not dst.exists() or not filecmp.cmp(src, dst, shallow=False):
            out.append((src, dst, "足す" if not dst.exists() else "上書き"))
    return out


def template_copy(src, dst, note):
    """テンプレートの写し（*.template.*）の扱い。中身が違えば、上書き前の写しを残して新しくする。"""
    if not dst.exists():
        return ("置く", src, dst, note)
    if filecmp.cmp(src, dst, shallow=False):
        return ("既存のまま", src, dst, "")
    return ("更新する", src, dst, "上書き（前の写しは .work/backup/ に残す）")


def missing_hooks(have, want):
    """want（テンプレートの settings.json）のフックのうち、have にないものを「イベント（スクリプト）」で返す。"""
    def scripts(settings, event):
        groups = (settings.get("hooks") or {}).get(event) or []
        return {m for g in groups for h in g.get("hooks", [])
                for m in re.findall(r"([A-Za-z0-9_\-]+\.py)", h.get("command", ""))}
    return [f"{ev}（{s}）" for ev in (want.get("hooks") or {}) for s in sorted(scripts(want, ev) - scripts(have, ev))]


def modified_by_project(target):
    """テンプレートのどの版とも違う（プロジェクトで直した可能性がある）ファイルの相対パス。"""
    res = harvest.classify(target, ROOT, trees=harvest.TREES + ["_examples/hearing"])
    return {prel for cls, prel, _, _ in res if cls == "プロジェクトで直した"}


def template_has_history():
    """テンプレートに、過去の版と見比べられる git の履歴（2 コミット以上）があるか。"""
    if not (ROOT / ".git").exists() or harvest.git(ROOT, "rev-parse", "--is-shallow-repository").strip() == "true":
        return False  # 浅い clone は、古い版が足りず見比べられない
    count = harvest.git(ROOT, "rev-list", "--count", "HEAD").strip()
    return count.isdigit() and int(count) > 1


def clashes(target):
    """テンプレートと同じ名前で、中身が別物のフォルダ・ファイル。"""
    out = []
    for name, mark in OWN.items():
        dst = target / name
        if not dst.exists():
            continue
        if mark and not (target / mark).exists():
            out.append(f"{name}/（テンプレートの {mark} がない）")
        if mark is None and "conv.py" not in dst.read_text(encoding="utf-8", errors="ignore"):
            out.append(f"{name}（テンプレートの HISTORY.md ではない。CLAUDE.template.md の @HISTORY.md がこれを読み込んでしまう）")
    return out


def plan(target, link, update=False):
    acts, notes = [], []  # acts: (種類, 元, 先, 説明)
    mine = set()
    if update:
        if template_has_history():
            mine = modified_by_project(target)
        else:
            notes.append("テンプレートに過去の版と見比べられる git の履歴がないため、プロジェクトで直したファイルかどうかは判定できません。"
                         "上書きするファイルは、実行後に .work/backup/adopt-backup-*/ の写しと見比べてください")
    for t in TREES:
        dst = target / t
        if dst.exists() and update:
            for src, d, how in tree_updates(ROOT / t, dst):
                if how == "上書き" and d.relative_to(target).as_posix() in mine:
                    how = "上書き ※プロジェクトで直した可能性（上書きすると直しが消える）"
                acts.append(("更新する", src, d, how))
            continue
        acts.append(("既存のまま" if dst.exists() else "置く", ROOT / t, dst, "フォルダ"))
    for f in OWNED_FILES:
        dst = target / f
        if dst.exists() and update and not filecmp.cmp(ROOT / f, dst, shallow=False):
            acts.append(("更新する", ROOT / f, dst, "上書き"))
        else:
            acts.append(("既存のまま" if dst.exists() else "置く", ROOT / f, dst, ""))
    for f in FILES:
        dst = target / f
        if f not in ("RULE.md", "skills-lock.json") and dst.exists() and update and not filecmp.cmp(ROOT / f, dst, shallow=False):  # 利用者が書き足すので、違って当然
            notes.append(f"{f} は新しい版と中身が違う（上書きしない。diff {ROOT / f} {dst} で見比べて、手で取り込む）")
        acts.append(("既存のまま" if dst.exists() else "置く", ROOT / f, dst, ""))
    for kind in ("skills", "agents", "hooks"):
        for src in sorted((ROOT / ".claude" / kind).iterdir()):
            if src.name in SKIP or (kind == "skills" and not src.name.startswith("cpt-")):  # 外から入れたスキルは配らない
                continue
            dst = target / ".claude" / kind / src.name
            if dst.exists() and update and (tree_updates(src, dst) if src.is_dir() else not filecmp.cmp(src, dst, shallow=False)):
                notes.append(f".claude/{kind}/{src.name} は新しい版と中身が違う（プロジェクトで直した可能性があるため上書きしない。"
                             f"テンプレートの同じ場所と diff -r で見比べて、手で取り込む）")
            acts.append(("既存のまま" if dst.exists() else "置く", src, dst, f"{kind} の同名あり" if dst.exists() else ""))
    olds = [n for n in OLD_SKILLS if (target / ".claude" / "skills" / n / "SKILL.md").is_file()] if update else []
    if olds:
        notes.append("スキルの名前が変わりました（旧い → 新しい）。新しい版は cpt- の名前で足します。旧いフォルダは消しません"
                     "（直した内容を新しいほうに取り込んだら、承認を得て消してください。残すと両方が呼べる状態になります）")
        notes.extend(f"  /{n}  →  /cpt-{n}（.claude/skills/{n}/ → .claude/skills/cpt-{n}/）" for n in olds)
    for old, new in (("04_evals", "05_evals"), ("05_logs", "04_logs"), ("01_sources", "01_docs")):  # cpt-legacy 旧い版のテンプレートのフォルダ名
        if (target / old).is_dir() and not (target / new).exists():
            notes.append(f"{old}/ は旧い版のフォルダ名。この版では {new}/。中身を引き継ぐなら、先に git mv {old} {new} を実行してから"
                         f"やり直す（先にやらないと、空の {new}/ ができて {old}/ と二重になる）")
    own = [n for n in ("SPEC.md", "BRIEF.md", "PLAYBOOK.md", "KICKOFF.md", "PROGRESS.md") if (target / n).exists()]
    if own and not update:
        notes.append(f"プロジェクトの {', '.join(own)} がある。setup.py はここで止まる。--force を付けると、"
                     "上書きする前に 今の計画のフォルダ（04_plans/<日付>_<テーマ>_v0-1-0/）の pre-setup-<日付>/ に写してから作り直す。写した中身は、新しい仕様の"
                     "「今の状態（後付け）」に移す")
    if update and any((target / n).is_file() for n in ("SPEC.md", "BRIEF.md", "PLAYBOOK.md")):
        notes.append("旧い構成（直下に仕様のファイル・PROGRESS.md・KICKOFF.md、締めた記録は 04_logs/）です。更新の後に、"  # cpt-legacy
                     f"python3 {target / '_tools' / 'plans.py'} migrate --slug <テーマ> --root {target} で移す予定を見て、"
                     "よければ --apply を付けて実行する（直下の文書と、版の名前の 04_logs/<版>/ が 04_plans/ に移る）")  # cpt-legacy
    claude = target / "CLAUDE.md"
    if not claude.exists():
        acts.append(("置く", ROOT / "CLAUDE.md", claude, ""))
    else:
        acts.append(template_copy(ROOT / "CLAUDE.md", target / "CLAUDE.template.md", "既存の CLAUDE.md は変えない"))
        if update and "@CLAUDE.template.md" in claude.read_text(encoding="utf-8"):
            notes.append("CLAUDE.md は CLAUDE.template.md を取り込んでいる。新しい版にするので、CLAUDE.template.md は消さない。"
                         "CLAUDE.md の固有の決まりはそのまま残る")
        elif update:
            notes.append("CLAUDE.md は変えない。テンプレートから始めたプロジェクトなら、CLAUDE.template.md（新しい版）と見比べて"
                         "要る行を手で取り込み、CLAUDE.template.md は消してよい（--link は使わない。ルールが二重になるため）。"
                         "後付けで、CLAUDE.md が自分で書いたものなら、置き換えずに末尾へ「@CLAUDE.template.md」を 1 行足す")
        elif link:
            if "@CLAUDE.template.md" in claude.read_text(encoding="utf-8"):
                notes.append("CLAUDE.md はすでに @CLAUDE.template.md を取り込んでいる")
            else:
                acts.append(("末尾に足す", None, claude, "@CLAUDE.template.md の 1 行"))
        else:
            notes.append("既存の CLAUDE.md に、このテンプレートのルールを読ませるには、末尾に「@CLAUDE.template.md」を"
                         "1 行足す（--link で自動）。食い違うルールは、既存のほうを優先する")
    st = target / ".claude" / "settings.json"
    if not st.exists():
        acts.append(("置く", ROOT / ".claude" / "settings.json", st, ""))
    else:
        acts.append(template_copy(ROOT / ".claude" / "settings.json", target / ".claude" / "settings.template.json",
                                  "既存の settings.json は変えない"))
        try:
            have = json.loads(st.read_text(encoding="utf-8")).get("permissions", {})
            tpl = json.loads((ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))
            for k, vals in tpl["permissions"].items():
                miss = [v for v in vals if v not in have.get(k, [])]
                if miss:
                    notes.append(f"settings.json の permissions.{k} に足りないもの: {', '.join(miss)}")
            miss = missing_hooks(json.loads(st.read_text(encoding="utf-8")), tpl)
            if miss:
                notes.append(f"settings.json の hooks に足りないもの: {', '.join(miss)}。"
                             ".claude/settings.template.json の \"hooks\" の節を手で写す（写すまでフックは動かない）")
        except (ValueError, KeyError) as e:
            notes.append(f"既存の settings.json を読めない（{e}）。手で見比べる")
    gi = target / ".gitignore"
    have = set(gi.read_text(encoding="utf-8").splitlines()) if gi.exists() else set()
    src = (ROOT / ".gitignore").read_text(encoding="utf-8").split("# local settings")[0]  # 以降はテンプレートの手元だけの行
    lines = [l for l in src.splitlines() if l.strip() and not l.startswith("#") and l not in have]
    want = [l for l in lines if l in GI_NEED]
    rest = [l for l in lines if l not in GI_NEED]
    if want:
        acts.append(("末尾に足す", None, gi, f"{len(want)} 行（{', '.join(want)}）"))
    if rest:
        notes.append(".gitignore に、テンプレートの汎用の行のうち次は足していない（既存の使い方とぶつかりうるため。"
                     f"要るものだけ手で足す）: {', '.join(rest)}")
    return acts, notes, want


def main():
    ap = argparse.ArgumentParser(description="既存のプロジェクトに、テンプレートの仕組みを入れる")
    ap.add_argument("--target", required=True, help="既存のプロジェクトのフォルダ")
    ap.add_argument("--apply", action="store_true", help="実行する（既定は試し）")
    ap.add_argument("--link", action="store_true", help="既存の CLAUDE.md の末尾に @CLAUDE.template.md を足す")
    ap.add_argument("--update", action="store_true", help="古い版のテンプレートの仕組み（_tools/ など）を新しくする")
    a = ap.parse_args()
    target = Path(a.target).resolve()
    if not target.is_dir():
        sys.exit(f"フォルダがありません: {a.target}")
    if target == ROOT:
        sys.exit("テンプレートそのものには入れられません。")
    if (target / "_tools" / "setup.py").exists() and (target / "_templates").exists() and not a.update:
        print("注意: すでにテンプレートの仕組みが入っているようです。既存のものは上書きしません。"
              "新しい版にするなら --update を付けてください。")
    bad = clashes(target)
    if bad:
        sys.exit("テンプレートと同じ名前で、別のものがあります。名前を変えるか移してから、やり直してください（何も変えていません）:\n  "
                 + "\n  ".join(bad))
    acts, notes, gi_lines = plan(target, a.link, a.update)
    print(f"{target} に入れます（{'実行' if a.apply else '試し。何も変えていません'}）")
    for kind, _, dst, note in acts:
        print(f"  {kind:　<5} {dst.relative_to(target)}" + (f"  — {note}" if note else ""))
    for n in notes:
        print(f"  注意  {n}")
    if not a.apply:
        print("\n実行するには --apply を付けてください。")
        return
    backup = target / ".work" / "backup" / f"adopt-backup-{datetime.datetime.now():%Y%m%d-%H%M%S}"
    for kind, src, dst, _ in acts:
        if kind == "更新する":
            dst.parent.mkdir(parents=True, exist_ok=True)
            if dst.exists():  # 上書き前の写しを残す
                b = backup / dst.relative_to(target)
                b.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(dst, b)
            shutil.copy2(src, dst)
        elif kind == "置く":
            dst.parent.mkdir(parents=True, exist_ok=True)
            if src.is_dir():
                shutil.copytree(src, dst, ignore=ignore)
            else:
                shutil.copy2(src, dst)
        elif kind == "末尾に足す" and dst.name == "CLAUDE.md":
            text = dst.read_text(encoding="utf-8").rstrip("\n")
            dst.write_text(text + "\n\n## プロジェクトの進め方（テンプレート）\n@CLAUDE.template.md\n", encoding="utf-8")
        elif kind == "末尾に足す" and dst.name == ".gitignore":
            text = dst.read_text(encoding="utf-8").rstrip("\n") + "\n\n" if dst.exists() else ""
            dst.write_text(text + MARK + "\n" + "\n".join(gi_lines) + "\n", encoding="utf-8")
    if backup.exists():
        print(f"\n上書き前の写し: {backup.relative_to(target)}/（直しを戻すなら、ここから取り出す。確かめたら消してよい）")
    if a.update:
        print("\n新しくしました。次の一手: 対象のフォルダで python3 _tools/doctor.py を実行し、「注意」に出たスキル・CLAUDE.md・"
              "HISTORY.md を、テンプレートと見比べて手で取り込む（セットアップのやり直しは要らない）")
    else:
        print("\n入れました。次の一手: 対象のフォルダで Claude Code を開き、/cpt-setup-project で始め方に「後付け」を選ぶ")


if __name__ == "__main__":
    main()

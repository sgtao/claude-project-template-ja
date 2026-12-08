#!/usr/bin/env python3
"""リポジトリの状態の点検。セットアップ直後と、作業の再開時に使う。標準ライブラリのみで動く。

使い方:
  python3 _tools/doctor.py [--root <フォルダ>]   （--root は試し用。既定はこのリポジトリ）
"""
import json
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common_git as cg  # noqa: E402
import plans  # noqa: E402
import status  # noqa: E402
from adopt import missing_hooks  # noqa: E402

ROOT = Path(sys.argv[sys.argv.index("--root") + 1]).resolve() if "--root" in sys.argv[:-1] else Path(__file__).resolve().parent.parent
# テンプレートに最初から入っているファイル
REQUIRED = ["README.md", "CLAUDE.md", "HISTORY.md", "RULE.md", ".gitignore", ".claude/settings.json",
            "02_conversations/README.md", "05_evals/README.md", "06_handoff/README.md", "_examples/hearing/questions.json", "_examples/SETUP-GUIDE.md", "_examples/USAGE-GUIDE.md", "_examples/CONTINUE-GUIDE.md",
            "_tools/conv.py", "_tools/setup.py", "_tools/check_spec.py", "_tools/check_cases.py",
            "_tools/check_skill.py", "_tools/selftest.py", "_tools/cycle.py", "_tools/handoff.py", "_tools/gitignore.py",
            "_tools/common_git.py", "_tools/status.py", "_tools/harvest.py", "_tools/check_publish.py", "_tools/adopt.py",
            "_tools/plans.py", "_tools/skills_ext.py", "_tools/summary.py", "04_plans/README.md", "00_references/README.md", "01_docs/README.md", "03_outputs/README.md",
            ".claude/hooks/_hooklib.py", ".claude/hooks/session_start.py", ".claude/hooks/record_prompt.py",
            ".claude/hooks/check_record.py", ".claude/hooks/config.json", ".claude/publish-allow.txt",
            "_templates/_gitignore.template", "_templates/gitignore/Python.gitignore",
            "_templates/_PLAN.md", "_templates/_HANDOFF.md", "_templates/_MANUAL-CHECK.md",
            "_templates/_SPEC.md", "_templates/_BRIEF.md", "_templates/_PROGRESS.md",
            "_templates/_DECISIONS.md", "_templates/_LEDGER.csv",
            "_templates/_KICKOFF.build.md", "_templates/_KICKOFF.knowledge.md",
            "_templates/_PLAYBOOK.md", "_templates/_KICKOFF.craft.md", "_templates/_cases.csv",
            "_templates/_MODE.md", "_templates/_KICKOFF.mode.md"]
# フックのイベントと、そのスクリプト
HOOKS = {"SessionStart": "session_start.py", "UserPromptSubmit": "record_prompt.py", "Stop": "check_record.py"}
# セットアップで作られるファイル（仕様のファイルごと）
CREATED = {"SPEC.md": ["PROGRESS.md", "DECISIONS.md", "KICKOFF.md"],
           "BRIEF.md": ["PROGRESS.md", "DECISIONS.md", "KICKOFF.md", "LEDGER.csv"],
           "PLAYBOOK.md": ["PROGRESS.md", "DECISIONS.md", "KICKOFF.md", "05_evals/cases.csv"]}
# 計画のフォルダの中に作られるファイル（それ以外はリポジトリ直下）
IN_PLAN = {"PROGRESS.md", "KICKOFF.md"}


def shown(path):
    """表示名。リポジトリ直下のものは名前だけ、計画のフォルダの中のものは ROOT からの相対パス。"""
    return path.name if path.parent == ROOT else path.relative_to(ROOT).as_posix()


def output_repo_section(report):
    """成果物の別リポジトリ（03_outputs/.git と 03_outputs/<名前>/.git）と、03_outputs/ の外の入れ子の点検。"""
    repos = cg.output_repos(ROOT)
    outside = cg.nested_repos_outside_outputs(ROOT)
    if not cg.is_git_root(ROOT):
        # 外側が git でないので、追跡も .gitignore も調べられない。見つけたものを表示するだけ
        print("  --  外側がまだ git のリポジトリではないので、この節は表示だけ（git init の後に調べる）")
        for d in repos + outside:
            print(f"  --  別リポジトリ：{cg.rel_posix(ROOT, d)}")
        return
    if not repos:
        print("  --  成果物の別リポジトリ: なし")
    for d in repos:
        rel = cg.rel_posix(ROOT, d)
        tracked = cg.tracked_files(ROOT, rel)
        report(not tracked, f"{rel}/ は別リポジトリで、外側が追跡していない"
               + (f"（外側が {len(tracked)} 件を追跡している）" if tracked else ""),
               f"git rm -r --cached {rel} で外側の追跡を外す。コミットはそれぞれのリポジトリで行う")
        report(cg.is_ignored(ROOT, rel), f"{rel}/ は外側の .gitignore に入っている",
               f".gitignore に {rel}/ の行を足す")
    for d in outside:
        rel = cg.rel_posix(ROOT, d)
        if cg.is_gitlink(ROOT, rel):
            if cg.has_submodule_config(ROOT, rel):
                print(f"  --  submodule：{rel}")
            else:
                print(f"  --  注意 {rel}: 外側が gitlink（160000）として追跡している。submodule の設定（.gitmodules）なしに追跡している"
                      f"（意図しているか確かめる。外すなら git rm --cached {rel}）")
        else:
            print(f"  --  別リポジトリ：{rel}")


def main():
    ng = 0

    def report(ok, msg, hint=""):
        nonlocal ng
        ng += not ok
        print(f"  {'OK ' if ok else 'NG '} {msg}" + (f" → {hint}" if hint and not ok else ""))

    print("必要なファイル")
    for f in REQUIRED:
        report((ROOT / f).exists(), f, "テンプレートから取り直す")

    print("設定ファイルの形式")
    for f in [".claude/settings.json", ".mcp.json", ".mcp.json.example", "_examples/hearing/questions.json", "skills-lock.json"]:
        p = ROOT / f
        if p.exists():
            try:
                json.loads(p.read_text(encoding="utf-8"))
                report(True, f"{f} は JSON として読める")
            except ValueError as e:
                report(False, f"{f} が JSON として読めない", str(e))

    print("フック")
    hooks_dir = ROOT / ".claude" / "hooks"
    expected = {"hooks": {ev: [{"hooks": [{"command": s}]}] for ev, s in HOOKS.items() if (hooks_dir / s).exists()}}
    if not expected["hooks"]:
        print("  --  フックのファイルがない（.claude/hooks/）")
    else:
        try:
            miss = missing_hooks(json.loads((ROOT / ".claude" / "settings.json").read_text(encoding="utf-8")), expected)
        except (OSError, ValueError, AttributeError):
            miss = list(expected["hooks"])
        if miss:
            print(f"  --  注意 settings.json に登録されていないフック: {', '.join(miss)}"
                  " → テンプレートの .claude/settings.json の hooks の節を写す（使わないなら、そのままでよい。入れたフックを止めるときは .claude/hooks/config.json を off にする）")
        else:
            report(True, "フックが settings.json に登録されている")

    print("セットアップ")
    print("計画の一覧（04_plans/README.md）")
    rows = plans.read_rows(ROOT)
    bad_rows = [r for r in rows if "_bad" in r]
    good_rows = [r for r in rows if "_bad" not in r]
    if not rows:
        print("  --  計画の行: なし（セットアップ前）")
        if any((ROOT / n).is_file() for n in plans.SPEC_NAMES):
            print("  --  注意 旧い構成（直下に仕様のファイル）。python3 _tools/plans.py migrate --slug <テーマ> で、04_plans/ に移す予定を見る（--apply で実行）")
    else:
        for r in bad_rows:
            report(False, f"表の行が崩れている（列の数が 5 でない）: {r['_bad'].strip()[:40]}",
                   "python3 _tools/plans.py list で確かめ、列を 5 つにそろえる")
        if not bad_rows:
            report(True, "表の行はすべて 5 列")
        problems = 0
        for r in good_rows:
            issues = []
            if r["状態"] not in plans.STATUSES:
                issues.append(f"状態 {r['状態']!r} が {' / '.join(plans.STATUSES)} にない")
            if not plans.PLAN_RE.match(r["フォルダ"]):
                issues.append("フォルダ名が YYMMDD_<テーマ>_v<X>-<Y>-<Z> の規則に合わない")
            if not (ROOT / plans.PLANS_DIR / r["フォルダ"]).is_dir():
                issues.append(f"{plans.PLANS_DIR}/{r['フォルダ']} が実在しない")
            if issues:
                problems += 1
                report(False, f"計画の行 {r['フォルダ']}: " + "、".join(issues),
                       "状態は 進行中・承認待ち・締め、フォルダ名は YYMMDD_<テーマ>_v<X>-<Y>-<Z> にして、"
                       "04_plans/ の下に実在するフォルダを指す（python3 _tools/plans.py list で確かめる）")
        if good_rows and not problems:
            report(True, "各行の状態・フォルダ名・フォルダの実在")
        act = [r for r in good_rows if r["状態"] in plans.ACTIVE]
        if not act:
            report(False, "進行中か承認待ちの行がない",
                   "今の計画の行の状態を 進行中 か 承認待ち にする（python3 _tools/plans.py new で足してもよい）")
        elif len(act) >= 2:
            report(False, "進行中・承認待ちの行が 2 つ以上ある",
                   "今の計画は 1 つだけ。終わった計画の状態を 締め にする")
        else:
            report(True, f"進行中か承認待ちの計画: {act[0]['フォルダ']}")
    plan = plans.current_plan_dir(ROOT)
    cur = plans.current_row(ROOT)
    spec_found = plan is not None and plans.spec_path(plan) is not None
    # 承認待ちの計画は、仕様のファイルがなく PLAN.md が正本。仕様がないことを NG にしない
    awaiting = cur is not None and cur["状態"] == "承認待ち" and plan is not None and not spec_found
    if awaiting:
        print(f"  --  注意 計画は承認待ち: {plans.PLANS_DIR}/{cur['フォルダ']}/{plans.PLAN_FILE}"
              "（承認すると仕様のファイルになる。python3 _tools/plans.py approve）")
        for f in ("PROGRESS.md", "DECISIONS.md"):
            path = (plan if f in IN_PLAN else ROOT) / f
            report(path.exists(), f"{shown(path)}（セットアップで作られる）",
                   f"_templates/_{Path(f).name} を写すか、python3 _tools/setup.py --force でやり直す")
        active = []
    else:
        active = [n for n in CREATED if spec_found and (plan / n).exists()]
        report(bool(active), f"仕様のファイル: {', '.join(shown(plan / n) for n in active) or 'まだない（セットアップ前）'}",
               "python3 _tools/setup.py か /cpt-setup-project を実行する")
        report(len(active) <= 1, "仕様のファイルは 1 つだけ", "使わないほうを消す")
        for f in sorted({f for n in active for f in CREATED[n]}):
            if f == "KICKOFF.md" and len(good_rows) > 1:
                continue  # KICKOFF.md は最初の計画だけの文書（次の版の計画のフォルダには作らない）
            path = (plan if f in IN_PLAN else ROOT) / f
            report(path.exists(), f"{shown(path)}（セットアップで作られる）",
                   f"_templates/_{Path(f).name} を写すか、python3 _tools/setup.py --force でやり直す")
    if active:
        spec_args = [str(plan / n) for n in active]
        r = subprocess.run([sys.executable, str(ROOT / "_tools" / "check_spec.py"), *spec_args],
                           capture_output=True, text=True)
        report(r.returncode == 0, "合格条件の点検（check_spec.py）", "python3 _tools/check_spec.py で内容を見る")

    print("git の管理（3 区分。表は _examples/USAGE-GUIDE.md）")
    if (ROOT / ".git").exists():
        refs = [p for p in cg.tracked_files(ROOT, "00_references") if p != "00_references/README.md"]
        report(not refs, "00_references/ の中身を git で追跡していない" + (f": {', '.join(refs[:5])}" if refs else ""),
               "秘匿の資料・個人情報を置く場所なので、git rm --cached <ファイル> で追跡を外す（すでにコミットした分は履歴に残る。消すには承認が要る）")
    else:
        print("  --  git のリポジトリではないので、この節は調べない")

    print("成果物のリポジトリ")
    output_repo_section(report)

    print("外から入れるスキル")
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import skills_ext
    note = skills_ext.notice(ROOT)
    print(f"  --  注意 {note}" if note else f"  --  {skills_ext.NAME}: " + ("入っている" if skills_ext.installed(ROOT) else "記録（skills-lock.json）にない"))

    print("環境")
    report(sys.version_info >= (3, 9), f"Python {sys.version.split()[0]}（3.9 以上）")
    report((ROOT / ".git").exists(), "git の初期化", "git init && git add -A && git commit -m 'init'")
    for cmd in ("git", "uv", "node"):
        path = shutil.which(cmd)
        ver = ""
        if path:
            try:
                ver = subprocess.run([cmd, "--version"], capture_output=True, text=True, timeout=10).stdout.strip().splitlines()[0]
            except (OSError, subprocess.SubprocessError, IndexError):
                ver = "版を読めない"
        print(f"  --  {cmd}: {ver or path or 'なし'}" + ("" if path else "（使う予定があれば入れる。仕様のファイルの「実行環境の版」に書く）"))
    convs = [p for p in (ROOT / "02_conversations").glob("*.md") if p.name != "README.md"]
    print(f"  --  会話の記録: {len(convs)} 件")

    n, oldest, why = status.wait_info(ROOT)
    print("  --  待ち: " + (status.unreadable(why) if why else f"{n} 件" + (f"（いちばん古い：{oldest}）" if oldest else "")))

    print(f"\n結果: NG {ng} 件")
    sys.exit(1 if ng else 0)


if __name__ == "__main__":
    main()

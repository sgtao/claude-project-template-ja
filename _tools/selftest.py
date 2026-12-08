#!/usr/bin/env python3
"""テンプレートそのものの自己検査。テンプレートを直したら実行する。標準ライブラリのみで動く。

一時フォルダの中だけで試し、リポジトリのファイルは変えない。

検査すること:
  setup   : 見本の答えと、対象 3 × 始め方 4 の 12 通りで setup.py が通り、未展開の記法が残らない。
            始め方ごとの節が、その始め方のときだけ出る。既存の見本の見出しが改修前から消えていない
  plans   : setup が計画を 04_plans/<日付>_<テーマ>_v0-1-0/ に作る（直下には作らない）。plans.py の new・list・current が、
            規則に合わない名前、進行中の二重、壊れた行で止まる／壊れない。旧い構成（直下の仕様）は直下を返す
  checks  : check_cases.py・check_skill.py・check_spec.py が、正例で合格、負例で不合格になる
  cycle   : cycle.py close が今の計画を「締め」にし、cases.csv の写しを cases-result.csv に残して直下を未実行に戻す
            （会話・引き継ぎ・評価の記録は移さない）。start が次の版を「承認待ち」で作り（版の既定は末尾を上げる）、
            plans.py approve が PLAN.md を仕様のファイルにして「進行中」にする。未記入の PLAN.md の承認、二重の start、承認待ちの close は止まる
  adopt   : adopt.py が既存の CLAUDE.md・README.md・settings.json を上書きせず、仕組みを置く
  doctor  : doctor.py が、成果物の別リポジトリ（03_outputs/<名前>/.git と 03_outputs/.git）を外側が追跡している、
            または .gitignore に入れていないときに NG にし、正しい形では OK にする。
            03_outputs/ の外の入れ子は、gitlink での追跡なら注意（NG にしない）、そうでなければ表示だけ
  handoff : handoff.py check が、引き継ぎメモの 7 節の 6 項目を点検する（そろえば合格、欠け・空・7 節なしは不合格）。
            実物のメモの形（コミット：、値を次の行に書く形）も合格し、ひな形そのものは不合格になる
  status  : status.py が 5 行（仕様と状態、次の一手、最新の引き継ぎメモ、待ち、未コミット）を出す。待ちの件数と最古の日、
            成果物のリポジトリ（両方の形）の未コミット、セットアップ前は 1 行だけ。壊れた PROGRESS でも終了コード 0。
            SessionStart フック（session_start.py）が入力 JSON から点検を出し、壊れた JSON でも 0、config で off なら出力なし
  seed    : seed_errors.py の既定（number）の写しが、改修前に保存した基準（selftest_baseline_seed.md）と 1 バイトも違わない。
            7 つの種類で写しが変わり、答えに kind・anchor・file・line が入る。採点は行番号か anchor だけで検出し、
            13行目・HTML5・「実行 3 回」・値だけ・ありふれた言い回し・別ファイルの同じ行番号は見逃す。種類ごとの率と、
            古い形の答えのファイル、--docs のフォルダへの適用も確かめる

使い方:
  python3 _tools/selftest.py              # すべて
  python3 _tools/selftest.py setup checks # 一部だけ
"""
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / "_tools"
TPL_DIR = ROOT / "_templates" / "gitignore"
KINDS = {"build": "SPEC.md", "knowledge": "BRIEF.md", "craft": "PLAYBOOK.md"}
MODES = ("new", "adopt", "migrate", "fork")
# 始め方ごとに、その始め方のときだけ出る見出し
MODE_MARK = {"adopt": "## 今の状態（後付け）", "migrate": "## 移行元と移行先", "fork": "## 複製元"}
LEFTOVER = re.compile(r"\{\{|<!--\s*(when|end)\b")
FAILS = []


# 始め方によらず固定で書かれていた、最初のマイルストーンの言い方（仕様のファイルの M1 と食い違うもとになった）
M1_STALE = ("最初は、実例 1 件", "最初は、対象 1 件", "最終の出力まで通る版／", "M1（最小版）",
            "対象 1 件を最終の形まで仕上げた版", "2. 実例 1 件を通した版", "基準のテストの記録」")
# 始め方ごとに、仕様のファイルの M1 と KICKOFF の両方に出てくるはずの言葉
M1_KEY = {"adopt": "今の", "migrate": "基準の検査", "fork": "そのまま"}


def ok(cond, msg):
    print(f"  {'OK ' if cond else 'NG '} {msg}")
    if not cond:
        FAILS.append(msg)
    return cond


def run(*args, cwd=None, inp=None):
    return subprocess.run([sys.executable, *map(str, args)], cwd=cwd, input=inp,
                          capture_output=True, text=True)


def base_answers(kind, mode):
    a = {"PROJECT_NAME": f"試し {kind}-{mode}", "KIND": kind, "MODE": mode, "GOAL": "試しの目的",
         "DELIVERABLE": "試しの成果物", "MAIN_MODEL": "opus"}
    if kind == "knowledge":
        a["WORK_TYPE"] = "extract"
    if kind == "craft":
        a["CRAFT_TYPE"] = "both"
    if mode in ("adopt", "migrate"):
        a["CURRENT_STATE"] = "既存のリポジトリ"
    if mode == "migrate":
        a.update(MIGRATE_FROM="旧", MIGRATE_TO="新")
    if mode == "fork":
        a["UPSTREAM"] = "https://example.com/upstream"
    return a


def setup_into(tmp, answers, name):
    out = tmp / name
    af = tmp / f"{name}.json"
    af.write_text(json.dumps(answers, ensure_ascii=False), encoding="utf-8")
    r = run(TOOLS / "setup.py", "--answers", af, "--out", out)
    return out, r


def pdir(out):
    """setup の出力の「今の計画のフォルダ」（04_plans/<日付>_<テーマ>_v0-1-0/）。なければ out 自身。"""
    sys.path.insert(0, str(TOOLS))
    import plans
    d = plans.current_plan_dir(out)
    return d if d is not None else Path(out)


def headings(path):
    return [l for l in path.read_text(encoding="utf-8").splitlines()
            if re.match(r"^#{1,3} ", l) and not l.startswith("# ")]


def t_setup(tmp):
    print("setup：見本の答え")
    for af in sorted((ROOT / "_examples" / "answers").glob("*.json")):
        if af.name == "current.json":
            continue
        ans = json.loads(af.read_text(encoding="utf-8"))
        out, r = setup_into(tmp, ans, "ex-" + af.stem)
        if not ok(r.returncode == 0, f"{af.name} で setup.py が通る" + (f"（{r.stderr.strip()[:120]}）" if r.returncode else "")):
            continue
        left = [f"{p.name}:{i}" for p in out.rglob("*.md") for i, l in
                enumerate(p.read_text(encoding="utf-8").splitlines(), 1) if LEFTOVER.search(l)]
        ok(not left, f"{af.name} の出力に未展開の記法がない {left[:3]}")

    print("setup：改修前の見出しが残っている（browser-game・contract-review）")
    base = json.loads((TOOLS / "selftest_baseline.json").read_text(encoding="utf-8"))
    for key, hs in base.items():
        ex, name = key.split("/", 1)
        base_dir = tmp / f"ex-{ex}"
        p = base_dir / name.replace("<PLAN>", pdir(base_dir).name)
        missing = [h for h in hs if p.exists() and h not in headings(p)] if p.exists() else ["（ファイルがない）"]
        ok(not missing, f"{key} の見出し {len(hs)} 個が残る {missing[:3]}")

    print("setup：対象 3 × 始め方 4")
    for kind, doc in KINDS.items():
        for mode in MODES:
            out, r = setup_into(tmp, base_answers(kind, mode), f"m-{kind}-{mode}")
            tag = f"{kind}×{mode}"
            if not ok(r.returncode == 0, f"{tag} で setup.py が通る" + (f"（{r.stderr.strip()[:160]}）" if r.returncode else "")):
                continue
            files = {p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file()}
            pd = pdir(out)
            pl = pd.relative_to(out).as_posix()
            need = {f"{pl}/{doc}", f"{pl}/KICKOFF.md", f"{pl}/PROGRESS.md", "DECISIONS.md"}
            need |= {"LEDGER.csv"} if kind == "knowledge" else set()
            need |= {"05_evals/cases.csv"} if kind == "craft" else set()
            others = set(KINDS.values()) - {doc}
            ok(need <= files and not (others & {Path(f).name for f in files}) and not ({doc, "KICKOFF.md", "PROGRESS.md"} & files),
               f"{tag} のファイル（計画のフォルダ {pl}）: {sorted(need - files) or 'すべてある'}")
            text = "\n".join((out / f).read_text(encoding="utf-8") for f in files if f.endswith(".md"))
            ok(not LEFTOVER.search(text), f"{tag} に未展開の記法がない")
            spec = (pd / doc).read_text(encoding="utf-8")
            wrong = [m for md, m in MODE_MARK.items() if (m in spec) != (md == mode)]
            ok(not wrong, f"{tag} の {doc} の始め方の節が正しい {wrong}")
            ok("## 始め方" in spec, f"{tag} の {doc} に「## 始め方」がある")
            m1 = [l for l in spec.splitlines() if l.startswith("| M1 |")]
            ok(len(m1) == 1, f"{tag} の {doc} に M1 がちょうど 1 行ある（{len(m1)} 行）")
            kick = (pd / "KICKOFF.md").read_text(encoding="utf-8") + (pd / "PROGRESS.md").read_text(encoding="utf-8")
            clash = [w for w in M1_STALE if w in kick or w in spec]
            key = M1_KEY.get(mode)
            same = key is None or (m1 and key in m1[0] and key in kick)
            ok(not clash and same, f"{tag} の KICKOFF・PROGRESS・人の確認点が {doc} の M1 と食い違わない {clash or ('' if same else key)}")


def t_plans(tmp):
    """plans.py と、setup が計画を 04_plans/ のサブフォルダに作ること（SPEC の A1）。"""
    print("plans：setup が計画のフォルダに作る（制作）")
    out, r = setup_into(tmp, json.loads((ROOT / "_examples" / "answers" / "browser-game.json").read_text(encoding="utf-8")), "pl")
    pd = pdir(out)
    name_re = re.compile(r"^\d{6}_[a-z0-9]+(-[a-z0-9]+)*_v\d+-\d+-\d+$")
    ok(r.returncode == 0 and pd != out and pd.parent == out / "04_plans" and bool(name_re.match(pd.name)),
       f"計画のフォルダが命名規則どおりにできる {pd.name}")
    ok(all((pd / n).is_file() for n in ("SPEC.md", "PROGRESS.md", "KICKOFF.md")), "仕様・PROGRESS.md・KICKOFF.md が計画のフォルダの中にある")
    ok(not any((out / n).exists() for n in ("SPEC.md", "BRIEF.md", "PLAYBOOK.md", "PROGRESS.md", "KICKOFF.md")),
       "直下に仕様のファイル・PROGRESS.md・KICKOFF.md がない")
    ok((out / "DECISIONS.md").is_file(), "DECISIONS.md は直下にある（版をまたぐ台帳）")
    rows = run(TOOLS / "plans.py", "list", "--root", out).stdout.splitlines()
    ok(len(rows) == 1 and rows[0].startswith("進行中") and pd.name in rows[0], f"04_plans/README.md の「進行中」が 1 行 {rows}")
    ok(run(TOOLS / "plans.py", "current", "--root", out).stdout.strip() == f"04_plans/{pd.name}", "plans.py current が今の計画のフォルダを返す")
    ok(f"04_plans/{pd.name}/" in (pd / "KICKOFF.md").read_text(encoding="utf-8"), "KICKOFF.md に計画のフォルダが書かれる")
    ok(run(TOOLS / "check_spec.py", pd / "SPEC.md").returncode == 1, "check_spec：記入前の仕様は不合格（計画のフォルダの中でも）")
    r = run(TOOLS / "setup.py", "--answers", out / "_examples" / "answers" / "current.json", "--out", out)
    ok(r.returncode == 1 and "セットアップ済み" in r.stderr + r.stdout, "計画のフォルダができた後の setup は --force なしで止まる")
    r = run(TOOLS / "setup.py", "--answers", out / "_examples" / "answers" / "current.json", "--out", out, "--force")
    ok(r.returncode == 0 and len(list((out / "04_plans").iterdir())) == 2 and bool(list(pd.glob("pre-setup-*/SPEC.md"))),
       "--force は計画のフォルダを増やさず、上書き前の写しを計画のフォルダの pre-setup-*/ に置く")

    print("plans：new・current の負例")
    t = tmp / "pl2"
    (t / "04_plans").mkdir(parents=True)
    shutil.copy2(ROOT / "04_plans" / "README.md", t / "04_plans" / "README.md")
    ok(run(TOOLS / "plans.py", "current", "--root", t).returncode == 1, "計画がなければ current は終了コード 1")
    ok(run(TOOLS / "plans.py", "new", "--slug", "game-ui", "--date", "261206", "--root", t).returncode == 0, "new が計画を作る")
    for tag, args in {"進行中がすでにある": ["--slug", "other", "--date", "261206"],
                      "テーマに大文字": ["--slug", "Bad", "--date", "261206", "--status", "締め"],
                      "テーマに下線": ["--slug", "bad_slug", "--date", "261206", "--status", "締め"],
                      "日付が 6 桁でない": ["--slug", "ok", "--date", "2612", "--status", "締め"],
                      "状態が不正": ["--slug", "ok", "--date", "261206", "--status", "完了"]}.items():
        ok(run(TOOLS / "plans.py", "new", *args, "--root", t).returncode != 0, f"new：{tag}と止まる")
    ok(run(TOOLS / "plans.py", "new", "--slug", "old", "--date", "261101", "--status", "締め", "--root", t).returncode == 0
       and len(run(TOOLS / "plans.py", "list", "--root", t).stdout.splitlines()) == 2, "締めの計画は、進行中があっても足せる")
    sys.path.insert(0, str(TOOLS))
    import plans
    rd = t / "04_plans" / "README.md"
    rd.write_text(rd.read_text(encoding="utf-8") + "| 壊れた行 | build |\n", encoding="utf-8")
    ok(any("_bad" in x for x in plans.read_rows(t)) and plans.current_plan_dir(t) is not None, "列が足りない行は _bad として読まれ、今の計画の解決は壊れない")
    leg = tmp / "pl3"
    leg.mkdir()
    ok(plans.current_plan_dir(leg) is None, "仕様もない空のフォルダは None")
    (leg / "SPEC.md").write_text("# s\n", encoding="utf-8")
    ok(plans.current_plan_dir(leg) == leg, "旧い構成（直下に仕様）は、直下を返す（移行期の互換）")


    print("plans：見本の答え 6 つは PLAN_SLUG を持つ／3 型で計画のフォルダができる")
    for af in sorted((ROOT / "_examples" / "answers").glob("*.json")):
        if af.name == "current.json":
            continue
        ans = json.loads(af.read_text(encoding="utf-8"))
        ok(bool(re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", ans.get("PLAN_SLUG", ""))), f"{af.name} に PLAN_SLUG がある（{ans.get('PLAN_SLUG')}）")
    for ex, doc in (("browser-game", "SPEC.md"), ("contract-review", "BRIEF.md"), ("expense-check-skill", "PLAYBOOK.md")):
        o, r = setup_into(tmp, json.loads((ROOT / "_examples" / "answers" / f"{ex}.json").read_text(encoding="utf-8")), f"t3-{ex}")
        d = pdir(o)
        ok(r.returncode == 0 and d != o and d.name.split("_")[1] == json.loads(
            (ROOT / "_examples" / "answers" / f"{ex}.json").read_text(encoding="utf-8"))["PLAN_SLUG"]
           and all((d / n).is_file() for n in (doc, "PROGRESS.md", "KICKOFF.md"))
           and not any((o / n).exists() for n in (doc, "PROGRESS.md", "KICKOFF.md")),
           f"{ex}: 仕様・PROGRESS.md・KICKOFF.md が計画のフォルダにあり、直下にない")

    print("plans：doctor が 04_plans/README.md の表の崩れを NG にする（D19）")
    dr = tmp / "dr"
    shutil.copytree(ROOT, dr, ignore=shutil.ignore_patterns(".git", ".work", "__pycache__"))
    git(dr, "init", "-q")
    ok(run(dr / "_tools" / "setup.py", "--answers", ROOT / "_examples" / "answers" / "browser-game.json").returncode == 0, "（準備）作業用コピーで setup")
    def doc_ng(root):
        o = subprocess.run([sys.executable, str(root / "_tools" / "doctor.py"), "--root", str(root)], capture_output=True, text=True).stdout
        return [l.strip() for l in o.splitlines() if l.startswith("  NG")]
    base_ng = doc_ng(dr)
    ok(len(base_ng) == 1 and "合格条件の点検" in base_ng[0], f"表が正しければ、NG は合格条件の点検の 1 件だけ {base_ng}")
    rd = dr / "04_plans" / "README.md"
    good = rd.read_text(encoding="utf-8")
    pf = pdir(dr).name
    breaks = {"列が足りない行": good + "| 壊れた行 | build |\n",
              "状態が不正": good.replace("| 進行中 |", "| 完了 |"),
              "フォルダ名が規則違反": good.replace(pf, "BadName"),
              "フォルダが実在しない": good.replace(pf, "200101_ghost_v0-1-0"),
              "進行中が 2 つ": good + "| 261207_second_v0-1-0 | build | 進行中 | 2026-12-07 | 二つ目 |\n",
              "進行中がない": good.replace("| 進行中 |", "| 締め |")}
    for tag, body in breaks.items():
        rd.write_text(body, encoding="utf-8")
        ng = doc_ng(dr)
        ok(len(ng) > len(base_ng), f"表の点検：{tag}で NG が増える（{len(ng)} 件）")
    rd.write_text(good, encoding="utf-8")
    ok(len(doc_ng(dr)) == 1, "表を元に戻すと NG は 1 件に戻る")

    print("plans：承認待ちの間、doctor は仕様の点検を注意にとどめ、承認の後は点検に戻る（D12）")
    ok(run(dr / "_tools" / "cycle.py", "close", "--apply").returncode == 0 and run(dr / "_tools" / "cycle.py", "start").returncode == 0,
       "（準備）close --apply と start で承認待ちの計画を作る")
    o = subprocess.run([sys.executable, str(dr / "_tools" / "doctor.py"), "--root", str(dr)], capture_output=True, text=True).stdout
    ok("計画は承認待ち" in o and not doc_ng(dr), f"承認待ち：「注意 計画は承認待ち」が出て、NG は 0 件 {doc_ng(dr)}")
    pl_ = pdir(dr) / "PLAN.md"
    pl_.write_text(re.sub(r"\[要記入[^\]]*\]", "記入済み 1（確認：試し）", pl_.read_text(encoding="utf-8")), encoding="utf-8")
    ok(run(dr / "_tools" / "plans.py", "approve", "--root", dr).returncode == 0 and not doc_ng(dr),
       f"承認の後は、仕様のファイルの点検に戻り、記入済みなら NG は 0 件 {doc_ng(dr)}")

    print("plans：harvest の「テンプレートか」の判定と、adopt の配布一覧")
    sys.path.insert(0, str(TOOLS))
    import harvest
    h1 = git_repo(tmp / "h1", {"04_plans/README.md": (ROOT / "04_plans" / "README.md").read_text(encoding="utf-8")})
    ok(harvest.is_template(h1), "計画の行がない（表が空）→ テンプレート")
    run(TOOLS / "plans.py", "new", "--slug", "x", "--date", "261206", "--root", h1)
    ok(not harvest.is_template(h1), "計画の行がある → テンプレートではない")
    h2 = git_repo(tmp / "h2", {"SPEC.md": "# s\n"})
    ok(not harvest.is_template(h2), "旧い構成（直下に仕様）→ テンプレートではない（互換）")
    adopt_src = (TOOLS / "adopt.py").read_text(encoding="utf-8")
    ok('"04_plans/README.md"' in adopt_src and (ROOT / "04_plans" / "README.md").is_file(), "adopt の配布一覧に 04_plans/README.md がある")


def t_checks(tmp):
    sample = ROOT / "_examples" / "craft-sample"
    print("checks：正例で合格する")
    ok(run(TOOLS / "check_cases.py", sample / "cases.csv").returncode == 0, "見本の cases.csv")
    ok(run(TOOLS / "check_skill.py", sample / "invoice-check").returncode == 0, "見本のスキル invoice-check")
    skills = sorted((ROOT / ".claude" / "skills").iterdir())
    r = run(TOOLS / "check_skill.py", *skills)
    ok(r.returncode == 0, f"テンプレートのスキル {len(skills)} 個" + ("" if r.returncode == 0 else f"（{r.stdout.strip()[-160:]}）"))
    good_spec = "## 合格条件\n1. 30fps を保つ（確認：計測スクリプト）\n2. 起動まで 3 秒以内\n"
    (tmp / "SPEC.md").write_text(good_spec, encoding="utf-8")
    ok(run(TOOLS / "check_spec.py", tmp / "SPEC.md").returncode == 0, "check_spec：記入済みの仕様")

    print("checks：負例で不合格になる")
    head = "id,kind,input,expected,result,evidence,note\n"
    neg_cases = {
        "負例がない": "C-1,正例,a,b,合格,,\n",
        "未実行がある": "C-1,正例,a,b,未実行,,\nC-2,負例,a,b,合格,,\n",
        "不合格がある": "C-1,正例,a,b,不合格,,\nC-2,負例,a,b,合格,,\n",
        "kind の誤り": "C-1,ふつう,a,b,合格,,\nC-2,負例,a,b,合格,,\n",
        "id の重複": "C-1,正例,a,b,合格,,\nC-1,負例,a,b,合格,,\n",
        "証拠のパスがない": "C-1,正例,a,b,合格,evals/none.md,\nC-2,負例,a,b,合格,,\n",
        "0 件": "",
    }
    for name, body in neg_cases.items():
        p = tmp / f"cases-{len(name)}-{abs(hash(name)) % 997}.csv"
        p.write_text(head + body, encoding="utf-8")
        ok(run(TOOLS / "check_cases.py", p).returncode == 1, f"check_cases：{name}")
    p = tmp / "cases-pending.csv"
    p.write_text(head + "C-1,正例,a,b,未実行,,\nC-2,負例,a,b,合格,,\n", encoding="utf-8")
    ok(run(TOOLS / "check_cases.py", p, "--allow-pending").returncode == 0, "check_cases：--allow-pending では未実行を警告にとどめる（正例）")

    neg_skills = {
        "frontmatter がない": "# 見出しだけ\n",
        "description がない": "---\nname: s1\n---\n本文\n",
        "name が不正": "---\nname: My_Skill\ndescription: 「試して」と言われたときに使う、試しのスキルの説明文です。\n---\n",
        "参照が切れている": "---\nname: s1\ndescription: 「試して」と言われたときに使う、試しのスキルの説明文です。\n---\n[基準](references/none.md)\n",
        "未記入が残る": "---\nname: s1\ndescription: 「試して」と言われたときに使う、試しのスキルの説明文です。\n---\n[要記入: 手順]\n",
    }
    for i, (name, body) in enumerate(neg_skills.items()):
        d = tmp / f"skill{i}" / "s1"
        d.mkdir(parents=True)
        (d / "SKILL.md").write_text(body, encoding="utf-8")
        ok(run(TOOLS / "check_skill.py", d).returncode == 1, f"check_skill：{name}")
    d = tmp / "skill-empty" / "s1"
    d.mkdir(parents=True)
    ok(run(TOOLS / "check_skill.py", d).returncode == 1, "check_skill：SKILL.md がない")

    for name, body in {"未記入が残る": "## 合格条件\n1. [要記入: 合格条件]\n",
                       "数値も確かめ方もない": "## 合格条件\n1. 動きが滑らかである\n",
                       "11 個ある": "## 合格条件\n" + "".join(f"{i}. {i} 秒以内\n" for i in range(1, 12))}.items():
        p = tmp / "neg" / f"{abs(hash(name)) % 997}" / "SPEC.md"
        p.parent.mkdir(parents=True)
        p.write_text(body, encoding="utf-8")
        ok(run(TOOLS / "check_spec.py", p).returncode == 1, f"check_spec：{name}")


def copy_template(dest):
    """テンプレートの仕組みだけを一時フォルダに写す（試しのプロジェクト）。"""
    for d in ("_tools", "_templates", "_examples/hearing"):
        shutil.copytree(ROOT / d, dest / d)
    for d in ("02_conversations", "05_evals", "04_plans", "06_handoff"):
        (dest / d).mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / d / "README.md", dest / d / "README.md")
    return dest


def t_cycle(tmp):
    proj = copy_template(tmp / "proj")
    T = proj / "_tools"
    af = tmp / "a.json"
    af.write_text(json.dumps(base_answers("craft", "new"), ensure_ascii=False), encoding="utf-8")
    ok(run(T / "setup.py", "--answers", af).returncode == 0, "cycle：試しのプロジェクトを setup する")
    r1 = run(T / "conv.py", "new", "first-talk", "--title", "最初の会話", "--date", "0101")
    run(T / "conv.py", "add", "--q-title", "質問 1", "--q", "目印の質問 ZQX", "--a", "回答")
    r2 = run(T / "conv.py", "new", "keep-talk", "--date", "0101")
    ok(r1.returncode == 0 and r2.returncode == 0, "cycle：会話の記録を 2 件作る")
    (proj / "05_evals" / "0101-01_run").mkdir()
    (proj / "05_evals" / "0101-01_run" / "README.md").write_text("実行の記録\n", encoding="utf-8")
    cases = proj / "05_evals" / "cases.csv"
    cases.write_text("id,kind,input,expected,result,evidence,note\n"
                     "C-01,正例,a,b,合格,0101-01_run/README.md,\n"
                     "C-02,境界,a,b,合格,05_evals/0101-01_run/README.md,\n"
                     "C-03,負例,a,止まる,合格,0101-01_run/README.md,\n", encoding="utf-8")
    ok(run(T / "check_cases.py", cases).returncode == 0, "cycle：締める前の cases.csv が合格")

    print("handoff：メモの作成と最新の検索")
    ok(run(T / "handoff.py", "latest").returncode == 1, "メモがないと latest は止まる（負例）")
    ok(run(T / "handoff.py", "new", "Bad Topic").returncode == 1, "話題に空白や大文字があると止まる（負例）")
    h1 = run(T / "handoff.py", "new", "first", "--date", "0101")
    h2 = run(T / "handoff.py", "new", "second", "--date", "0101")
    ok(h1.stdout.strip() == "06_handoff/0101-01_first.md" and h2.stdout.strip() == "06_handoff/0101-02_second.md"
       and (proj / h2.stdout.strip()).read_text(encoding="utf-8") == (proj / "_templates" / "_HANDOFF.md").read_text(encoding="utf-8"),
       "new が連番のメモをひな形から作る")
    ok(run(T / "handoff.py", "latest").stdout.strip() == "06_handoff/0101-02_second.md", "latest が最新（同日は連番の大きいほう）を返す")

    print("cycle：試し（--apply なし）では何も変えない")
    snap = lambda: sorted((p.relative_to(proj).as_posix(), p.read_bytes()) for p in proj.rglob("*") if p.is_file())
    before = snap()
    r = run(T / "cycle.py", "close")
    ok(r.returncode == 0 and before == snap(), "close の試しでファイルが変わらない")

    print("cycle：--apply で今の計画を締める（会話・引き継ぎ・評価の記録は移さない）")
    pf = pdir(proj)
    first = pf.name
    cases_before = cases.read_bytes()
    r = run(T / "cycle.py", "close", "--apply")
    ok(r.returncode == 0, "close --apply が通る" + (f"（{r.stderr.strip()[:120]}）" if r.returncode else ""))
    rows = run(T / "plans.py", "list", "--root", proj).stdout.splitlines()
    ok(len(rows) == 1 and rows[0].startswith("締め"), f"表は 1 行で状態が「締め」 {rows}")
    ok((pf / "cases-result.csv").exists() and (pf / "cases-result.csv").read_bytes() == cases_before, "cases.csv の写しが cases-result.csv として計画のフォルダに残る（締めた時点のまま）")
    ok((pf / "PLAYBOOK.md").exists() and (pf / "PROGRESS.md").exists(), "締めた計画のフォルダの仕様・PROGRESS.md はそのまま")
    ok((proj / "02_conversations" / "0101-01_first-talk.md").exists() and (proj / "02_conversations" / "0101-02_keep-talk.md").exists(),
       "会話の記録は移らない（直下に残る）")
    ok((proj / "06_handoff" / "0101-02_second.md").exists() and (proj / "05_evals" / "0101-01_run" / "README.md").exists(),
       "引き継ぎのメモと評価の実行記録は移らない")
    ok(not (proj / "04_logs").exists(), "04_logs/ は作らない（この版では使わない）")  # cpt-legacy
    h3 = run(T / "handoff.py", "new", "after", "--date", "0101")
    ok(h3.stdout.strip() == "06_handoff/0101-03_after.md", f"メモの番号は続く（{h3.stdout.strip()}）")
    (proj / "06_handoff" / "0101-03_after.md").unlink()
    body = cases.read_text(encoding="utf-8")
    ok(body.count("未実行") == 3 and "合格" not in body.replace("前の版 v0-1-0: 合格", "") and "前の版 v0-1-0" in body,
       "直下の cases.csv は未実行に戻り、前の版の結果は note に残る")
    r = run(T / "check_cases.py", cases)
    ok(r.returncode == 1 and "証拠のパスがない" not in r.stdout, "直下は「未実行」で止まり、消えた証拠のパスでは落ちない")
    ok(run(T / "cycle.py", "close", "--apply").returncode == 1, "進行中の計画がないと close は止まる（負例）")
    r = run(T / "conv.py", "show", "0101-01", "1")
    ok(r.returncode == 0 and "ZQX" in r.stdout, "会話の記録は、締めた後も conv.py show で引ける")

    print("cycle：次の計画を承認待ちで始める（D12・D24）")
    r = run(T / "cycle.py", "start")
    ok(r.returncode == 0, "start が通る" + (f"（{r.stderr.strip()[:120]}）" if r.returncode else ""))
    nxt = pdir(proj)
    ok(nxt.name == first.replace("v0-1-0", "v0-1-1"), f"版の既定は末尾を 1 つ上げる（{nxt.name}）")
    rows = run(T / "plans.py", "list", "--root", proj).stdout.splitlines()
    ok(len(rows) == 2 and rows[0].startswith("締め") and rows[1].startswith("承認待ち"), f"前が「締め」、次が「承認待ち」 {[x.split(chr(0x3000))[0] for x in rows]}")
    plan = nxt / "PLAN.md"
    ptext = plan.read_text(encoding="utf-8") if plan.exists() else ""

    def section(text, title):
        m = re.search(rf"^## (?:\d+\.\s*)?{title}[^\n]*\n(.*?)(?=^## |\Z)", text, re.M | re.S)
        return m.group(1).strip() if m else ""

    prev_rules = section((pf / "PLAYBOOK.md").read_text(encoding="utf-8"), "承認が必要な操作")
    ok("コミットの方針" in prev_rules and section(ptext, "承認が必要な操作") == prev_rules,
       "PLAN.md が、前の仕様の「承認が必要な操作」とコミットの方針を引き継ぐ")
    ok(plan.exists() and "{{" not in ptext and f"04_plans/{first}/" in ptext, "PLAN.md ができ、前の計画のフォルダを指す")
    pg = (nxt / "PROGRESS.md").read_text(encoding="utf-8") if (nxt / "PROGRESS.md").exists() else ""
    ok("計画づくり（承認待ち" in pg, "新しい計画のフォルダに PROGRESS.md ができ、現在地が承認待ちになる")
    ok(not (nxt / "PLAYBOOK.md").exists(), "承認の前は、仕様のファイルがない")
    ok(run(T / "cycle.py", "start").returncode == 1, "承認待ちがあると start は止まる（負例）")
    ok(run(T / "cycle.py", "close", "--apply").returncode == 1, "承認待ちの計画は close できない（負例）")
    r = run(T / "status.py", "--root", proj)
    ok(r.returncode == 0 and r.stdout.splitlines()[0].startswith("仕様：承認待ち（04_plans/") and "PLAN.md" in r.stdout.splitlines()[0],
       f"status の 1 行目が「承認待ち」 {r.stdout.splitlines()[:1]}")

    print("cycle：承認（plans.py approve。D25）")
    r = run(T / "plans.py", "approve", "--root", proj)
    ok(r.returncode == 1 and "未記入" in r.stderr + r.stdout and plan.exists(), "未記入が残る PLAN.md は承認できない（負例）")
    plan.write_text(re.sub(r"\[要記入[^\]]*\]", "記入済み 1（確認：試し）", ptext), encoding="utf-8")
    r = run(T / "plans.py", "approve", "--root", proj)
    spec = nxt / "PLAYBOOK.md"
    ok(r.returncode == 0 and spec.exists() and not plan.exists(), "approve で PLAN.md が同じフォルダの仕様のファイル（PLAYBOOK.md）になる" + (f"（{r.stderr.strip()[:100]}）" if r.returncode else ""))
    rows = run(T / "plans.py", "list", "--root", proj).stdout.splitlines()
    ok(len(rows) == 2 and rows[0].startswith("締め") and rows[1].startswith("進行中"), "承認の後は、次の計画が「進行中」")
    ok(f"承認済み（{datetime.date.today().isoformat()}）" in spec.read_text(encoding="utf-8"), "承認の状態の表に承認の日が入る")
    ok(section(spec.read_text(encoding="utf-8"), "承認が必要な操作") == prev_rules, "承認の後の仕様にも、承認の決まりが残る")
    pg2 = (nxt / "PROGRESS.md").read_text(encoding="utf-8")
    ok("承認待ち" not in pg2 and "進行中（承認済み" in pg2 and "最初のマイルストーンに着手" in pg2, "承認の後、PROGRESS.md の現在地が「進行中」に直る")
    ok(run(T / "check_spec.py").returncode == 0, "check_spec（引数なし）が、承認された PLAN.md の 6 節の合格条件を読んで合格する")
    ok(run(T / "plans.py", "approve", "--root", proj).returncode == 1, "承認待ちがないと approve は止まる（負例）")

    print("cycle：評価をやり直さずに締め直す／版の上げ方")
    r = run(T / "cycle.py", "close", "--apply")
    ok(r.returncode == 0 and cases.read_text(encoding="utf-8").count("前の版 v0-1-0: 合格") == 3,
       "評価をやり直さずに締め直しても、直下の cases.csv の前の版への参照は消えない")
    r = run(T / "cycle.py", "start", "--minor")
    ok(r.returncode == 0 and pdir(proj).name == first.replace("v0-1-0", "v0-2-0"), f"--minor は中の番号を上げる（{pdir(proj).name}）")
    sys.path.insert(0, str(TOOLS))
    import plans as pl
    ok([pl.next_version("v0-1-9"), pl.next_version("v0-1-9", "minor"), pl.next_version("v0-1-9", "major")] == ["v0-1-10", "v0-2-0", "v1-0-0"],
       "next_version：末尾・中・上")
    try:
        pl.next_version("0.1.0")
        bad = False
    except ValueError:
        bad = True
    ok(bad, "next_version：形が違う版は止まる（負例）")


def t_adopt(tmp):
    tgt = tmp / "existing"
    (tgt / ".claude" / "skills" / "cpt-verify").mkdir(parents=True)
    keep = {"CLAUDE.md": "# 既存のルール\n- テストは pytest\n", "README.md": "# 既存の README\n",
            ".claude/settings.json": json.dumps({"permissions": {"allow": ["Bash(pytest*)"]}}),
            ".claude/skills/cpt-verify/SKILL.md": "---\nname: cpt-verify\ndescription: 既存の同名スキル\n---\n",
            ".gitignore": "node_modules/\n", ".claude/hooks/config.json": '{"record_check": "off"}'}
    for f, body in keep.items():
        (tgt / f).parent.mkdir(parents=True, exist_ok=True)
        (tgt / f).write_text(body, encoding="utf-8")
    snap = {f: (tgt / f).read_text(encoding="utf-8") for f in keep}

    print("adopt：試し（--apply なし）では何も変えない")
    r = run(TOOLS / "adopt.py", "--target", tgt)
    files = sorted(p.relative_to(tgt).as_posix() for p in tgt.rglob("*") if p.is_file())
    ok(r.returncode == 0 and files == sorted(keep), "試しでファイルが増えない")

    print("adopt：--apply --link")
    r = run(TOOLS / "adopt.py", "--target", tgt, "--apply", "--link")
    ok(r.returncode == 0, "adopt.py --apply が通る" + (f"（{r.stderr.strip()[:120]}）" if r.returncode else ""))
    for f in ("README.md", ".claude/settings.json", ".claude/skills/cpt-verify/SKILL.md", ".claude/hooks/config.json"):
        ok((tgt / f).read_text(encoding="utf-8") == snap[f], f"既存の {f} を上書きしない")
    claude = (tgt / "CLAUDE.md").read_text(encoding="utf-8")
    ok(claude.startswith(snap["CLAUDE.md"]) and "@CLAUDE.template.md" in claude, "既存の CLAUDE.md は残し、取り込みの 1 行だけ足す")
    gi = (tgt / ".gitignore").read_text(encoding="utf-8")
    ok(gi.startswith("node_modules/") and gi.count("node_modules/") == 1 and ".env" in gi, ".gitignore は足りない行だけ足す")
    ok("build/" not in gi and "*.mp4" not in gi and "build/" in r.stdout, ".gitignore に汎用の行（build/ など）は足さず、表示だけする")
    for f in ("CLAUDE.template.md", "HISTORY.md", "_tools/setup.py", "_templates/_PLAYBOOK.md",
              ".claude/skills/cpt-milestone/SKILL.md", ".claude/agents/reviewer.md", ".claude/settings.template.json",
              "04_plans/README.md", "_examples/hearing/questions.json",
              "00_references/README.md", "01_docs/README.md", "03_outputs/README.md"):
        ok((tgt / f).exists(), f"{f} を置く")
    ok("00_references/*" in gi and "!00_references/README.md" in gi, ".gitignore に 00_references/ の中身を無視する 2 行を足す")
    ok(not (tgt / "04_logs").exists(), "04_logs/ は置かない（この版では使わない）")  # cpt-legacy
    ok("足りないもの" in r.stdout, "既存の settings.json に足りない権限を表示する")
    for f in (".claude/hooks/session_start.py", ".claude/hooks/record_prompt.py", ".claude/hooks/check_record.py",
              ".claude/hooks/_hooklib.py", ".claude/publish-allow.txt", ".claude/skills/cpt-go/SKILL.md"):
        ok((tgt / f).exists(), f"{f} を置く")
    ok(not list((tgt / ".claude" / "hooks").rglob("*.pyc")), "フックの __pycache__ は写さない")
    ok(".work/" in gi.splitlines() and not any(".pending" in l or "_to_delete" in l for l in gi.splitlines()), ".gitignore に .work/ を足す（控えも写しも .work/ の下）")
    ok(all(w in r.stdout for w in ("hooks", "SessionStart", "check_record.py")), "既存の settings.json にフックの節がないと、足りないフックを案内する")
    r2 = run(TOOLS / "adopt.py", "--target", tgt, "--apply", "--link")
    ok(r2.returncode == 0 and (tgt / "CLAUDE.md").read_text(encoding="utf-8").count("@CLAUDE.template.md") == 1,
       "2 回目は何も重ねない（取り込みの行は 1 つのまま）")

    print("adopt：直した CLAUDE.template.md は、写しを残して新しくする")
    tf = tgt / "CLAUDE.template.md"
    tf.write_text(tf.read_text(encoding="utf-8") + "\n目印の追記 QQT\n", encoding="utf-8")
    r3 = run(TOOLS / "adopt.py", "--target", tgt, "--update")
    ok("上書き" in "".join(l for l in r3.stdout.splitlines() if "CLAUDE.template.md" in l and "注意" not in l), "試しの表示で、上書きすることが分かる")
    ok("消してよい" not in r3.stdout, "CLAUDE.md が取り込んでいる CLAUDE.template.md を「消してよい」と言わない")
    r3 = run(TOOLS / "adopt.py", "--target", tgt, "--update", "--apply")
    kept = list((tgt / ".work" / "backup").glob("adopt-backup-*/CLAUDE.template.md"))
    ok(r3.returncode == 0 and "QQT" not in tf.read_text(encoding="utf-8") and any("QQT" in k.read_text(encoding="utf-8") for k in kept),
       "上書きの前の写しが .work/backup/ に残る")

    print("adopt：テンプレートと同じ名前の別物があると止まる（負例）")
    for name, path, body in (("tools", "_tools/build.sh", "x\n"), ("history", "HISTORY.md", "# 自分の履歴\n")):
        c = tmp / f"clash-{name}"
        (c / path).parent.mkdir(parents=True, exist_ok=True)
        (c / path).write_text(body, encoding="utf-8")
        r = run(TOOLS / "adopt.py", "--target", c, "--apply")
        files = [p.relative_to(c).as_posix() for p in c.rglob("*") if p.is_file()]
        ok(r.returncode == 1 and files == [path], f"既存の {path} があると、何も置かずに止まる")

    print("adopt：プロジェクトの SPEC.md などは、作り直す前に写して残す")
    own = tmp / "own-spec"
    own.mkdir()
    for n in ("SPEC.md", "PROGRESS.md", "DECISIONS.md"):
        (own / n).write_text(f"# my {n}\n", encoding="utf-8")
    r = run(TOOLS / "adopt.py", "--target", own, "--apply")
    ok(r.returncode == 0 and "pre-setup" in r.stdout, "adopt が、もとからある SPEC.md などの扱いを表示する")
    af0 = tmp / "a0.json"
    af0.write_text(json.dumps(base_answers("build", "adopt"), ensure_ascii=False), encoding="utf-8")
    ok(run(own / "_tools" / "setup.py", "--answers", af0).returncode == 1, "--force なしの setup は止まる（負例）")
    r = run(own / "_tools" / "setup.py", "--answers", af0, "--force")
    bks = sorted(own.glob("04_plans/*/pre-setup-*"))
    ok(r.returncode == 0 and bool(bks) and all((bks[0] / n).exists() and (bks[0] / n).read_text(encoding="utf-8") == f"# my {n}\n"
                                                for n in ("SPEC.md", "PROGRESS.md")),
       "--force の setup は、上書きする前の SPEC.md・PROGRESS.md を計画のフォルダの pre-setup-*/ に写す")
    ok((own / "DECISIONS.md").read_text(encoding="utf-8") == "# my DECISIONS.md\n", "DECISIONS.md は上書きしない")

    print("adopt：入れた後に setup（始め方＝後付け）が通る")
    af = tmp / "a.json"
    af.write_text(json.dumps(base_answers("build", "adopt"), ensure_ascii=False), encoding="utf-8")
    r = run(tgt / "_tools" / "setup.py", "--answers", af)
    ok(r.returncode == 0 and "## 今の状態（後付け）" in (pdir(tgt) / "SPEC.md").read_text(encoding="utf-8"),
       "後付けの SPEC.md ができる")
    ok(run(TOOLS / "adopt.py", "--target", ROOT).returncode == 1, "テンプレートそのものには入れない（負例）")

    print("adopt：テンプレートに git の履歴がないと、直したかを判定しないと知らせる")
    nogit = tmp / "tpl-nogit"
    shutil.copytree(ROOT, nogit, ignore=shutil.ignore_patterns(".git", "__pycache__", ".work"))
    old2 = tmp / "old2"
    copy_template(old2)
    (old2 / "_tools" / "setup.py").write_text("# 古い版\n", encoding="utf-8")
    r = run(nogit / "_tools" / "adopt.py", "--target", old2, "--update")
    ok(r.returncode == 0 and "判定できません" in r.stdout and "※プロジェクトで直した可能性" not in r.stdout,
       "履歴がないときは印を付けず、判定できないことを知らせる")
    src_repo = git_repo(tmp / "tpl-src", {"a": "1\n"})
    for n in ("2", "3"):
        (src_repo / "a").write_text(n + "\n", encoding="utf-8")
        git(src_repo, "add", "-A"); git(src_repo, "commit", "-q", "-m", n)
    shallow = tmp / "tpl-shallow"
    subprocess.run(["git", "clone", "-q", "--depth", "2", f"file://{src_repo}", str(shallow)], env={**os.environ, **GIT_ENV}, capture_output=True)
    shutil.copytree(ROOT, shallow, ignore=shutil.ignore_patterns(".git", "__pycache__", ".work"), dirs_exist_ok=True)
    r = run(shallow / "_tools" / "adopt.py", "--target", old2, "--update")
    ok(r.returncode == 0 and "判定できません" in r.stdout, "浅い clone のテンプレートも、判定できないと知らせる")

    print("adopt：--update で古い版の仕組みを新しくする")
    old = tmp / "old"
    copy_template(old)
    (old / "_tools" / "check_cases.py").unlink()
    (old / "_tools" / "setup.py").write_text("# 古い版\n", encoding="utf-8")
    (old / "_tools" / "my_check.py").write_text("# プロジェクトで足した検査\n", encoding="utf-8")
    (old / "CLAUDE.md").write_text("# 古い版のルール\n", encoding="utf-8")
    (old / ".claude" / "skills" / "cpt-verify").mkdir(parents=True, exist_ok=True)
    (old / ".claude" / "skills" / "cpt-verify" / "SKILL.md").write_text("---\nname: cpt-verify\ndescription: 直した版\n---\n", encoding="utf-8")
    old_name = OLD_SKILLS[1]  # 旧い版のスキル（改名前の名前のフォルダ）
    (old / ".claude" / "skills" / old_name).mkdir(parents=True)
    (old / ".claude" / "skills" / old_name / "SKILL.md").write_text("---\nname: x\ndescription: 旧い版\n---\n", encoding="utf-8")
    shutil.rmtree(old / "05_evals")  # 旧い版の形：番号が違う名前のフォルダだけがある
    shutil.rmtree(old / "04_logs", ignore_errors=True)  # cpt-legacy
    (old / "04_evals").mkdir()
    (old / "05_logs").mkdir()
    (old / "_tools" / "check_spec.py").write_text((TOOLS / "check_spec.py").read_text(encoding="utf-8") + "\n", encoding="utf-8")
    # 印の検査は、実際のリポジトリの履歴に頼らない（ダウンロードした写しや浅い clone には履歴がない）。検査用に履歴つきのテンプレートを作る
    hist = tmp / "tpl-hist"
    shutil.copytree(ROOT, hist, ignore=shutil.ignore_patterns(".git", ".work", "__pycache__"))
    git(hist, "init", "-q"); git(hist, "add", "-A"); git(hist, "commit", "-q", "-m", "v1"); git(hist, "commit", "-q", "--allow-empty", "-m", "v2")
    r0 = run(hist / "_tools" / "adopt.py", "--target", old, "--update")
    marked = [l for l in r0.stdout.splitlines() if "プロジェクトで直した" in l]
    ok(any("_tools/setup.py" in l for l in marked), "--update の試し：直したファイルに印を付ける")
    ok(not any("check_cases.py" in l for l in marked), "--update：足りないファイルを足すだけのものに印は付けない")
    ok(not any("check_spec.py" in l for l in marked), "--update：改行の違いだけのファイルに印は付けない")
    ok(not (old / ".work" / "backup").exists(), "試しでは写しを作らない")
    table = [l for l in r0.stdout.splitlines() if "→" in l and "cpt-" + old_name in l]
    ok(bool(table) and "/" + old_name in table[0], f"旧い名前のスキルがあると、改名の対応表を出す {table[:1]}")
    ok(not any("cpt-" + OLD_SKILLS[6] in l and "→" in l for l in r0.stdout.splitlines()), "ない旧い名前は対応表に出さない")
    ok("git mv 04_evals 05_evals" in r0.stdout and "git mv 05_logs 04_logs" in r0.stdout, "旧い版のフォルダ名（04_evals・05_logs）があると、引き継ぎ方を案内する")  # cpt-legacy
    (old / "04_evals").rmdir()
    (old / "05_logs").rmdir()
    ok(not (old / "05_evals").exists(), "試しでは、新しい名前のフォルダを作らない")
    r = run(TOOLS / "adopt.py", "--target", old, "--update", "--link", "--apply")
    ok(r.returncode == 0 and "新しくしました" in r.stdout and "後付け" not in r.stdout.splitlines()[-1],
       "adopt.py --update --apply が通り、セットアップのやり直しを案内しない")
    ok((old / "_tools" / "setup.py").read_text(encoding="utf-8") == (TOOLS / "setup.py").read_text(encoding="utf-8")
       and (old / "_tools" / "check_cases.py").exists(), "テンプレートが持つファイルは新しくなり、足りないものは足される")
    ok((old / "_tools" / "my_check.py").exists(), "プロジェクトで足したファイルは消さない")
    bk = sorted((old / ".work" / "backup").glob("adopt-backup-*/_tools/setup.py"))
    ok(bool(bk) and bk[0].read_text(encoding="utf-8") == "# 古い版\n", "--update --apply：上書き前の写しを .work/backup/adopt-backup-*/ に残す")
    ok((old / "CLAUDE.md").read_text(encoding="utf-8") == "# 古い版のルール\n", "--update では CLAUDE.md に取り込みの行を足さない")
    ok("直した版" in (old / ".claude" / "skills" / "cpt-verify" / "SKILL.md").read_text(encoding="utf-8")
       and "中身が違う" in r.stdout, "直した同名のスキルは上書きせず、違いを表示する")
    ok((old / ".claude" / "skills" / old_name / "SKILL.md").exists() and (old / ".claude" / "skills" / ("cpt-" + old_name) / "SKILL.md").exists(),
       "旧い名前のフォルダは消さず、新しい名前のスキルを足す")


def gi_file(out, rel="03_outputs"):
    p = out / rel / ".gitignore"
    return p.read_text(encoding="utf-8") if p.exists() else None


def t_gitignore(tmp):
    """成果物の .gitignore: 選び方（複製元優先／言語別／テンプレート）、置き場所、作り直し、ネット失敗。"""
    print("成果物の .gitignore")
    os.environ["GITIGNORE_OFFLINE"] = "1"  # 試しはネットを使わない（同梱の写しで通る）
    # 12 通りのセットアップで、どれも .gitignore ができる（外に作るもの以外）
    for kind in KINDS:
        for mode in MODES:
            out, r = setup_into(tmp, base_answers(kind, mode), f"s-{kind}-{mode}")
            g = gi_file(out)
            ok(r.returncode == 0 and g is not None and ".env" in g and "secrets/" in g,
               f"{kind}/{mode}: 03_outputs/.gitignore ができ、秘密の行がある")
    # 制作 + 言語 → github/gitignore の言語別 + 補完
    a = base_answers("build", "new")
    a.update(TARGET_DIR="03_outputs/my-app/（別の git リポジトリ）", GI_LANGS="Python, TypeScript")
    out, r = setup_into(tmp, a, "lang")
    g = gi_file(out, "03_outputs/my-app") or ""
    ok("# ---- github/gitignore: Python" in g and "# ---- github/gitignore: Node" in g and "__pycache__/" in g
       and "node_modules" in g, "build + 言語: Python と Node の写しが入る（TARGET_DIR の説明書きは無視して my-app/ に作る）")
    ok(g.count(".env.*") == 1 and "# ---- テンプレートの補完: 秘密の情報" in g and "secrets/" in g,
       "テンプレートの補完が足され、すでにある行は重ならない")
    ok(gi_file(out) is None, "TARGET_DIR を指した場合、03_outputs/ の直下には作らない")
    # 言語が決まらない制作 → テンプレート。STACK の語から拾う／フォルダの中身から判定する
    a = base_answers("build", "new")
    a["STACK"] = "Rust と Three.js"
    out, _ = setup_into(tmp, a, "stack")
    g = gi_file(out) or ""
    ok("github/gitignore: Rust" in g and "github/gitignore: Node" in g, "STACK の語（Rust、Three.js）から言語を拾う")
    pr = tmp / "detect"
    (pr / "03_outputs" / "x").mkdir(parents=True)
    (pr / "03_outputs" / "x" / "go.mod").write_text("module x\n", encoding="utf-8")
    r = run(TOOLS / "gitignore.py", "--root", pr, "--dir", "03_outputs/x", "--kind", "build")
    ok("github/gitignore: Go" in (gi_file(pr, "03_outputs/x") or ""), f"フォルダの中身（go.mod）から言語を判定する {r.stdout.strip()[-60:]}")
    # 知的作業・専門作業は、言語を書いてもテンプレート（--langs の明示だけが上書き）
    a = base_answers("craft", "new")
    a.update(STACK="Python", GI_LANGS="Go")
    out, _ = setup_into(tmp, a, "craft")
    g = gi_file(out) or ""
    ok("github/gitignore" not in g and "# ---- テンプレート:" in g and "__pycache__/" in g, "craft: テンプレートの .gitignore（言語別は使わない）")
    # 複製して改造: 複製元の .gitignore を優先。なければ通常の選び方に戻る
    pr = tmp / "fork"
    (pr / "01_docs" / "orig").mkdir(parents=True)
    (pr / "01_docs" / "orig" / ".gitignore").write_text("build/\n.env\nonly-upstream.cache\n", encoding="utf-8")
    r = run(TOOLS / "gitignore.py", "--root", pr, "--dir", "03_outputs/fk", "--kind", "build", "--mode", "fork",
            "--upstream", "https://example.com/x/orig.git", "--langs", "Go")
    g = gi_file(pr, "03_outputs/fk") or ""
    ok("only-upstream.cache" in g and "github/gitignore" not in g and g.count("\n.env\n") == 1 and "secrets/" in g,
       "fork: 複製元の .gitignore を優先し、秘密の行の足りない分だけ補う（URL から 01_docs/orig を見つける）")
    r = run(TOOLS / "gitignore.py", "--root", pr, "--dir", "03_outputs/fk2", "--kind", "build", "--mode", "fork",
            "--upstream", "01_docs/none", "--langs", "Go")
    ok("github/gitignore: Go" in (gi_file(pr, "03_outputs/fk2") or "") and "見つからない" in r.stdout,
       "fork で複製元に .gitignore がなければ、言語別に戻る")
    leg = tmp / "fork-legacy"
    (leg / OLD_SRC / "orig").mkdir(parents=True)
    (leg / OLD_SRC / "orig" / ".gitignore").write_text("only-legacy.cache\n", encoding="utf-8")
    run(TOOLS / "gitignore.py", "--root", leg, "--dir", "03_outputs/fk", "--kind", "build", "--mode", "fork",
        "--upstream", "https://example.com/x/orig.git", "--langs", "Go")
    ok("only-legacy.cache" in (gi_file(leg, "03_outputs/fk") or ""), "旧い版の資料のフォルダ（01_docs/ の旧名）にある複製元も見つける")  # cpt-legacy
    # 置き場所: 03_outputs/ の外・.. は作らない（作らないが、セットアップは成功）
    for t in ("このリポジトリそのもの", "src/app", "03_outputs/../x"):
        r = run(TOOLS / "gitignore.py", "--root", pr, "--dir", t, "--kind", "build")
        ok(not (pr / "src").exists() and not (pr / "x").exists() and not (pr / "このリポジトリそのもの").exists()
           and ("作りません" in r.stdout or "使えません" in r.stdout), f"置き場所が {t} のときは作らず、理由を出す")
    a = base_answers("build", "adopt")
    a["TARGET_DIR"] = "このリポジトリそのもの"
    out, r = setup_into(tmp, a, "self")
    ok(r.returncode == 0 and gi_file(out) is None and "作りません" in r.stdout, "TARGET_DIR が外のとき、セットアップは成功し、.gitignore は作らない")
    # すでにあれば作らない／--force は写してから作り直す
    r = run(TOOLS / "gitignore.py", "--root", pr, "--dir", "03_outputs/fk", "--langs", "Go")
    ok("作りません" in r.stdout and "only-upstream.cache" in (gi_file(pr, "03_outputs/fk") or ""), "すでにあるときは上書きしない")
    r = run(TOOLS / "gitignore.py", "--root", pr, "--dir", "03_outputs/fk", "--langs", "Go", "--kind", "build", "--force")
    bks = list((pr / ".work" / "backup").glob("pre-gitignore-*/**/.gitignore"))
    ok(len(bks) == 1 and "only-upstream.cache" in bks[0].read_text(encoding="utf-8")
       and "github/gitignore: Go" in (gi_file(pr, "03_outputs/fk") or ""), "--force は元の版を .work/backup/ に写してから作り直す")
    # ネットが使えないとき（取得の失敗）は同梱の写しに切り替わる。知らない言語はネットでも取れず、飛ばして続く
    env = {**os.environ, "GITIGNORE_OFFLINE": "0", "GITIGNORE_BASE_URL": "http://127.0.0.1:9/"}
    r = subprocess.run([sys.executable, TOOLS / "gitignore.py", "--root", pr, "--dir", "03_outputs/net", "--langs", "Rust,NoSuchLang"],
                       capture_output=True, text=True, env=env)
    g = gi_file(pr, "03_outputs/net") or ""
    ok("同梱の写し" in r.stdout and "取得に失敗" in r.stdout and "github/gitignore: Rust" in g and "NoSuchLang" in r.stdout
       and "NoSuchLang" not in g.replace("# ", ""), f"取得に失敗したら同梱の写しに切り替える。知らない言語は飛ばす {r.stdout.strip()[:80]}")
    # 置き場所の解析（説明書き・読点・ドット入りの名前・ファイル名）
    sys.path.insert(0, str(TOOLS))
    import gitignore as gi
    rr = Path("/r")
    cases = {"03_outputs/my.app/": "03_outputs/my.app", "03_outputs/site.com": "03_outputs/site.com",
             "03_outputs/x、別リポ": "03_outputs/x", "成果物は03_outputs/x": "03_outputs/x",
             "03_outputs/report.md": "03_outputs", "03_outputs/<名前>/（別）": "03_outputs",
             "03_outputs/a/b.docx": "03_outputs/a", "": "03_outputs"}
    bad = {t: gi.resolve_dir(rr, t)[0] for t, want in cases.items() if gi.resolve_dir(rr, t)[0] != rr / want}
    ok(not bad, f"TARGET_DIR の解析: {len(cases)} 通りが期待どおり {bad if bad else ''}")
    # 言語の拾い方: 誤検出しない／C# を拾う
    ok(gi.scan_stack("Next step: Python と Objective-C") == ["Python"] and gi.scan_stack("Unity と C#") == ["Unity", "VisualStudio"]
       and gi.scan_stack("Express で API を作る") == [], "STACK の語: Next step・Objective-C・Express を言語と誤検出せず、C# は拾う")
    # 言語別ファイルの否定の行（!.vscode/settings.json）を、補完の .vscode/ が打ち消さない
    pr = tmp / "vsc"
    r = run(TOOLS / "gitignore.py", "--root", pr, "--dir", "03_outputs/cs", "--langs", "csharp", "--offline")
    g = gi_file(pr, "03_outputs/cs") or ""
    ok("!.vscode/settings.json" in g and not any(l.strip() == ".vscode/" for l in g.splitlines()),
       "補完の .vscode/ が、言語別ファイルの否定の行を打ち消さない")
    # ヘッダーの「選び方」が、実際に使った方法と合う
    def head(args):
        pr2 = tmp / ("h" + str(abs(hash(tuple(args)))))
        run(TOOLS / "gitignore.py", "--root", pr2, "--dir", "03_outputs/h", "--offline", *args)
        return (gi_file(pr2, "03_outputs/h") or "").splitlines()[0]
    ok("テンプレートの .gitignore" in head(["--kind", "build"]) and "言語別" in head(["--kind", "knowledge", "--langs", "Python"])
       and "テンプレートの .gitignore" in head(["--kind", "craft"]) and "言語別" in head(["--kind", "build", "--langs", "Go"])
       and "_tools/gitignore.py" in head(["--kind", "build"]), "ヘッダーの選び方が、実際に使った方法と合う")
    # ネットから取れた場合（手元の HTTP サーバー）。同梱にない言語（Elixir）も取れる
    import http.server, threading
    www = tmp / "www"
    www.mkdir()
    (www / "Rust.gitignore").write_text("# from-net\n/target-net\n", encoding="utf-8")
    (www / "Elixir.gitignore").write_text("# elixir-net\n/_build-net\n", encoding="utf-8")

    class H(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *a, **k):
            super().__init__(*a, directory=str(www), **k)

        def log_message(self, *a):
            pass
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    env = {**os.environ, "GITIGNORE_OFFLINE": "0", "GITIGNORE_BASE_URL": f"http://127.0.0.1:{srv.server_port}/"}
    pr = tmp / "net-ok"
    r = subprocess.run([sys.executable, TOOLS / "gitignore.py", "--root", pr, "--dir", "03_outputs/n", "--langs", "Rust,Elixir"],
                       capture_output=True, text=True, env=env)
    srv.shutdown()
    g = gi_file(pr, "03_outputs/n") or ""
    ok("/target-net" in g and "/_build-net" in g and "同梱" not in r.stdout, f"ネットから取れたときは取った版を使う（同梱にない Elixir も） {r.stdout.strip()[:60]}")
    # 同梱の写しが主要言語ぶんそろっている
    ok(all((TPL_DIR / f"{n}.gitignore").exists() for n in ("Python", "Node", "Go", "Rust", "Java", "Swift")),
       "同梱の写しに主要言語がある")

# git を使う検査は、利用者の git の設定に左右されないよう、設定を無効にして名前とメールを渡して動かす
GIT_ENV = {"GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_SYSTEM": "/dev/null"}
GIT_OPTS = ["-c", "user.name=selftest", "-c", "user.email=selftest@example.invalid", "-c", "commit.gpgsign=false"]


def git(cwd, *args):
    return subprocess.run(["git", *GIT_OPTS, *args], cwd=cwd, env={**os.environ, **GIT_ENV},
                          capture_output=True, text=True)


def git_repo(path, files=None, commit=True):
    """path に git リポジトリを作る。files（相対パス: 中身）を書き、commit なら全部をコミットする。"""
    path.mkdir(parents=True, exist_ok=True)
    for rel, text in (files or {}).items():
        (path / rel).parent.mkdir(parents=True, exist_ok=True)
        (path / rel).write_text(text, encoding="utf-8")
    git(path, "init", "-q")
    if commit:
        git(path, "add", "-A")
        git(path, "commit", "-q", "-m", "init")
    return path


def doctor_section(root):
    """doctor.py --root <root> の「成果物のリポジトリ」の節の行。節がなければ None。"""
    r = subprocess.run([sys.executable, TOOLS / "doctor.py", "--root", root], capture_output=True, text=True,
                       env={**os.environ, **GIT_ENV})
    lines = r.stdout.splitlines()
    if "成果物のリポジトリ" not in lines:
        return None
    rest = lines[lines.index("成果物のリポジトリ") + 1:]
    sec = []
    for l in rest:
        if l and not l.startswith(" "):
            break
        sec.append(l)
    return sec


def sec_has(sec, mark, *words):
    return any(l.lstrip().startswith(mark) and all(w in l for w in words) for l in (sec or []))


def t_doctor(tmp):
    # 外側のリポジトリを作る。tracked があれば、その相対パスのファイルを先にコミットしてから、中を別リポジトリにする
    def project(name, child, ignore=None, tracked=False, child_commit=True):
        root = git_repo(tmp / name, {"README.md": "外側\n", ".gitignore": "" if tracked or ignore is None else ignore + "\n"})
        if tracked:
            (root / child).mkdir(parents=True, exist_ok=True)
            (root / child / "main.py").write_text("print(1)\n", encoding="utf-8")
            git(root, "add", "-A")
            git(root, "commit", "-q", "-m", "追跡")
            if ignore is not None:
                (root / ".gitignore").write_text(ignore + "\n", encoding="utf-8")
        git_repo(root / child, {"main.py": "print(1)\n"} if not tracked else None, commit=child_commit)
        if tracked:
            git(root / child, "add", "-A")
            git(root / child, "commit", "-q", "-m", "init")
        return root

    # 成果物のリポジトリの 2 つの形。それぞれで、追跡 → NG、.gitignore なし → NG、正しい形 → OK
    for label, child, ign in (("03_outputs/<名前>/.git", "03_outputs/app", "03_outputs/app/"),
                              ("03_outputs/.git", "03_outputs", "03_outputs/")):
        key = child.replace("/", "_")
        sec = doctor_section(project(f"trk-{key}", child, ignore=ign, tracked=True))
        ok(sec_has(sec, "NG", "追跡") and not sec_has(sec, "NG", ".gitignore"),
           f"{label}: 外側が中を追跡していたら NG（.gitignore に入れてあれば、それだけ）")
        sec = doctor_section(project(f"noi-{key}", child, ignore=None))
        ok(sec_has(sec, "NG", ".gitignore") and not sec_has(sec, "NG", "追跡"),
           f"{label}: 外側の .gitignore に入れていなければ NG（追跡していなければ、それだけ）")
        sec = doctor_section(project(f"good-{key}", child, ignore=ign))
        ok(sec is not None and sec_has(sec, "OK", child) and not any("NG" in l for l in sec),
           f"{label}: 正しい形では、この節が OK で NG がない")

    # 03_outputs/ の外の入れ子: gitlink で追跡 → 注意（NG にしない）／追跡していない → 別リポジトリと表示だけ
    root = git_repo(tmp / "outside", {"README.md": "外側\n", ".gitignore": "03_outputs/\n"}, commit=False)
    git_repo(root / "01_docs" / "x", {"a.txt": "a\n"})
    git_repo(root / "01_docs" / "y", {"b.txt": "b\n"})
    git(root, "add", "README.md", ".gitignore", "01_docs/x")
    git(root, "commit", "-q", "-m", "init")
    gl = git(root, "ls-files", "-s", "01_docs/x").stdout
    ok(gl.startswith("160000"), f"（準備）01_docs/x を外側が gitlink（160000）で追跡している: {gl.strip()[:40]}")
    sec = doctor_section(root)
    ok(sec_has(sec, "--", "注意", "01_docs/x") and not any("NG" in l for l in sec or ["NG"]),
       "01_docs/ の入れ子を gitlink で追跡 → 注意の行（行頭は --）が出て、NG にならない")
    ok(sec_has(sec, "--", "別リポジトリ", "01_docs/y") and not sec_has(sec, "--", "注意", "01_docs/y"),
       "追跡していない入れ子 → 「別リポジトリ：<パス>」と表示だけ")

    # 外側が git でないときは、この節は表示だけ（NG にしない）
    plain = tmp / "plain"
    git_repo(plain / "03_outputs" / "app", {"main.py": "print(1)\n"})
    sec = doctor_section(plain)
    ok(sec is not None and any("app" in l for l in sec) and not any("NG" in l for l in sec),
       "外側が git でないときは、成果物のリポジトリを表示するだけで、NG にしない")


RENAMED = "".join(f"line_{i} = {i}\n" for i in range(10))  # 名前を変えても git が同じファイルと見なせる長さ


def t_harvest(tmp):
    """harvest.py が、模擬のテンプレートの履歴を使って 5 つに分ける。"""
    tpl = git_repo(tmp / "tpl", {"_tools/a.py": "print('v1')\n", "_tools/b.py": "x = 1\n", "_tools/c.py": "y = 1\n",
                                 "_tools/old.py": RENAMED, "_tools/gone.py": "only in template\n",
                                 ".claude/agents/r.md": "---\nname: r\nmodel: opus\n---\nbody\n",
                                 "CLAUDE.md": "# rules\n- one\n", "HISTORY.md": "# history\n"})
    (tpl / "_tools/a.py").write_text("print('v2')\n", encoding="utf-8")
    git(tpl, "mv", "_tools/old.py", "_tools/new.py")
    (tpl / "_tools/new.py").write_text(RENAMED + "z = 2\n", encoding="utf-8")
    git(tpl, "add", "-A"); git(tpl, "commit", "-q", "-m", "v2")
    shutil.copy2(TOOLS / "harvest.py", tpl / "_tools" / "harvest.py") if (TOOLS / "harvest.py").exists() else None
    shutil.copy2(TOOLS / "plans.py", tpl / "_tools" / "plans.py")  # harvest.py は同じフォルダの plans.py を読む
    prj = tmp / "prj"
    shutil.copytree(tpl, prj, ignore=shutil.ignore_patterns(".git"))
    (prj / "SPEC.md").write_text("# SPEC\n", encoding="utf-8")
    (prj / "_tools/a.py").write_text("print('v1')\n", encoding="utf-8")                    # 古い
    (prj / "_tools/b.py").write_text("x = 1\ny = 2  # project fix\n", encoding="utf-8")   # 直した
    (prj / "_tools/c.py").write_bytes(b"y = 1  \r\n")                                        # 改行と行末だけ違う → 報告しない
    (prj / "_tools/new.py").write_text(RENAMED, encoding="utf-8")                 # 名前を変える前の版 → 古い
    (prj / "_tools/extra.py").write_text("extra\n", encoding="utf-8")                      # プロジェクトだけ
    (prj / "_tools/gone.py").unlink()                                                         # テンプレートだけ
    (prj / ".claude/agents/r.md").write_text("---\nname: r\nmodel: haiku\n---\nbody\n", encoding="utf-8")  # 設定の違い
    (prj / "CLAUDE.md").write_text("# rules\n- one\n- project rule\n", encoding="utf-8")     # 直した
    out = tmp / "report.md"
    r = run(TOOLS / "harvest.py", "--from", prj, "--template", tpl, "--out", out)
    ok(r.returncode == 0 and out.exists(), f"harvest.py が報告を書く {r.stderr.strip()[:80]}")
    rep = out.read_text(encoding="utf-8") if out.exists() else ""
    secs = {}
    for block in rep.split("\n## ")[1:]:
        head, _, body = block.partition("\n")
        secs[head.strip()] = re.findall(r"^- `([^`]+)`", body, re.M)
    def has(cls, rel):
        return any(x.split("（")[0] == rel for x in secs.get(cls, []))
    ok(has("古い", "_tools/a.py"), "過去の版と一致 → 古い")
    ok(has("古い", "_tools/new.py"), "名前を変える前の版と一致 → 古い（--follow）")
    ok(has("プロジェクトで直した", "_tools/b.py"), "どの版とも違う → プロジェクトで直した")
    ok(has("プロジェクトで直した", "CLAUDE.md") and "+- project rule" in rep, "CLAUDE.md に足したルール → 直した（差分つき）")
    ok(has("設定の違い", ".claude/agents/r.md"), "model: だけ違う → 設定の違い")
    ok(has("プロジェクトだけ", "_tools/extra.py"), "テンプレートにない → プロジェクトだけ")
    ok(has("テンプレートだけ", "_tools/gone.py"), "プロジェクトにない → テンプレートだけ")
    ok(not any("_tools/c.py" in x for v in secs.values() for x in v), "改行と行末の空白だけの違いは報告しない")
    ok(not any("harvest.py" in x for v in secs.values() for x in v), "同じファイルは報告しない")
    # プロジェクトの中の写しで、--template なしに動かすと止まる（プロジェクト自身をテンプレートとして比べない）
    r = run(prj / "_tools" / "harvest.py", "--from", prj) if (prj / "_tools" / "harvest.py").exists() else None
    ok(r is not None and r.returncode == 2 and "--template" in r.stderr, "プロジェクトの写しからは --template を求めて止まる")


GAME_MSG = """```text
06_handoff/1123-01_cycle4-m14c-hit-detection.md、SPEC.md、PROGRESS.md、PLAN-cycle4.md の順に読んでから、次をしてください。

やること：PLAN-cycle4.md の M14c（当たり判定を、刃の線分が相手の体のどこかに触れたら当たる、に変える）。引き継ぎメモの 5 の手順 1〜7 を、この順に 1 つずつ。
範囲：成果物 03_outputs/stickman-blade-duel/ の src/core.js、src/app.js（?debug=hit の表示のみ）、tests/、index.html（node build.mjs で作る）。このリポジトリの PROGRESS.md と DECISIONS.md の追記、02_conversations/ の記録。SPEC.md は触らない。
確かめ方：成果物のフォルダで NODE_PATH=$(npm root -g) node tests/run_all.mjs が全部合格。新しい検査は、旧判定の版や壊した版で不合格になることを確かめてから使う。見た目は画像を自分で開く。
コミット：成果物の中のリポジトリに、引き継ぎメモの 5 の (a)〜(d) の分け方で。git push、SPEC.md の変更、ファイルの削除はしない。
止まる場所：ai_strength の基準が、同じ方法で 2 回失敗したとき（調整の方針は判断が要る）。M14c が終わったとき（結果を報告し、続けるか引き継ぐかを確認する）。まだ M14d 以降には進まない。
```"""
FULL_MSG = """```text
このメモ、SPEC.md、PROGRESS.md の順に読んでから、次をしてください。

やること：M3 を進める。
範囲：src/ と tests/ だけ。
確かめ方：python3 -m unittest が全部合格。
コミットと承認：マイルストーンごとにコミット。git push は承認を待つ。
止まる場所：M3 が終わったとき。
```"""


def memo_text(msg, with_sec7=True):
    head = "# 引き継ぎメモ\n\n## 1. 先に結論\n3 行。\n\n## 6. 落とし穴\n- なし\n\n"
    return head + ("## 7. 次のセッションの最初のメッセージ\n" + msg + "\n" if with_sec7 else "")


def t_handoff(tmp):
    """handoff.py check が、7 節の枠の中の 6 項目を点検する。"""
    proj = copy_template(tmp / "proj")
    T = proj / "_tools"
    H = proj / "06_handoff"

    def check(name, text, *extra):
        f = tmp / name
        f.write_text(text, encoding="utf-8")
        r = run(T / "handoff.py", "check", f, *extra)
        return r, r.stdout + r.stderr

    r, o = check("full.md", memo_text(FULL_MSG))
    ok(r.returncode == 0, f"handoff：6 項目そろい → 合格 {o.strip()[:80]}")
    r, o = check("empty_scope.md", memo_text(FULL_MSG.replace("範囲：src/ と tests/ だけ。", "範囲：")))
    ok(r.returncode == 1 and "範囲" in o and "止まる場所" not in o, f"handoff：範囲が空 → 不合格で「範囲」だけが出る {o.strip()[:80]}")
    r, o = check("no_order.md", memo_text(FULL_MSG.replace("このメモ、SPEC.md、PROGRESS.md の順に読んでから、次をしてください。\n\n", "")))
    ok(r.returncode == 1 and "読む順" in o, f"handoff：読む順の行がない → 不合格 {o.strip()[:80]}")
    r, o = check("no_label.md", memo_text(FULL_MSG.replace("確かめ方：python3 -m unittest が全部合格。\n", "")))
    ok(r.returncode == 1 and "確かめ方" in o, f"handoff：確かめ方の行がない → 不合格 {o.strip()[:80]}")
    r, o = check("commit.md", memo_text(FULL_MSG.replace("コミットと承認：", "コミット：")))
    ok(r.returncode == 0, f"handoff：コミット：の書き方 → 合格 {o.strip()[:80]}")
    r, o = check("no_commit.md", memo_text(FULL_MSG.replace("コミットと承認：マイルストーンごとにコミット。git push は承認を待つ。\n", "")))
    ok(r.returncode == 1 and "コミット" in o, f"handoff：コミットの行がない → 不合格 {o.strip()[:80]}")
    ok("コミット：" in o, f"handoff：不合格の説明に、コミット：でもよいことが出る {o.strip()[:80]}")
    nextline = FULL_MSG.replace("範囲：src/ と tests/ だけ。", "範囲：\n  src/ と tests/ だけ。\n").replace("やること：M3 を進める。", "やること：\nM3 を進める。")
    r, o = check("nextline.md", memo_text(nextline))
    ok(r.returncode == 0, f"handoff：値を次の行に書く形 → 合格 {o.strip()[:80]}")
    r, o = check("blank_then_label.md", memo_text(FULL_MSG.replace("範囲：src/ と tests/ だけ。", "範囲：\n")))
    ok(r.returncode == 1 and "範囲" in o, f"handoff：ラベルだけで次の行がすぐ次のラベル → 不合格 {o.strip()[:80]}")
    r, o = check("no_sec7.md", memo_text(FULL_MSG, with_sec7=False))
    ok(r.returncode == 1 and "7 節" in o, f"handoff：7 節がない → 不合格（理由が出る） {o.strip()[:80]}")
    r, o = check("no_fence.md", memo_text(FULL_MSG.replace("```text\n", "").replace("\n```", "")))
    ok(r.returncode == 1 and "枠" in o, f"handoff：7 節に ```text の枠がない → 不合格（理由が出る） {o.strip()[:80]}")
    outside = memo_text(FULL_MSG.replace("範囲：src/ と tests/ だけ。", "範囲：")) + "\n## 8. 付録\n範囲：枠の外に書いても数えない\n"
    r, o = check("outside.md", outside)
    ok(r.returncode == 1 and "範囲" in o, f"handoff：枠の外の行は数えない → 不合格 {o.strip()[:80]}")
    r, o = check("game.md", memo_text(GAME_MSG))
    ok(r.returncode == 0, f"handoff：実物の game のメモの 7 節と同じ形 → 合格 {o.strip()[:80]}")
    r = run(T / "handoff.py", "check", TPL_DIR.parent / "_HANDOFF.md")
    o = r.stdout + r.stderr
    ok(r.returncode == 1 and "やること" in o and "範囲" in o, f"handoff：未記入のひな形 → 不合格 {o.strip()[:80]}")
    r = run(T / "handoff.py", "check", tmp / "nothing.md")
    ok(r.returncode == 1, "handoff：ファイルがない → 不合格（終了コード 1）")
    # 引数なし: 最新のメモを見る
    H.mkdir(exist_ok=True)
    (H / "0101-01_old.md").write_text(memo_text(FULL_MSG.replace("範囲：src/ と tests/ だけ。", "範囲：")), encoding="utf-8")
    (H / "0102-01_new.md").write_text(memo_text(FULL_MSG), encoding="utf-8")
    r = run(T / "handoff.py", "check")
    ok(r.returncode == 0 and "0102-01_new" in r.stdout, f"handoff：引数なしは最新のメモ（合格の新しい版）を見る {r.stdout.strip()[:80]}")
    (H / "0103-01_newest.md").write_text(memo_text(FULL_MSG, with_sec7=False), encoding="utf-8")
    r = run(T / "handoff.py", "check")
    o = r.stdout + r.stderr
    ok(r.returncode == 1 and "0103-01_newest" in o, f"handoff：引数なしで最新が不合格なら不合格 {o.strip()[:80]}")

STATUS_PROGRESS = """# PROGRESS.md — 試し

## 現在地
- 状態：M2 を実装中（2026-11-26）
- 次の一手（M2 の続き）：status.py の検査を書く
- 別の行：数えない

## 待ち
| 種類 | 内容 | いつから | どこで聞いたか |
|---|---|---|---|
| 承認 | git push | 2026-11-25 | 1126-01 Q3 |
| 判断 | 名前の付け方 | 2026-11-20 | 1120-02 Q1 |

## 仮の前提
（なし）
"""
NO_SETUP_MSG = "セットアップ前です。/cpt-setup-project から始めてください"


def status_lines(root, *extra):
    r = run(TOOLS / "status.py", "--root", root, *extra)
    return r, r.stdout.splitlines()


def hook_run(hook, stdin, env_extra=None, drop=("CLAUDE_PROJECT_DIR",), cwd=None):
    env = {k: v for k, v in os.environ.items() if k not in drop}
    env.update(env_extra or {})
    r = subprocess.run([sys.executable, str(hook)], input=stdin, capture_output=True, text=True, env=env, cwd=cwd)
    return r, r.stdout.splitlines()


def t_status(tmp):
    """status.py の 5 行と、SessionStart フック。"""
    print("status：セットアップ直後の PROGRESS.md（ひな形から）")
    p1, r = setup_into(tmp, base_answers("build", "new"), "p1")
    prog = (pdir(p1) / "PROGRESS.md").read_text(encoding="utf-8")
    ok("## 待ち" in prog and "| 種類 | 内容 | いつから | どこで聞いたか |" in prog
       and prog.index("## 待ち") < prog.index("## 仮の前提"), "status：PROGRESS のひな形に「## 待ち」の表が「## 仮の前提」の前にある")
    r, L = status_lines(p1)
    ok(r.returncode == 0 and len(L) == 5, f"status：5 行出て終了コード 0（{len(L)} 行）")
    ok(len(L) == 5 and "SPEC.md" in L[0] and "状態：セットアップ直後" in L[0], f"status：1 行目に仕様のファイルと状態 {L[:1]}")
    ok(len(L) == 5 and "次の一手" in L[1], f"status：2 行目に次の一手 {L[1:2]}")
    ok(len(L) == 5 and "なし" in L[2], f"status：引き継ぎメモがなければ「なし」 {L[2:3]}")
    ok(len(L) == 5 and "0 件" in L[3], f"status：待ちの表が空なら 0 件 {L[3:4]}")
    ok(len(L) == 5 and "git なし" in L[4], f"status：外側が git でなければ「git なし」 {L[4:5]}")

    print("status：待ち 2 行・括弧つきの次の一手・引き継ぎメモ")
    (pdir(p1) / "PROGRESS.md").write_text(STATUS_PROGRESS, encoding="utf-8")
    r, L = status_lines(p1)
    ok(len(L) == 5 and "2 件" in L[3] and "2026-11-20" in L[3] and "2026-11-25" not in L[3], f"status：待ち 2 件といちばん古い日 {L[3:4]}")
    ok(len(L) == 5 and "M2 を実装中" in L[0] and "別の行" not in L[0], f"status：状態の行 {L[:1]}")
    ok(len(L) == 5 and "status.py の検査を書く" in L[1] and "別の行" not in L[1], f"status：括弧つきの次の一手も拾う {L[1:2]}")
    (p1 / "06_handoff").mkdir()
    (p1 / "06_handoff" / "1126-01_old.md").write_text("x", encoding="utf-8")
    (p1 / "06_handoff" / "1127-02_new.md").write_text("x", encoding="utf-8")
    (p1 / "06_handoff" / "README.md").write_text("x", encoding="utf-8")
    r, L = status_lines(p1)
    ok(len(L) == 5 and "06_handoff/1127-02_new.md" in L[2], f"status：最新の引き継ぎメモのパス {L[2:3]}")
    (pdir(p1) / "PROGRESS.md").write_text(STATUS_PROGRESS.replace("2026-11-20", "来週").replace("2026-11-25", "2026-12-01"), encoding="utf-8")
    r, L = status_lines(p1)
    ok(len(L) == 5 and "2 件" in L[3] and "2026-12-01" in L[3], f"status：日付でない値は文字のまま比べる（日付より後）{L[3:4]}")

    print("status：未コミット（外側と、成果物のリポジトリの両方の形）")
    def project(name, inner):
        root, _ = setup_into(tmp, base_answers("build", "new"), name)
        (pdir(root) / "PROGRESS.md").write_text(STATUS_PROGRESS, encoding="utf-8")
        git_repo(root, {".gitignore": "03_outputs/\n"})
        git_repo(root / "03_outputs" / inner if inner else root / "03_outputs", {"a.txt": "a\n"})
        return root
    root = project("g-child", "app")
    (root / "03_outputs" / "app" / "new1.txt").write_text("1", encoding="utf-8")
    r, L = status_lines(root)
    ok(len(L) == 5 and "外側 0 件" in L[4] and "03_outputs/app 1 件" in L[4], f"status：03_outputs/<名前>/.git の未コミット 1 件 {L[4:5]}")
    (root / "memo.txt").write_text("m", encoding="utf-8")
    r, L = status_lines(root)
    ok(len(L) == 5 and "外側 1 件" in L[4], f"status：外側の未コミット 1 件 {L[4:5]}")
    root = project("g-whole", None)
    (root / "03_outputs" / "n1.txt").write_text("1", encoding="utf-8")
    (root / "03_outputs" / "n2.txt").write_text("2", encoding="utf-8")
    r, L = status_lines(root)
    ok(len(L) == 5 and "03_outputs 2 件" in L[4], f"status：03_outputs/.git の未コミット 2 件 {L[4:5]}")

    print("status：セットアップ前・壊れた PROGRESS")
    empty = tmp / "empty"
    empty.mkdir()
    r, L = status_lines(empty)
    ok(r.returncode == 0 and L == [NO_SETUP_MSG], f"status：セットアップ前は 1 行だけ {L[:2]}")
    bad = {"short_cols": STATUS_PROGRESS.replace("| 承認 | git push | 2026-11-25 | 1126-01 Q3 |", "| 承認 |"),
           "no_section": "# PROGRESS\n\n## 現在地\n- 状態：x\n",
           "no_file": None, "binary": b"\xff\xfe\x00\x01## \x80\x81\n- \xc3\x28\n", "empty": ""}
    for k, v in bad.items():
        q, _ = setup_into(tmp, base_answers("build", "new"), "bad-" + k)
        pf = pdir(q) / "PROGRESS.md"
        if v is None:
            pf.unlink()
        elif isinstance(v, bytes):
            pf.write_bytes(v)
        else:
            pf.write_text(v, encoding="utf-8")
        r, L = status_lines(q)
        ok(r.returncode == 0 and len(L) == 5 and "Traceback" not in r.stderr, f"status：壊れた PROGRESS（{k}）でも終了コード 0 で 5 行 {r.stderr.strip()[:60]}")
        if k in ("binary", "no_file"):
            ok(len(L) == 5 and "読めない" in L[0] and "読めない" in L[3], f"status：{k} は「読めない」と書く {L[:1]}")
        if k == "short_cols":
            ok(len(L) == 5 and "2 件" in L[3] and "2026-11-20" in L[3], f"status：列が足りない行も数える {L[3:4]}")
    r, L = status_lines(tmp / "nothing-here")
    ok(r.returncode == 0 and len(L) >= 1, f"status：フォルダがなくても終了コード 0 {L[:1]}")

    print("status：SessionStart フック")
    hk_src = ROOT / ".claude" / "hooks"
    if not ok((hk_src / "session_start.py").exists() and (hk_src / "config.json").exists(), "hook：session_start.py と config.json がある"):
        return
    proj, _ = setup_into(tmp, base_answers("build", "new"), "hk")
    (pdir(proj) / "PROGRESS.md").write_text(STATUS_PROGRESS, encoding="utf-8")
    shutil.copytree(TOOLS, proj / "_tools", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(hk_src, proj / ".claude" / "hooks", ignore=shutil.ignore_patterns("__pycache__"))
    hook = proj / ".claude" / "hooks" / "session_start.py"
    sin = json.dumps({"session_id": "x", "cwd": str(proj), "source": "startup"})
    r, L = hook_run(hook, sin, cwd=tmp)
    ok(r.returncode == 0 and len(L) == 6 and L[0] == "（起動時の点検）" and "2 件" in L[4], f"hook：入力 JSON の cwd で点検が 6 行（見出し + 5 行）出る {len(L)} 行 {r.stderr.strip()[:60]}")
    r, L = hook_run(hook, json.dumps({"cwd": str(tmp / "bogus")}), {"CLAUDE_PROJECT_DIR": str(proj)}, cwd=tmp)
    ok(r.returncode == 0 and len(L) == 6 and "M2 を実装中" in L[1], f"hook：環境変数 CLAUDE_PROJECT_DIR が cwd より優先 {L[1:2]}")
    r, L = hook_run(hook, "{{{ これは JSON ではない", cwd=tmp)
    ok(r.returncode == 0 and len(L) == 6, f"hook：壊れた JSON でも終了コード 0 で点検が出る（このファイルの 2 つ上）{len(L)} 行")
    r, L = hook_run(hook, "", cwd=tmp)
    ok(r.returncode == 0 and len(L) == 6, "hook：入力が空でも終了コード 0 で点検が出る")
    r, L = hook_run(hook, json.dumps({"cwd": str(tmp / "empty")}), cwd=tmp)
    ok(r.returncode == 0 and L[:1] == ["（起動時の点検）"], f"hook：cwd の先に status.py がなくても、見出しは出て終了コード 0 {L[:2]}")
    lone = tmp / "lone"
    (lone / ".claude" / "hooks").mkdir(parents=True)
    shutil.copy2(hook, lone / ".claude" / "hooks" / "session_start.py")
    r, L = hook_run(lone / ".claude" / "hooks" / "session_start.py", sin, {"CLAUDE_PROJECT_DIR": str(lone)}, cwd=tmp)
    ok(r.returncode == 0, "hook：status.py がないプロジェクトでも終了コード 0")
    cfg = proj / ".claude" / "hooks" / "config.json"
    c = json.loads(cfg.read_text(encoding="utf-8"))
    ok(c.get("session_status") == "on" and c.get("record_check") == "remind" and "_comment" in c, "hook：config.json の既定は session_status が on、record_check が remind")
    c["session_status"] = "off"
    cfg.write_text(json.dumps(c, ensure_ascii=False), encoding="utf-8")
    r, L = hook_run(hook, sin, cwd=tmp)
    ok(r.returncode == 0 and r.stdout == "", f"hook：config で session_status が off なら出力なし {r.stdout[:40]!r}")
    cfg.write_text("{壊れた", encoding="utf-8")
    r, L = hook_run(hook, sin, cwd=tmp)
    ok(r.returncode == 0 and len(L) == 6, "hook：config.json が壊れていても終了コード 0（既定の on で動く）")


def hook(proj, name, data, raw=None):
    """proj に写したフックを、Claude Code と同じように標準入力の JSON で動かす。"""
    env = {**os.environ, "CLAUDE_PROJECT_DIR": str(proj)}
    return subprocess.run([sys.executable, str(proj / ".claude" / "hooks" / name)], input=raw if raw is not None else json.dumps(data),
                          capture_output=True, text=True, env=env)


def t_hooks_wiring(tmp):
    """テンプレートの settings.json がフックを登録し、doctor がそれを確かめる。"""
    st = json.loads((ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))
    cmds = {ev: " ".join(h["command"] for g in groups for h in g["hooks"]) for ev, groups in st.get("hooks", {}).items()}
    for ev, script in (("SessionStart", "session_start.py"), ("UserPromptSubmit", "record_prompt.py"), ("Stop", "check_record.py")):
        ok(script in cmds.get(ev, "") and "${CLAUDE_PROJECT_DIR}" in cmds.get(ev, ""), f"settings.json の {ev} に {script}")
    def run_cmd(cmd, root, data):
        return subprocess.run(["sh", "-c", cmd], input=json.dumps(data), capture_output=True, text=True,
                              env={**os.environ, "CLAUDE_PROJECT_DIR": str(root)})
    empty = tmp / "no hooks"
    empty.mkdir()
    for ev, cmd in cmds.items():
        r = run_cmd(cmd, empty, {"session_id": "s", "cwd": str(empty), "prompt": "q"})
        ok(r.returncode == 0 and r.stdout == "", f"{ev}：フックのファイルがなくても終了コード 0（質問や終了を止めない） rc={r.returncode}")
    p, _ = setup_into(tmp, base_answers("build", "new"), "w1")
    shutil.copytree(ROOT / ".claude", p / ".claude", dirs_exist_ok=True)
    def doctor_hooks():
        r = subprocess.run([sys.executable, TOOLS / "doctor.py", "--root", p], capture_output=True, text=True)
        lines = r.stdout.splitlines()
        return lines[lines.index("フック") + 1:lines.index("フック") + 3] if "フック" in lines else []
    shutil.copytree(TOOLS, p / "_tools", dirs_exist_ok=True)
    r = run_cmd(cmds["SessionStart"], p, {"session_id": "s", "cwd": str(p), "source": "startup"})
    ok(r.returncode == 0 and "起動時の点検" in r.stdout, "settings.json のコマンドで、フックがそのまま動く")
    r = run_cmd(cmds["SessionStart"], p, {"session_id": "s", "cwd": str(tmp / "no hooks")})
    ok("仕様：04_plans/" in r.stdout and "SPEC.md" in r.stdout, "起動時の点検は、cwd がプロジェクトでなくても CLAUDE_PROJECT_DIR を使う")
    L = doctor_hooks()
    ok(bool(L) and L[0].lstrip().startswith("OK"), f"doctor：フックが登録されていれば OK {L[:1]}")
    (p / ".claude" / "settings.json").write_text('{"permissions": {}}', encoding="utf-8")
    L = doctor_hooks()
    ok(bool(L) and L[0].lstrip().startswith("--") and "check_record.py" in L[0], f"doctor：登録がなければ注意（NG にしない） {L[:1]}")


def t_hooks(tmp):
    """記録の控え（UserPromptSubmit）と、記録の漏れの確認（Stop）。"""
    hooks_src = ROOT / ".claude" / "hooks"
    def project(name, set_up=True, mode=None):
        if set_up:
            pr, _ = setup_into(tmp, base_answers("build", "new"), name)
        else:
            pr = tmp / name
            pr.mkdir()
        shutil.copytree(hooks_src, pr / ".claude" / "hooks", dirs_exist_ok=True)
        shutil.copytree(TOOLS, pr / "_tools", dirs_exist_ok=True)
        (pr / "02_conversations").mkdir(exist_ok=True)
        if mode:
            cfg = pr / ".claude" / "hooks" / "config.json"
            c = json.loads(cfg.read_text(encoding="utf-8")) if cfg.exists() else {}
            c["record_check"] = mode
            cfg.write_text(json.dumps(c), encoding="utf-8")
        return pr
    def stop(pr, sid="s1", active=False):
        r = hook(pr, "check_record.py", {"session_id": sid, "cwd": str(pr), "hook_event_name": "Stop", "stop_hook_active": active})
        return r, (json.loads(r.stdout) if r.stdout.strip() else {})
    def ask(pr, prompt="質問の原文です\n2 行目", sid="s1"):
        return hook(pr, "record_prompt.py", {"session_id": sid, "cwd": str(pr), "hook_event_name": "UserPromptSubmit", "prompt": prompt})
    def conv(pr, *args):
        return subprocess.run([sys.executable, str(pr / "_tools" / "conv.py"), *map(str, args)], cwd=pr, capture_output=True, text=True)

    print("hooks：控えと、記録の漏れ（remind）")
    pr = project("h1")
    r = ask(pr)
    pend = pr / ".work" / "pending" / "s1.json"
    ok(r.returncode == 0 and r.stdout == "" and pend.exists(), "UserPromptSubmit：控えを書き、標準出力は空")
    ok(pend.exists() and json.loads(pend.read_text(encoding="utf-8"))["prompt"] == "質問の原文です\n2 行目", "控えは原文のまま")
    r, o = stop(pr)
    ctx = o.get("hookSpecificOutput", {})
    ok(r.returncode == 0 and ctx.get("hookEventName") == "Stop" and "記録がまだ" in ctx.get("additionalContext", ""),
       "Stop：記録がなければ、Claude に 1 回促す（additionalContext）")
    r, o = stop(pr, active=True)
    ok(r.returncode == 0 and o == {}, "Stop：stop_hook_active が true なら何もしない（2 回は促さない）")
    r, o = stop(pr, active=False)
    ok(r.returncode == 0 and o == {}, "Stop：同じ質問で 2 回は促さない（stop_hook_active が false でも）")
    ask(pr)
    conv(pr, "new", "try", "--title", "試し")
    r, o = stop(pr)
    ok(o != {}, "Stop：conv.py new で作っただけの空の記録は、記録済みと数えない")
    (pr / "a.md").write_text("回答", encoding="utf-8")
    r = conv(pr, "add", "--q-title", "試し", "--a-file", pr / "a.md")
    rec = next((pr / "02_conversations").glob("*_try.md")).read_text(encoding="utf-8")
    ok(r.returncode == 0 and "質問の原文です\n2 行目" in rec and not pend.exists(), f"conv.py add：--q-file を省くと控えを使い、控えを消す {r.stderr.strip()[:60]}")
    r, o = stop(pr)
    ok(r.returncode == 0 and o == {}, "Stop：記録があれば何もしない")

    print("hooks：記録が控えより新しければ、控えを消す")
    ask(pr, "次の質問")
    import time as _t
    _t.sleep(0.05)
    conv(pr, "add", "--q-title", "手で", "--q", "次の質問", "--a", "回答")
    ok(pend.exists(), "（前提）--q で記録しても控えは残る")
    r, o = stop(pr)
    ok(o == {} and not pend.exists(), "Stop：控えより新しい記録があれば、何もせず控えを消す")

    print("hooks：conv.py add の控えが 0・2 件")
    r = conv(pr, "add", "--q-title", "なし", "--a", "回答")
    ok(r.returncode != 0 and "0 件" in r.stderr, "控えが 0 件なら止まり、--q-file を求める")
    ask(pr, "A", sid="s1"); ask(pr, "B", sid="s2")
    r = conv(pr, "add", "--q-title", "二つ", "--a", "回答")
    ok(r.returncode != 0 and "2 件" in r.stderr and (pr / ".work/pending/s2.json").exists(), "控えが 2 件なら止まり、控えは消さない")

    print("hooks：設定（notify・off）とセットアップ前、壊れた入力")
    pn = project("h2", mode="notify"); ask(pn)
    r, o = stop(pn)
    ok(r.returncode == 0 and "記録がまだ" in o.get("systemMessage", "") and "hookSpecificOutput" not in o, "notify：利用者に見せるだけ（systemMessage）")
    po = project("h3", mode="off"); ask(po)
    r, o = stop(po)
    ok(r.returncode == 0 and o == {}, "off：何もしない")
    pb = project("h4", set_up=False); ask(pb)
    r, o = stop(pb)
    ok(r.returncode == 0 and o == {} and not (pb / ".work/pending").exists(), "セットアップ前：控えも確認もしない")
    for name in ("record_prompt.py", "check_record.py"):
        r = hook(pr, name, None, raw="{壊れた")
        ok(r.returncode == 0 and r.stdout == "", f"{name}：壊れた入力でも終了コード 0・出力なし")
    old = pr / ".work/pending/old.json"
    old.parent.mkdir(exist_ok=True)
    old.write_text(json.dumps({"at": 1.0, "prompt": "古い"}), encoding="utf-8")
    stop(pr, sid="other")
    ok(not old.exists(), "1 日より古い控えは、どのセッションのものでも消す")


SEED_A = """# 手順書

1. 準備として、作業用のフォルダを用意する。
2. 設定のファイルを開いて、値を書き換える。
3. 保存してから、サービスを再起動する。
4. 動作を確認して、結果を記録する。

- 待ち時間は 30 秒で、再試行は 3 回までである。
- 画像は 120 px に縮小できる。
- 詳細は [別紙](other.md) を参照する。
- 費用は 4,500 円で、年間では 54,000 円になる。
- 月額の上限は 4,500 円までである。
"""
SEED_B = """# 補足

- 保持期間は 90 日で、延長はできる。
- 連絡先は [本文](../a.md) にある。
"""
SEED_KINDS = ("number", "small", "unit", "negation", "link", "step", "contradict")


def seed_item(file, kind, line, pre, value, post, mode_dir=False):
    return {"id": 1, "file": file, "kind": kind, "line": line, "anchor": pre + value + post, "anchor_at": len(pre),
            "original": "x", "seeded": value, "context": ""}


def seed_score(tmp, name, items, report, mode="file", threshold=None):
    """手で作った答えのファイルと報告を score に当て、項目ごとの検出（True／False）と終了コード、出力を返す"""
    key = {"seeded": [dict(it, id=n) for n, it in enumerate(items, 1)], "manual": [], "mode": mode}
    if mode == "dir":
        key["files"] = sorted({it["file"] for it in items})
    else:
        key["out"] = "seeded.md"
    kp, rp = tmp / f"{name}.key.json", tmp / f"{name}.report.md"
    kp.write_text(json.dumps(key, ensure_ascii=False), encoding="utf-8")
    rp.write_text(report, encoding="utf-8")
    args = ["score", "--key", kp, "--report", rp] + (["--threshold", str(threshold)] if threshold is not None else [])
    r = run(TOOLS / "seed_errors.py", *args)
    hits = [("  検出" in ln[:6]) for ln in r.stdout.splitlines() if ln.startswith(("  検出", "  見逃し"))]
    return hits, r.returncode, r.stdout


def t_seed(tmp):
    sd = TOOLS / "seed_errors.py"
    sample = ROOT / "_examples" / "ledger-sample" / "report.md"
    baseline = TOOLS / "selftest_baseline_seed.md"

    def load(p):
        try:
            return json.loads(Path(p).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    print("seed：既定の写しが、改修前に保存した基準と 1 バイトも違わない")
    out, kp = tmp / "d.md", tmp / "d.json"
    r = run(sd, "seed", "--in", sample, "--out", out, "--key", kp, "--seed", 42, "--n", 5)
    ok(r.returncode == 0 and out.exists() and baseline.exists() and out.read_bytes() == baseline.read_bytes(),
       "既定（--kinds なし）の写しが基準と同じバイト列")
    items = load(kp).get("seeded", [])
    ok(len(items) == 3 and all(k.get("kind") == "number" and k.get("file") == "report.md" and k.get("anchor") for k in items),
       "既定の答えに kind=number・file・anchor が入る")
    out2, kp2 = tmp / "d2.md", tmp / "d2.json"
    run(sd, "seed", "--kinds", "number", "--in", sample, "--out", out2, "--key", kp2, "--seed", 42, "--n", 5)
    ok(out2.exists() and out2.read_bytes() == baseline.read_bytes(), "--kinds number でも基準と同じ")

    print("seed：種類ごとに写しが変わり、答えに kind・anchor・file・line が入る")
    src = tmp / "docs"
    (src / "sub").mkdir(parents=True)
    (src / "a.md").write_text(SEED_A, encoding="utf-8")
    (src / "other.md").write_text("# 別紙\n", encoding="utf-8")
    (src / "sub" / "b.md").write_text(SEED_B, encoding="utf-8")
    a_lines = SEED_A.splitlines(keepends=True)
    for kind in SEED_KINDS:
        od, kd = tmp / f"o_{kind}", tmp / f"k_{kind}.json"
        r = run(sd, "seed", "--kinds", kind, "--in", src, "--out", od, "--key", kd, "--n", 2)
        key = load(kd)
        its = key.get("seeded", [])
        ok(r.returncode == 0 and bool(its) and all(k.get("kind") == kind for k in its), f"{kind}：答えに kind={kind} の項目が入る（{len(its)} 個）")
        ok(bool(its) and all(k.get("file") in ("a.md", "sub/b.md") and isinstance(k.get("line"), int) and k.get("anchor") for k in its),
           f"{kind}：file（相対パス）・line（整数）・anchor が入る")
        changed = [rel for rel in ("a.md", "sub/b.md") if (od / rel).exists() and (od / rel).read_text(encoding="utf-8") != (src / rel).read_text(encoding="utf-8")]
        ok(bool(changed), f"{kind}：写しの中身が変わる")
        good = bool(its)
        for k in its:
            try:
                lines = (od / k["file"]).read_text(encoding="utf-8").splitlines(keepends=True)
                orig = (src / k["file"]).read_text(encoding="utf-8").splitlines(keepends=True)
                if kind == "step":
                    i = [x.strip() for x in orig].index(k["original"])
                    good &= k["original"] not in [x.strip() for x in lines] and lines[k["line"] - 1] == orig[i + 1] and len(lines) == len(orig) - len(its_in_file(its, k["file"]))
                else:
                    ln = lines[k["line"] - 1].rstrip("\r\n")
                    good &= k["anchor"] in ln and k["seeded"] in ln and k["anchor"][k["anchor_at"]:].startswith(k["seeded"])
            except (KeyError, ValueError, IndexError, OSError):
                good = False
        ok(good, f"{kind}：line が仕込んだ後の写しの行を指し、anchor がその行にある（step は消した行の次の行）")
        ok(bool(its) and all(seed_rule(kind, k, src, od) for k in its), f"{kind}：書き換えの中身が種類の決まりどおり")
    r2 = run(sd, "seed", "--kinds", "unit", "--in", src, "--out", tmp / "o_unit2", "--key", tmp / "k_unit2.json", "--n", 2)
    same = [(tmp / "o_unit2" / rel, tmp / "o_unit" / rel) for rel in ("a.md", "sub/b.md")]
    ok(all(x.exists() and y.exists() and x.read_bytes() == y.read_bytes() for x, y in same), "同じシードなら同じ写し（再現できる）")

    print("seed：種類を混ぜても、line は行の削除の後の番号になる（1 ファイル）")
    od, kd = tmp / "mix.md", tmp / "mix.json"
    r = run(sd, "seed", "--kinds", ",".join(SEED_KINDS), "--in", src / "a.md", "--out", od, "--key", kd, "--n", 1)
    its = load(kd).get("seeded", [])
    lines = od.read_text(encoding="utf-8").splitlines(keepends=True) if od.exists() else []
    steps = [k for k in its if k.get("kind") == "step"]
    ok(len(steps) == 1 and any(k.get("line", 0) > steps[0]["line"] for k in its if k.get("kind") != "step")
       and len(lines) == len(a_lines) - 1, "手順の行の削除と、その下の行の仕込みが両方ある")
    good = bool(its)
    for k in its:
        try:
            if k["kind"] == "step":
                i = [x.strip() for x in a_lines].index(k["original"])
                good &= lines[k["line"] - 1] == a_lines[i + 1]
            else:
                good &= k["anchor"] in lines[k["line"] - 1]
            good &= k["file"] == "a.md"
        except (KeyError, ValueError, IndexError):
            good = False
    ok(good, "どの項目の line も、写しの正しい行を指す（file はファイル名）")
    ok(len(its) >= 2 and len({k.get("line") for k in its}) == len(its) and [k.get("id") for k in its] == list(range(1, len(its) + 1))
       and [k.get("line") for k in its] == sorted(k.get("line") for k in its), "1 行に仕込みは 1 つで、id は行の順")

    print("seed：採点の正例（行番号か anchor で検出）")
    n3 = seed_item("report.md", "number", 3, "は月額 ", "330,000", " 円（税")
    for label, rep in (("12 行目の形", "12行目の金額が違う"), ("L12", "L12 を確認"), ("report.md:12", "report.md:12 の値")):
        it = dict(n3, line=12)
        hits, _, _ = seed_score(tmp, "p1", [it], rep)
        ok(hits == [True], f"行番号の指摘で検出：{label}")
    hits, _, _ = seed_score(tmp, "p1b", [dict(n3, line=12)], "12 行目が怪しい")
    ok(hits == [True], "行番号の指摘で検出：数字と「行目」の間に空白")
    hits, _, _ = seed_score(tmp, "p2", [n3], "月額 330,000 円は誤りでは")
    ok(hits == [True], "anchor で検出：値と前後 5 字の引用")
    hits, _, _ = seed_score(tmp, "p2b", [n3], "月額 330000 円は誤りでは")
    ok(hits == [True], "anchor で検出：桁区切りのカンマがなくても")
    st = {"id": 1, "file": "report.md", "kind": "step", "line": 4, "anchor": "3. 保存してから、サ", "anchor_at": 0,
          "original": "3. 保存してから、サービスを再起動する。", "seeded": "", "context": "", "grams": ["てから、サービス", "保存してから、サ"]}
    hits, _, _ = seed_score(tmp, "p3", [st], "「保存してから、サービス」の手順が抜けている")
    ok(hits == [True], "step は消した行の先頭の連続 8 字で検出")
    hits, _, _ = seed_score(tmp, "p4", [st], "手順が 1 つ抜けている")
    ok(hits == [False], "step：手順が抜けているだけの報告は見逃し")
    old_st = {k: v for k, v in st.items() if k != "grams"}
    hits, _, _ = seed_score(tmp, "p5", [old_st], "「保存してから、サービス」の手順が抜けている")
    ok(hits == [False], "step：grams のない古い答えは、行番号だけで採点する")
    cmds = tmp / "cmds.md"
    cmds.write_text("".join(f"{i}. `python3 _tools/run_{i}.py` を実行して、結果の{'一二三四'[i-1]}番目の表を確かめる\n" for i in range(1, 5)), encoding="utf-8")
    od, kd = tmp / "cmds_out.md", tmp / "cmds.json"
    run(sd, "seed", "--kinds", "step", "--in", cmds, "--out", od, "--key", kd, "--n", 1)
    common = tmp / "common.md"
    common.write_text("`python3 _tools/x.py` を実行して、の説明が良い\n", encoding="utf-8")
    r = run(sd, "score", "--key", kd, "--report", common)
    ok("見逃し" in r.stdout and "  検出" not in r.stdout, f"step：ほかの行にもあるありふれた並びでは検出にしない {r.stdout[:80]!r}")
    deleted = load(kd)["seeded"][0]["original"]
    common.write_text(f"「{deleted}」がない\n", encoding="utf-8")
    ok("  検出" in run(sd, "score", "--key", kd, "--report", common).stdout, "step：消した行を引用すれば検出")

    print("seed：行番号を並べるだけの報告は判定しない")
    guess = tmp / "guess.md"
    guess.write_text("".join(f"{i}行目\n" for i in range(1, 400)), encoding="utf-8")
    kg = tmp / "guess.key.json"
    kg.write_text(json.dumps({"seeded": [dict(n3, line=3)], "manual": []}, ensure_ascii=False), encoding="utf-8")
    r = run(sd, "score", "--key", kg, "--report", guess)
    ok(r.returncode == 1 and "判定できません" in r.stdout, f"当てずっぽうの大量の行番号は判定せず不合格 {r.stdout[-80:]!r}")

    print("seed：採点の負例")
    hits, _, _ = seed_score(tmp, "n1", [n3], "13行目の記述が気になる")
    ok(hits == [False], "13行目 では 3 行目を見逃し")
    n5 = dict(n3, line=5)
    hits, _, _ = seed_score(tmp, "n2", [n5], "HTML5 の記述は妥当")
    ok(hits == [False], "HTML5 だけでは 5 行目（L5）を見逃し")
    hits, _, _ = seed_score(tmp, "n3", [n3], "実行 3 回の記述は妥当")
    ok(hits == [False], "「実行 3 回」だけでは 3 行目を見逃し")
    n3s = seed_item("report.md", "number", 7, "を", "3", " 回までで")
    hits, _, _ = seed_score(tmp, "n4", [n3s], "3")
    ok(hits == [False], "仕込んだ値（3）だけでは見逃し")
    hits, _, _ = seed_score(tmp, "n4b", [n3], "330,000")
    ok(hits == [False], "仕込んだ値だけ（前後の引用なし）では見逃し")
    n_neg = seed_item("report.md", "negation", 9, "を確認", "しない", "。確認してくだ")
    hits, _, _ = seed_score(tmp, "n5", [n_neg], "確認してください")
    ok(hits == [False], "前後のありふれた言い回し（してください）だけでは見逃し")
    fa, fb = dict(n3, file="a.md"), dict(n3, file="sub/b.md")
    hits, _, _ = seed_score(tmp, "n6", [fa, fb], "sub/b.md の 3 行目", mode="dir")
    ok(hits == [False, True], "フォルダ：別のファイルの同じ行番号は見逃し（b.md の 3 行目で a.md は見逃す）")
    hits, _, _ = seed_score(tmp, "n6b", [fa, fb], "3行目が違う", mode="dir")
    ok(hits == [False, False], "フォルダ：ファイル名のない行番号だけの指摘は見逃し")
    hits, _, _ = seed_score(tmp, "n6c", [fa, fb], "a.md:3 と b.md:3", mode="dir")
    ok(hits == [True, True], "フォルダ：ファイル名:行 の形は両方検出")

    short = tmp / "short.md"
    short.write_text("".join(f"項目 {i} は {i * 100 + 7} 円\n" for i in range(1, 31)), encoding="utf-8")
    od, kd = tmp / "short_out.md", tmp / "short.key.json"
    run(sd, "seed", "--in", short, "--out", od, "--key", kd, "--n", 3)
    guess.write_text("".join(f"{i}行目\n" for i in range(1, 31)), encoding="utf-8")
    r = run(sd, "score", "--key", kd, "--report", guess)
    ok(r.returncode == 1 and "判定できません" in r.stdout, f"短い文書で全行を並べた報告も判定しない {r.stdout[-80:]!r}")
    guess.write_text("".join(f"{k['line']}行目\n" for k in load(kd)["seeded"]) + "1行目 2行目 4行目 5行目 9行目\n", encoding="utf-8")
    r = run(sd, "score", "--key", kd, "--report", guess)
    ok(r.returncode == 0 and "3/3" in r.stdout, "短い文書でも、数件の余分な指摘は判定する")

    print("seed：種類ごとの率と「見つかりにくい種類」")
    items = [dict(n3, line=3), dict(n3, line=4), dict(n_neg, line=9), dict(n_neg, line=10, kind="negation")]
    hits, rc, o = seed_score(tmp, "k1", items, "3行目と 4行目が違う")
    ok(hits == [True, True, False, False], "種類をまたいでも項目ごとに採点する")
    rate_ok = re.search(r"number\D+2/2", o) and re.search(r"negation\D+0/2", o)
    hard = [ln for ln in o.splitlines() if "見つかりにくい" in ln]
    ok(bool(rate_ok), "種類ごとの検出数と率が出る（number 2/2、negation 0/2）")
    ok(bool(hard) and "negation" in hard[0] and "number" not in hard[0], "5 割未満の種類だけを「審査では見つかりにくい種類」に出す")
    ok(rc == 1, "全体の合否（8 割未満）は今まで通り終了コード 1")
    hits, rc, o = seed_score(tmp, "k2", items[:2], "3行目と 4行目が違う")
    ok(rc == 0 and not [ln for ln in o.splitlines() if "見つかりにくい" in ln], "全部検出なら終了コード 0、見つかりにくい種類は出ない")
    hits, rc, o = seed_score(tmp, "k3", items, "3行目と 4行目が違う", threshold=0.5)
    ok(rc == 0, "--threshold で合否の線を変えられる")

    print("seed：古い形の答えのファイルでも score が動く")
    old = {"seeded": [{"id": 1, "line": 6, "original": "300,000", "seeded": "330,000", "context": "x"}], "manual": ["再委託"]}
    ok_ = tmp / "old.key.json"
    ok_.write_text(json.dumps(old, ensure_ascii=False), encoding="utf-8")
    for label, rep, want in (("行番号（6行目）", "6行目: 再委託", [True]), ("値だけ", "330,000 と再委託", [False])):
        rp = tmp / "old.report.md"
        rp.write_text(rep, encoding="utf-8")
        r = run(sd, "score", "--key", ok_, "--report", rp)
        got = [("  検出" in ln[:6]) for ln in r.stdout.splitlines() if ln.startswith(("  検出", "  見逃し"))]
        ok(got[:1] == want and "Traceback" not in r.stderr, f"古い形（kind・anchor なし）：{label}を正しく採点")
        ok("手で入れた誤り" in r.stdout and "結果:" in r.stdout, f"古い形：manual と結果の行も出る（{label}）")

    print("seed：--docs をフォルダに当てる")
    od, kd = tmp / "docs_out", tmp / "docs_key.json"
    r = run(sd, "seed", "--docs", "--in", src, "--out", od, "--key", kd, "--n", 2)
    key = load(kd)
    kinds = {k.get("kind") for k in key.get("seeded", [])}
    ok(r.returncode == 0 and (od / "a.md").exists() and (od / "sub" / "b.md").exists(), "--docs：写しのフォルダに同じ相対パスで .md ができる")
    ok(kinds and kinds <= {"link", "step", "contradict"} and {"link", "step", "contradict"} <= kinds,
       f"--docs：種類は link・step・contradict（{sorted(kinds)}）")
    ok((od / "other.md").exists() and (od / "other.md").read_text(encoding="utf-8") == "# 別紙\n", "--docs：仕込みのないファイルも写しにそのまま入る")
    r = run(sd, "seed", "--kinds", "bogus", "--in", sample, "--out", tmp / "z.md", "--key", tmp / "z.json")
    ok(r.returncode != 0 and "知らない種類" in r.stderr and not (tmp / "z.md").exists(), "知らない種類は止まる")


def seed_rule(kind, k, src, od):
    """種類ごとの書き換えの決まり"""
    old, new = k.get("original", ""), k.get("seeded", "")
    if kind == "step":
        return new == "" and bool(re.match(r"\d+[.)] ", old))
    if old == new or not new:
        return False
    if kind == "small":
        return old.isdigit() and 0 < int(old) < 10 and new.isdigit() and int(new) >= 1 and abs(int(new) - int(old)) in (1, 2)
    if kind == "unit":
        pairs = (("分", "秒"), ("%", "pt"), ("px", "em"), ("件", "個"), ("円", "ドル"))
        return (old, new) in pairs or (new, old) in pairs
    if kind == "negation":
        return (old, new) in (("できる", "できない"), ("ある", "ない"), ("する", "しない"))
    if kind == "link":
        text = (od / k["file"]).read_text(encoding="utf-8").splitlines()[k["line"] - 1]
        targets = re.findall(r"\]\(([^)#\s]+)", text)
        return new in text and any(new in t and not ((src / k["file"]).parent / t).exists() for t in targets)
    if kind == "contradict":
        return old in (od / k["file"]).read_text(encoding="utf-8")
    return True


def its_in_file(items, file):
    return [k for k in items if k.get("kind") == "step" and k.get("file") == file]


def t_publish(tmp):
    """check_publish.py：公開前の個人情報の検査。"""
    # 実物らしい検査用の文字列は、分けて組み立てる（このファイルは除外の一覧にあるが、写しでも当たらないように）
    home = "/Us" + "ers/x/"
    key = "sk" + "-ant-" + "A1b2" * 6
    pem = "-----BEGIN" + " RSA PRIVATE KEY-----"
    noreply = "123+dev@users.noreply.github.com"
    def repo(name, files, email=noreply):
        d = git_repo(tmp / name, {"README.md": "# x\n"}, commit=False)
        git(d, "config", "user.email", email)
        commit(d, "init", email)
        for rel, text in files.items():
            (d / rel).parent.mkdir(parents=True, exist_ok=True)
            (d / rel).write_text(text, encoding="utf-8")
        if files:
            commit(d, "add", email)
        return d
    def commit(d, msg, email):
        git(d, "add", "-A")
        subprocess.run(["git", "-c", "commit.gpgsign=false", "-c", "user.name=selftest", "-c", f"user.email={email}",
                        "commit", "-q", "--allow-empty", "-m", msg], cwd=d, env={**os.environ, **GIT_ENV}, capture_output=True)
    def check(d, *args):
        return subprocess.run([sys.executable, str(TOOLS / "check_publish.py"), "--repo", str(d), *args],
                              capture_output=True, text=True, env={**os.environ, **GIT_ENV})
    print("publish：作者欄と中身")
    r = check(repo("p1", {"a.md": "ふつうの文\n"}))
    ok(r.returncode == 0 and "不合格 0 件" in r.stdout, f"noreply のメールで、問題のない中身は合格 {r.stdout[-80:]!r}")
    r = check(repo("p2", {"a.md": "x\n"}, email="someone@example.com"))
    ok(r.returncode == 1 and "s***@example.com" in r.stdout and "someone@" not in r.stdout, "noreply でないメールは不合格で、伏せて表示する")
    r = check(repo("p3", {"a.md": f"cd {home}proj\n"}))
    ok(r.returncode == 1 and "個人の絶対パス" in r.stdout and home + "proj" not in r.stdout, "個人の絶対パスを足した行は不合格（全体は表示しない）")
    r = check(repo("p4", {"a.txt": f"key={key}\n"}))
    ok(r.returncode == 1 and "秘密らしい" in r.stdout and key not in r.stdout, "API キーの形は不合格（値は表示しない）")
    r = check(repo("p5", {"k.txt": pem + "\n"}))
    ok(r.returncode == 1, "秘密鍵の始まりは不合格")
    r = check(repo("p6", {".env": "A=1\n"}))
    ok(r.returncode == 1 and ".env" in r.stdout, ".env を足すと不合格")
    r = check(repo("p7", {".env.example": "A=\n", "docs.md": "パスは /Users/<名前>/ や `sk" + "-ant-` の形\n/Users/<name>/x\n"}))
    ok(r.returncode == 0, f".env.example と、説明の書き方は合格 {r.stdout[-200:]!r}")
    d = repo("p8", {"secret.txt": f"{key}\n"})
    (d / "secret.txt").write_text("消した\n", encoding="utf-8")
    commit(d, "remove", noreply)
    r = check(d)
    ok(r.returncode == 1 and "秘密らしい" in r.stdout, "コミットしてから消した秘密も不合格（push すれば公開される）")
    r = check(repo("p9", {"日本語 の名前.md": f"{home}memo\n"}))
    ok(r.returncode == 1 and "個人の絶対パス" in r.stdout, "日本語と空白のファイル名も読み飛ばさない")
    d = repo("p10", {"keep.txt": f"{key}\n", ".claude/publish-allow.txt": "# 検査用\nkeep.txt\n"})
    ok(check(d).returncode == 0, "除外の一覧のファイルは、中身の検査から外す")
    print("publish：見逃しやすい形")
    d = repo("q1", {"secret.cfg": "A=1\n"})
    git(d, "mv", "secret.cfg", ".env"); commit(d, "rename", noreply)
    r = check(d, "--range", "HEAD~1..HEAD")
    ok(r.returncode == 1 and ".env" in r.stdout, "改名で .env にしても不合格")
    ok(check(repo("q2", {}, email="taro.noreply@gmail.com")).returncode == 1, "メールの途中の noreply は認めない")
    ok(check(repo("q3", {}, email="noreply@github.com")).returncode == 0, "noreply@ のアドレスは認める")
    for i, msg in enumerate((f"fix {home}a", f"token {key}", "x\n\nCo-Authored-By: Taro <taro@example.com>")):
        d = repo(f"q4{i}", {}); commit(d, msg, noreply)
        r = check(d)
        ok(r.returncode == 1 and "メッセージ" in r.stdout and "taro@example.com" not in r.stdout, f"コミットメッセージの {msg.split()[0]!r} は不合格")
    d = repo("q5", {}); commit(d, "x\n\nCo-Authored-By: Claude <noreply@anthropic.com>", noreply)
    ok(check(d).returncode == 0, "noreply の Co-Authored-By は合格")
    forms = ["cd /Us" + "ers/taro", '"\\/Us' + 'ers\\/taro\\/x"', "gh" + "s_" + "A1b2" * 6, "sk" + "-proj-" + "A1b2" * 6,
             "-----BEGIN" + " PGP PRIVATE KEY BLOCK-----"]
    for i, f in enumerate(forms):
        ok(check(repo(f"q6{i}", {"a.txt": f + "\n"})).returncode == 1, f"見逃しやすい形 {i} は不合格")
    ok(check(repo("q7", {"u.md": "https://example.com/Us" + "ers/list と /Users/<名前>\n"})).returncode == 0,
       "URL の中の /Users/ と説明の書き方は合格")
    ok(check(repo("q9", {"w.txt": "C:" + chr(92) + "Us" + "ers" + chr(92) + "Public" + chr(92) + "x\n"})).returncode == 0,
       "共有の Public フォルダは個人のパスとしない")
    d = git_repo(tmp / "q8", commit=False)
    (d / "a.txt").write_text(key + "\n", encoding="utf-8"); git(d, "add", "a.txt")
    r = check(d, "--worktree")
    ok(r.returncode == 1 and "秘密らしい" in r.stdout, "コミットがまだないリポジトリでも、--worktree で足したものを見る")

    print("publish：--worktree と --range、上流")
    d = repo("p11", {})
    (d / "new.md").write_text(f"{home}x\n", encoding="utf-8")
    ok(check(d, "--worktree").returncode == 1, "--worktree：追跡していない新しいファイルも見る")
    (d / "new.md").unlink()
    (d / "README.md").write_text(f"# x\n{home}y\n", encoding="utf-8")
    r = check(d, "--worktree")
    ok(r.returncode == 1 and "メール" not in r.stdout, "--worktree：変更の足した行を見て、メールは見ない")
    remote = git_repo(tmp / "remote.git", commit=False)
    shutil.rmtree(remote); subprocess.run(["git", "init", "-q", "--bare", str(remote)], capture_output=True)
    d = repo("p12", {"old.txt": f"{key}\n"}, email="someone@example.com")
    git(d, "remote", "add", "origin", str(remote)); git(d, "push", "-q", "-u", "origin", "HEAD")
    (d / "n.md").write_text("ok\n", encoding="utf-8"); commit(d, "ok", noreply)
    r = check(d)
    ok(r.returncode == 0, f"上流があれば、未 push のコミットだけを見る {r.stdout[-200:]!r}")
    ok(check(d, "--range", "HEAD").returncode == 1, "--range で範囲を指定できる")
    ok(check(tmp / "none").returncode != 0, "git でないフォルダは不合格")


def tree_set(root):
    """root の下のファイルの相対パスの集合（.git・.work は除く）。"""
    return {x.relative_to(root).as_posix() for x in Path(root).rglob("*") if x.is_file() and ".git" not in x.parts and ".work" not in x.parts}


def t_migrate(tmp):
    """plans.py migrate（旧い構成 → 04_plans/）と、conv.py・handoff.py が締めた記録を読むこと（SPEC の A1）。"""
    print("migrate：旧い構成を 04_plans/ に移す")
    fresh, r = setup_into(tmp, json.loads((ROOT / "_examples" / "answers" / "browser-game.json").read_text(encoding="utf-8")), "fresh")
    pd = pdir(fresh)
    date, slug, version = pd.name.split("_", 2)
    # 旧い構成の再現：計画のフォルダの 3 ファイルを直下に戻し、表と計画のフォルダをなくす
    leg = tmp / "legacy"
    shutil.copytree(fresh, leg)
    lpd = pdir(leg)
    for n in ("SPEC.md", "PROGRESS.md", "KICKOFF.md"):
        shutil.move(str(lpd / n), str(leg / n))
    shutil.rmtree(lpd)
    shutil.copy2(TOOLS.parent / "04_plans" / "README.md", leg / "04_plans" / "README.md")
    for d in ("_tools", "_templates"):  # 試しのプロジェクトが持つ仕組み（conv.py・handoff.py・doctor.py は、置かれた場所のフォルダを見る）
        shutil.copytree(TOOLS.parent / d, leg / d)
    (leg / "06_handoff").mkdir(exist_ok=True)
    (leg / "02_conversations").mkdir(exist_ok=True)
    ok("旧い構成" in run(leg / "_tools" / "doctor.py", "--root", leg).stdout, "移す前の doctor は旧い構成の注意と migrate の案内を出す")
    ok(run(TOOLS / "plans.py", "list", "--root", leg).stdout.startswith("計画はありません") and (leg / "SPEC.md").is_file(), "旧い構成の再現：表は空で、直下に仕様のファイルがある")
    log1 = leg / "04_logs" / "v0-0-1"  # cpt-legacy
    (log1 / "conversations").mkdir(parents=True)
    (log1 / "README.md").write_text("# x\n\n締めた日：2026-12-01　締めた時点のコミット：abc\n", encoding="utf-8")
    (log1 / "conversations" / "1201-01_old-talk.md").write_text("# c\n- `title`: 旧い会話\n\n## Q. 質問\n目印の旧い会話 QQZ\n\n---\n### Answer\nA\n", encoding="utf-8")
    (leg / "04_logs" / "v0.0.2" / "handoff").mkdir(parents=True)  # cpt-legacy
    (leg / "04_logs" / "v0.0.2" / "handoff" / "0101-05_old.md").write_text("# h\n", encoding="utf-8")  # cpt-legacy
    (leg / "04_logs" / "pre-setup-2026-12-06").mkdir()  # cpt-legacy
    (leg / "04_logs" / "pre-setup-2026-12-06" / "SPEC.md").write_text("元の仕様\n", encoding="utf-8")  # cpt-legacy
    (leg / "04_logs" / "odd").mkdir()  # cpt-legacy
    (leg / "04_logs" / "odd" / "x.txt").write_text("x\n", encoding="utf-8")  # cpt-legacy
    (leg / "PLAN.md").write_text("# PLAN.md — サイクル v0-0-3\n", encoding="utf-8")
    (leg / "MANUAL-CHECK.md").write_text("# MANUAL-CHECK.md\n", encoding="utf-8")
    args = ("migrate", "--slug", slug, "--date", date, "--version", version, "--root", leg)
    before = tree_set(leg)
    rd = run(TOOLS / "plans.py", *args)
    ok("_hooklib.py が旧い版" not in rd.stdout, "フックがないプロジェクトには、フックの注意を出さない")
    (leg / ".claude" / "hooks").mkdir(parents=True)
    (leg / ".claude" / "hooks" / "_hooklib.py").write_text("def is_set_up(root): ...\n", encoding="utf-8")
    ok("_hooklib.py が旧い版" in run(TOOLS / "plans.py", *args).stdout, "旧いフックがあると、置き換えるように注意を出す")
    shutil.copy2(TOOLS.parent / ".claude" / "hooks" / "_hooklib.py", leg / ".claude" / "hooks" / "_hooklib.py")
    ok("_hooklib.py が旧い版" not in run(TOOLS / "plans.py", *args).stdout, "新しいフックなら、注意を出さない")
    # _hooklib.py だけを置き換えても、旧い record_prompt.py は .work/ のない複製先で控えに失敗する
    rp = leg / ".claude" / "hooks" / "record_prompt.py"
    rp.write_text("d = h.pending_dir(root)\nd.mkdir(exist_ok=True)\n", encoding="utf-8")
    ok("record_prompt.py が旧い版" in run(TOOLS / "plans.py", *args).stdout, "旧い record_prompt.py があると、置き換えるように注意を出す")
    shutil.copy2(TOOLS.parent / ".claude" / "hooks" / "record_prompt.py", rp)
    ok("record_prompt.py が旧い版" not in run(TOOLS / "plans.py", *args).stdout, "新しい record_prompt.py なら、注意を出さない")
    before = tree_set(leg)
    rd = run(TOOLS / "plans.py", *args)
    ok(rd.returncode == 0 and "試し" in rd.stdout and tree_set(leg) == before, "既定は試し：何も変えない")
    ok("v0-0-1" in rd.stdout and "v0-0-2" in rd.stdout and "odd" in rd.stdout, "試しの出力：版の名前のものは移す予定、そうでないものは注意に出る")
    ok("PLAN.md" in rd.stdout and "MANUAL-CHECK.md" in rd.stdout, "旧い直下の PLAN.md・MANUAL-CHECK.md も、移す予定に出る")
    ok(run(TOOLS / "plans.py", "migrate", "--slug", "Bad_Slug", "--root", leg, "--apply").returncode != 0 and tree_set(leg) == before,
       "テーマが規則に合わないと止まり、何も変えない")
    ok(run(TOOLS / "plans.py", "migrate", "--slug", slug, "--root", fresh, "--apply").returncode != 0, "すでに計画がある（新しい構成の）フォルダには使えない")
    ra = run(TOOLS / "plans.py", *args, "--apply")
    ok(ra.returncode == 0, f"--apply が通る {ra.stderr.strip()}")
    mig, new = tree_set(leg / "04_plans"), tree_set(fresh / "04_plans")
    extra = mig - new
    ok(new <= mig, f"新しい setup が作る 04_plans/ のファイルがすべてある（足りない: {sorted(new - mig)}）")
    ok(len(extra) == 6 and any(x.endswith(f"{pd.name}/PLAN.md") for x in extra) and any(x.endswith(f"{pd.name}/MANUAL-CHECK.md") for x in extra)
       and any(x.endswith("v0-0-1/conversations/1201-01_old-talk.md") for x in extra)
       and any(x.endswith("v0-0-2/handoff/0101-05_old.md") for x in extra)
       and any(x.endswith(f"{pd.name}/pre-setup-2026-12-06/SPEC.md") for x in extra), f"増えたのは締めた 2 つの計画の記録・pre-setup・旧い PLAN.md と MANUAL-CHECK.md だけ {sorted(extra)}")
    ok(not any((leg / n).exists() for n in ("SPEC.md", "PROGRESS.md", "KICKOFF.md")), "直下に仕様のファイル・PROGRESS.md・KICKOFF.md が残らない")
    ok((leg / "04_logs" / "odd" / "x.txt").is_file() and not (leg / "04_logs" / "v0-0-1").exists(), "版の名前でない 04_logs/odd/ は動かさず、v0-0-1 は移った")  # cpt-legacy
    rows = run(TOOLS / "plans.py", "list", "--root", leg).stdout.splitlines()
    ok(len(rows) == 3 and rows[0].startswith("締め") and rows[1].startswith("締め") and rows[2].startswith("進行中") and pd.name in rows[2],
       f"表は締め 2 行 → 進行中 1 行（今の計画は最後） {rows}")
    ok(run(TOOLS / "plans.py", "current", "--root", leg).stdout.strip() == f"04_plans/{pd.name}", "plans.py current は移した今の計画を返す")
    ok(run(TOOLS / "plans.py", *args, "--apply").returncode != 0, "もう一度かけると止まる（二重に移さない）")
    dr = run(leg / "_tools" / "doctor.py", "--root", leg).stdout
    ok("旧い構成" not in dr, "移した後の doctor は旧い構成の注意を出さない")

    print("migrate：移し先が重なると、何も変えずに止まる")
    leg2 = tmp / "legacy2"
    shutil.copytree(fresh, leg2)
    l2 = pdir(leg2)
    for n in ("SPEC.md", "PROGRESS.md", "KICKOFF.md"):
        shutil.move(str(l2 / n), str(leg2 / n))
    shutil.rmtree(l2)
    shutil.copy2(TOOLS.parent / "04_plans" / "README.md", leg2 / "04_plans" / "README.md")
    (leg2 / "04_logs" / "v0-0-1").mkdir(parents=True)  # cpt-legacy
    (leg2 / "04_logs" / "v0-0-1" / "README.md").write_text("締めた日：2026-12-06\n", encoding="utf-8")  # cpt-legacy
    (leg2 / "04_plans" / f"261206_{slug}_v0-0-1").mkdir()
    (leg2 / "04_plans" / f"261206_{slug}_v0-0-1" / "keep.txt").write_text("k\n", encoding="utf-8")
    b2 = tree_set(leg2)
    rr = run(TOOLS / "plans.py", "migrate", "--slug", slug, "--date", date, "--root", leg2, "--apply")
    ok(rr.returncode != 0 and tree_set(leg2) == b2, "すでにあるフォルダと重なるときは止まる")
    ok(run(TOOLS / "plans.py", "migrate", "--slug", slug, "--root", tmp / "fresh", "--apply").returncode != 0
       and run(TOOLS / "plans.py", "migrate", "--slug", slug, "--root", tmp / "none").returncode != 0, "直下に仕様のファイルがなければ止まる")

    print("conv・handoff：締めた計画（04_plans/*/）と旧い 04_logs/ の記録を読む")  # cpt-legacy
    toc = run(leg / "_tools" / "conv.py", "toc").stdout
    ok("1201-01" in toc and "04_plans/" in toc and "1201-01" in run(leg / "_tools" / "conv.py", "find", "QQZ").stdout,
       "conv：締めた計画の会話を toc・find で見られる")
    (leg / "04_logs" / "v0-0-3" / "conversations").mkdir(parents=True)  # cpt-legacy
    (leg / "04_logs" / "v0-0-3" / "conversations" / "1202-01_legacy-talk.md").write_text("# c\n- `title`: 旧い会話 2\n\n## Q. 質問\n旧い 04_logs の会話 WWY\n\n---\n### Answer\nA\n", encoding="utf-8")  # cpt-legacy
    ok("1202-01" in run(leg / "_tools" / "conv.py", "find", "WWY").stdout, "conv：旧い 04_logs/ の会話も読む（読むだけ）")  # cpt-legacy
    h = run(leg / "_tools" / "handoff.py", "new", "after", "--date", "0101")
    ok(h.stdout.strip() == "06_handoff/0101-06_after.md", f"handoff：締めた計画の 0101-05 の次の番号になる（{h.stdout.strip()}）")
    ca = run(leg / "_tools" / "conv.py", "add", "--q-title", "x", "--q", "q", "--a", "a", "--file", "old-talk")
    closed_talk = next((leg / "04_plans").glob("*_v0-0-1/conversations/*.md"))
    ok(ca.returncode != 0 and "## Q. x" not in closed_talk.read_text(encoding="utf-8"), "conv add：締めた計画の記録には書き足さない")


# 基準 524a494 の .gitignore の末尾にあった節（0x_ のフォルダを丸ごと無視する）。合格条件 5 の負例に使う
OLD_LOCAL_BLOCK = "\n# local settings\n00_references/\n01_docs/\n02_conversations/\n03_outputs/\n04_logs/\n05_evals/\n06_handoff/\n"  # cpt-legacy
ZONE_MANAGED = ("01_docs", "02_conversations", "03_outputs", "04_plans", "05_evals", "06_handoff")


def zone_tracking(d, gitignore_text):
    """d に .gitignore と 0x_ の README・試しのファイルを置き、git add -A の後に追跡されたパスの集合を返す。"""
    d.mkdir(parents=True)
    (d / ".gitignore").write_text(gitignore_text, encoding="utf-8")
    for f in (*ZONE_MANAGED, "00_references"):
        (d / f).mkdir()
        shutil.copy2(ROOT / f / "README.md", d / f / "README.md")
        (d / f / "trial.md").write_text("試し\n", encoding="utf-8")
    (d / ".work").mkdir()
    (d / ".work" / "trial.md").write_text("試し\n", encoding="utf-8")
    git(d, "init", "-q")
    git(d, "add", "-A")
    return set(git(d, "ls-files").stdout.split())


def zones_ok(tracked):
    return (all(f"{f}/trial.md" in tracked for f in ZONE_MANAGED) and "00_references/README.md" in tracked
            and "00_references/trial.md" not in tracked and ".work/trial.md" not in tracked)


def t_gitzones(tmp):
    """git の管理の 3 区分（SPEC の A2、合格条件 5 の追跡の部分）と、秘匿の資料の置き場（D11）。"""
    print("gitzones：.gitignore の 3 区分")
    gi = (ROOT / ".gitignore").read_text(encoding="utf-8")
    tr = zone_tracking(tmp / "now", gi)
    ok(zones_ok(tr), f"01_docs・02_conversations・03_outputs・04_plans・05_evals・06_handoff と 00_references/README.md は追跡され、"
                     f"00_references/ の中身と .work/ は追跡されない {sorted(tr)}")
    ok(not zones_ok(zone_tracking(tmp / "old", gi + OLD_LOCAL_BLOCK)), "負例：基準の「local settings」の節を戻すと、この検査は落ちる")
    ok(not zones_ok(zone_tracking(tmp / "noref", gi.replace("00_references/*", ""))), "負例：00_references/* の行がないと、この検査は落ちる")

    print("gitzones：秘匿の資料は 00_references/ に置く（D11）")
    for f in ("HISTORY.md", "CLAUDE.md", "01_docs/README.md", "00_references/README.md"):
        t = (ROOT / f).read_text(encoding="utf-8")
        ok(any("00_references" in l and "秘匿" in l for l in t.splitlines()), f"{f} に、秘匿の資料は 00_references/ に置くと書かれている")
    for f in ("_examples/USAGE-GUIDE.md", "00_references/README.md", "01_docs/README.md"):  # 直下の README は利用者が書き換える
        t = (ROOT / f).read_text(encoding="utf-8")
        ok(all(w in t for w in ("管理する", "管理しない", ".work/", "00_references/")), f"{f} に 3 区分の表がある")
    for f in ZONE_MANAGED:
        ok("git で管理する" in (ROOT / f / "README.md").read_text(encoding="utf-8"), f"{f}/README.md に区分（git で管理する）が書かれている")

    print("gitzones：doctor は 00_references/ の中身の追跡を NG にする")
    d = tmp / "doc"
    zone_tracking(d, gi)
    for f in ("_tools", "_templates", "_examples"):
        shutil.copytree(ROOT / f, d / f, ignore=shutil.ignore_patterns("__pycache__", "answers"))
    mark = "00_references/ の中身を git で追跡していない"
    out = run(d / "_tools" / "doctor.py", "--root", d).stdout
    ok(f"OK  {mark}" in out, "追跡していなければ OK")
    git(d, "add", "-f", "00_references/trial.md")
    out = run(d / "_tools" / "doctor.py", "--root", d).stdout
    ok(f"NG  {mark}" in out and "00_references/trial.md" in out, "中身を追跡すると NG（ファイル名を出す）")
    ok(all(f"{f}/README.md" in run(d / "_tools" / "doctor.py", "--root", tmp / "none").stdout for f in ("00_references", "01_docs", "03_outputs")),
       "必須の一覧に 00_references・01_docs・03_outputs の README がある")


# 旧い名前（文字列を分けて書き、この検査そのものが数に入らないようにする）
OLD_SRC, OLD_LOGS, TMP_DIR = "01_" + "sources", "04_" + "logs", "/" + "tmp"
LEGACY_MARK = "cpt-" + "legacy"


def old_name_lines(files):
    """(TMP_DIR の行, OLD_SRC・OLD_LOGS の行)。目印 LEGACY_MARK の行は後者から除く。files は (パス, 本文)。"""
    tmp, old = [], []
    for path, text in files:
        for i, line in enumerate(text.splitlines(), 1):
            if TMP_DIR in line and not path.startswith("_templates/gitignore/"):
                tmp.append(f"{path}:{i}")
            if (OLD_SRC in line or OLD_LOGS in line) and LEGACY_MARK not in line and path != "CHANGELOG":
                old.append(f"{path}:{i}")
    return tmp, old


def t_names(tmp):
    """作業用の名前と旧名（SPEC の A2、合格条件 5 の残り）。テンプレートのリポジトリでだけ数える。"""
    print(f"names：追跡ファイルの {TMP_DIR} と、旧い名前（{OLD_SRC}・{OLD_LOGS}）")
    ls = git(ROOT, "ls-files")
    sys.path.insert(0, str(TOOLS))
    import plans
    if ls.returncode != 0 or [r for r in plans.read_rows(ROOT)]:
        print("  --  テンプレートのリポジトリではないので数えない（計画の行がある、または git でない）")
    else:
        files = []
        for f in ls.stdout.splitlines():
            try:
                files.append((f, (ROOT / f).read_text(encoding="utf-8")))
            except (OSError, UnicodeDecodeError):
                continue
        t, o = old_name_lines(files)
        ok(not t, f"追跡ファイルの中身の {TMP_DIR} が 0 行 {t[:5]}")
        ok(not o, f"{OLD_SRC}・{OLD_LOGS} が、CHANGELOG と目印の行を除いて 0 行 {o[:5]}")
    bad = [("a.md", f"例 {TMP_DIR}/x\n"), ("b.md", f"資料は {OLD_SRC}/ に\n"), ("c.py", f"x = '{OLD_LOGS}'\n"),
           ("d.py", f"x = '{OLD_LOGS}'  # {LEGACY_MARK}\n"), ("CHANGELOG", f"{OLD_SRC}\n"), ("_templates/gitignore/X.gitignore", f"{TMP_DIR}/\n")]
    t, o = old_name_lines(bad)
    ok(t == ["a.md:1"] and o == ["b.md:1", "c.py:1"], f"負例：数え方（目印・CHANGELOG・gitignore の写しは除く） {t} {o}")

    print("names：check_ledger の資料の置き場の既定は 01_docs/（旧名も読む）")
    led = tmp / "led"
    shutil.copytree(TOOLS, led / "_tools", ignore=shutil.ignore_patterns("__pycache__"))
    smp = ROOT / "_examples" / "ledger-sample"
    shutil.copy2(smp / "LEDGER.csv", led / "LEDGER.csv")
    ok(run(led / "_tools" / "check_ledger.py").returncode != 0, "（負例）資料がどこにもなければ不合格")
    shutil.copytree(smp / "sources", led / "01_docs")
    ok(run(led / "_tools" / "check_ledger.py").returncode == 0, "01_docs/ の資料で合格（既定）")
    shutil.move(str(led / "01_docs"), str(led / OLD_SRC))
    ok(run(led / "_tools" / "check_ledger.py").returncode == 0, "01_docs/ がなく旧名のフォルダがあれば、そちらを読む")

    print("names：作業用の置き場は .work/ の下")
    gi = (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    ok(".work/" in gi and "_to_delete/" not in gi and not any(".pending" in l for l in gi), ".gitignore の作業用は .work/ の 1 行（_to_delete/・.pending の行はない）")
    tpl = (ROOT / "_templates" / "_gitignore.template").read_text(encoding="utf-8").splitlines()
    ok(".work/" in tpl and "_to_delete/" not in tpl, "成果物の .gitignore のひな形も .work/")


# 旧いスキル名（SPEC の A3）。検査の式に文字がそのまま出ないよう、分けて書く
OLD_SKILLS = ["setup-" + "project", "mile" + "stone", "g" + "o", "ver" + "ify", "hand" + "off", "next-" + "cycle", "ret" + "ro"]
SKILL_NAMES = ["cpt-" + n for n in OLD_SKILLS] + ["cpt-help", "cpt-grill-me", "cpt-summary"]
OLD_ALT = "(?:" + "|".join(OLD_SKILLS) + ")"
SKILL_SEARCHES = [r"(^|[^A-Za-z0-9_./-])/" + OLD_ALT + r"([^a-z0-9-]|$)", r"skills/" + OLD_ALT + r"/",
                  "`" + OLD_ALT + "`", r"^name: " + OLD_ALT + r"$"]


def old_skill_lines(files):
    """旧いスキル名の 4 つの検索に当たる行（目印の行と CHANGELOG は除く）。files は (パス, 本文)。"""
    out = []
    for path, text in files:
        if path == "CHANGELOG":
            continue
        for i, line in enumerate(text.splitlines(), 1):
            if LEGACY_MARK not in line and any(re.search(e, line) for e in SKILL_SEARCHES):
                out.append(f"{path}:{i}")
    return out


def unlisted_skills(folders, locked):
    """cpt- でなく、skills-lock.json にもないスキルのフォルダ。"""
    return sorted(n for n in folders if not n.startswith("cpt-") and n not in locked)


def t_skills(tmp):
    """スキル名の cpt- 化（SPEC の A3、合格条件 4）。"""
    print("skills：.claude/skills/ のフォルダ")
    sk = ROOT / ".claude" / "skills"
    have = sorted(d.name for d in sk.iterdir() if d.is_dir())
    own = [n for n in have if n.startswith("cpt-")]
    ok(own == sorted(SKILL_NAMES), f"cpt- を付けたスキルは {len(SKILL_NAMES)} 個 {own}")
    lock = ROOT / "skills-lock.json"
    locked = set(json.loads(lock.read_text(encoding="utf-8")).get("skills", {})) if lock.is_file() else set()
    ok(not unlisted_skills(have, locked), f"cpt- 以外のフォルダは skills-lock.json に載るものだけ {unlisted_skills(have, locked)}")
    ok(unlisted_skills(["cpt-go", "find-skills", "x"], {"find-skills"}) == ["x"], "負例：記録にないフォルダを見つける")
    have = own
    r = run(TOOLS / "check_skill.py", *(sk / n for n in have))
    ok(r.returncode == 0 and "警告" not in r.stdout.replace("警告 0", ""), f"すべて check_skill.py を通る（name とフォルダ名も一致） {r.stdout.strip()[-120:]!r}")

    print("skills：旧い名前の参照")
    ls = git(ROOT, "ls-files")
    sys.path.insert(0, str(TOOLS))
    import plans
    if ls.returncode != 0 or [x for x in plans.read_rows(ROOT)]:
        print("  --  テンプレートのリポジトリではないので数えない")
    else:
        files = []
        for f in ls.stdout.splitlines():
            try:
                files.append((f, (ROOT / f).read_text(encoding="utf-8")))
            except (OSError, UnicodeDecodeError):
                continue
        hit = old_skill_lines(files)
        ok(not hit, f"4 つの検索が 0 行（{len(hit)} 行） {hit[:6]}")
    bad = [("a.md", "次は /" + OLD_SKILLS[1] + " で"), ("b.md", "skills/" + OLD_SKILLS[3] + "/SKILL.md"), ("c.md", "`" + OLD_SKILLS[2] + "`"),
           ("d.md", "name: " + OLD_SKILLS[6]), ("e.md", "06_" + OLD_SKILLS[4] + "/ と /cpt-" + OLD_SKILLS[3]), ("f.md", "/" + OLD_SKILLS[0] + " # " + LEGACY_MARK)]
    ok(old_skill_lines(bad) == ["a.md:1", "b.md:1", "c.md:1", "d.md:1"], f"負例：数え方 {old_skill_lines(bad)}")


def guide_skills(text):
    """USAGE-GUIDE.md の表の行にある呼び出し名（/cpt-xxx）の集合。"""
    return {m for line in text.splitlines() if line.startswith("|") for m in re.findall(r"`/(cpt-[a-z0-9-]+)`", line)}


def guide_gaps(skill_dirs, text):
    """(案内に載っていないスキル, 案内にあってフォルダがないスキル)。"""
    have = guide_skills(text)
    return sorted(set(skill_dirs) - have), sorted(have - set(skill_dirs))


def t_guide(tmp):
    """使い方の案内と /cpt-help（SPEC の A4、合格条件 7）。"""
    print("guide：USAGE-GUIDE.md とスキルの突き合わせ")
    gp = ROOT / "_examples" / "USAGE-GUIDE.md"
    text = gp.read_text(encoding="utf-8") if gp.is_file() else ""
    dirs = [d.name for d in (ROOT / ".claude" / "skills").iterdir() if d.is_dir() and d.name.startswith("cpt-")]
    missing, extra = guide_gaps(dirs, text)
    ok(bool(text) and not missing and not extra, f"スキルがすべて表に載り、ないスキルは載っていない（漏れ {missing}／余り {extra}）")
    cut = "\n".join(l for l in text.splitlines() if "`/cpt-go`" not in l)
    ok(guide_gaps(dirs, cut)[0] == ["cpt-go"], "負例：表の行を消した案内は、漏れを見つける")
    tools = set(re.findall(r"([a-z_]+\.py)", text))
    gone = sorted(t for t in tools if not (TOOLS / t).is_file())
    ok(len(tools) >= 8 and not gone, f"案内のスクリプト {len(tools)} 個がすべて _tools/ にある {gone}")

    print("guide：adopt は案内を配り、--update で新しくする（/cpt-help が読むため）")
    ad = tmp / "ad"
    ad.mkdir()
    r = run(TOOLS / "adopt.py", "--target", ad, "--apply")
    g = ad / "_examples" / "USAGE-GUIDE.md"
    ok(r.returncode == 0 and g.is_file() and g.read_text(encoding="utf-8") == text, "adopt --apply で案内を置く")
    if g.is_file():
        g.write_text("# 古い案内\n", encoding="utf-8")
    r = run(TOOLS / "adopt.py", "--target", ad, "--update", "--apply")
    bk = list((ad / ".work" / "backup").glob("adopt-backup-*/_examples/USAGE-GUIDE.md"))
    ok(r.returncode == 0 and g.is_file() and g.read_text(encoding="utf-8") == text and len(bk) == 1, "--update --apply で新しくし、上書き前の写しを残す")

    print("guide：cpt-help は読むだけ")
    hp = ROOT / ".claude" / "skills" / "cpt-help" / "SKILL.md"
    h = hp.read_text(encoding="utf-8") if hp.is_file() else ""
    allow = re.findall(r"^allowed-tools:\s*(.*)$", h, re.M)
    deny = re.findall(r"^disallowed-tools:\s*(.*)$", h, re.M)
    ok(allow == ["Read, Grep, Glob"], f"allowed-tools は Read, Grep, Glob だけ {allow}")
    names = {x.strip() for x in (deny[0] if deny else "").split(",")}
    ok({"Bash", "Write", "Edit"} <= names, f"disallowed-tools で Bash・Write・Edit を外している（allowed-tools は制限にならないため） {deny}")
    ok("USAGE-GUIDE.md" in h and "status.py" in h, "案内の読み先と、現状を聞かれたときの回し先（status.py）が書かれている")
    now = [l for l in h.splitlines() if "今どうなってる" in l and l.startswith("-")]
    ok(len(now) == 1 and "/cpt-summary" in now[0], f"「今どうなってる？」の回し先は /cpt-summary {now}")


FS_ARGS = ["--yes", "skills@1.10.1", "install", "--frozen-lockfile", "-a", "claude-code"]


def fake_npx(folder, code=0):
    """PATH の先頭に置く偽の npx。呼ばれた引数・DISABLE_TELEMETRY・場所を log に書き、code で終わる。ネットは使わない。"""
    folder.mkdir(parents=True, exist_ok=True)
    log = folder / "npx.log"
    f = folder / "npx"
    f.write_text("#!/bin/sh\n{ pwd; echo \"$DISABLE_TELEMETRY\"; printf '%%s\\n' \"$@\"; } >> '%s'\nexit %d\n" % (log, code), encoding="utf-8")
    f.chmod(0o755)
    return log


def template_copy_dir(tmp, name):
    d = tmp / name
    shutil.copytree(ROOT, d, ignore=shutil.ignore_patterns(".git", ".work", ".agents", "find-skills", "__pycache__"))
    return d


def put_skill(base):
    d = base / "find-skills"
    d.mkdir(parents=True)
    (d / "SKILL.md").write_text("---\nname: find-skills\ndescription: 試し\n---\n", encoding="utf-8")
    return d


def t_external(tmp):
    """外から入れるスキル find-skills（SPEC の A5、合格条件 9）。"""
    print("external：skills-lock.json")
    lock = ROOT / "skills-lock.json"
    try:
        data = json.loads(lock.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    e = data.get("skills", {}).get("find-skills", {})
    ok(data.get("version") == 2 and all(e.get(k) for k in ("source", "sourceType", "skillPath", "commit", "computedHash")), f"版 2 で、find-skills の記録に空の項目がない {sorted(e)}")
    ok(bool(re.fullmatch(r"[0-9a-f]{40}", e.get("commit", ""))) and bool(re.fullmatch(r"[0-9a-f]{64}", e.get("computedHash", ""))), "commit は 40 桁、computedHash は 64 桁の 16 進")

    home = tmp / "home"
    home.mkdir()
    env = {**os.environ, "HOME": str(home)}
    mark = "find-skills が入っていません"

    def sh(d, *args, extra=None, inp=""):
        return subprocess.run([sys.executable, *map(str, args)], cwd=d, env={**env, **(extra or {})}, input=inp, capture_output=True, text=True)

    print("external：doctor の注意（NG にしない）")
    c = template_copy_dir(tmp, "c")
    r1 = sh(c, "_tools/doctor.py")
    lines = [l for l in r1.stdout.splitlines() if mark in l]
    ok(len(lines) == 1 and lines[0].lstrip().startswith("--") and " ".join(FS_ARGS) in lines[0], f"入っていないと「注意」と入れるコマンドを出す {lines[:1]}")
    put_skill(c / ".agents" / "skills")
    r2 = sh(c, "_tools/doctor.py")
    ng = lambda r: [l for l in r.stdout.splitlines() if l.strip().startswith("NG")]
    ok(mark not in r2.stdout and ng(r1) == ng(r2), "入っていれば出さない。NG の数は変わらない")
    (c / "skills-lock.json").write_text("{壊れた", encoding="utf-8")
    ok(any("skills-lock.json" in l for l in ng(sh(c, "_tools/doctor.py"))), "負例：壊れた skills-lock.json は NG")

    print("external：起動時の点検")
    h = template_copy_dir(tmp, "h")
    hook_file = h / ".claude" / "hooks" / "session_start.py"
    run_hook = lambda: sh(h, hook_file, extra={"CLAUDE_PROJECT_DIR": str(h)}, inp=json.dumps({"cwd": str(h)})).stdout
    out = run_hook()
    ok(out.count(mark) == 1 and " ".join(FS_ARGS) in out, f"入っていないと 1 行で知らせる {out.strip()[-80:]!r}")
    cfg = h / ".claude" / "hooks" / "config.json"
    conf = json.loads(cfg.read_text(encoding="utf-8"))
    ok(conf.get("find_skills_notice") == "on", "config.json の既定は find_skills_notice が on")
    cfg.write_text(json.dumps({**conf, "find_skills_notice": "off"}, ensure_ascii=False), encoding="utf-8")
    ok(mark not in run_hook(), "find_skills_notice が off なら出ない")
    cfg.write_text(json.dumps(conf, ensure_ascii=False), encoding="utf-8")
    d = put_skill(home / ".claude" / "skills")
    ok(mark not in run_hook(), "利用者のフォルダ（~/.claude/skills）に入っていれば出ない")
    shutil.rmtree(d)
    (h / "skills-lock.json").write_text('{"version": 2, "skills": {}}\n', encoding="utf-8")
    ok(mark not in run_hook(), "skills-lock.json から外したプロジェクトでは出ない")

    print("external：setup.py")
    s = template_copy_dir(tmp, "s")
    log = fake_npx(tmp / "bin")
    path = {"PATH": f"{tmp / 'bin'}{os.pathsep}{os.environ.get('PATH', '')}"}
    r = sh(s, "_tools/setup.py", "--answers", "_examples/answers/browser-game.json", extra=path)
    ok(r.returncode == 0 and not log.exists() and " ".join(FS_ARGS) in r.stdout, f"--answers では npx を呼ばず、入れるコマンドを表示する {r.stderr.strip()[-80:]!r}")

    def offer(root, answer, code=0, bin_name="b"):
        lg = fake_npx(tmp / bin_name, code)
        src = ("import sys; sys.path.insert(0, '_tools'); import skills_ext\n"
               "def ask(q):\n    print(q)\n    a = sys.argv[1]\n    if a == 'EOF': raise EOFError\n    return a\n"
               "skills_ext.offer_install(__import__('pathlib').Path('.'), ask=ask)\n")
        r = sh(root, "-c", src, answer, extra={"PATH": f"{tmp / bin_name}{os.pathsep}/usr/bin{os.pathsep}/bin", "DISABLE_TELEMETRY": ""})
        return r, (lg.read_text(encoding="utf-8").splitlines() if lg.exists() else None)

    o = template_copy_dir(tmp, "o")
    r, called = offer(o, "", bin_name="b0")
    ok(r.returncode == 0 and "[y/N]" in r.stdout and called is None and " ".join(FS_ARGS) in r.stdout, "Enter だけ（既定はいいえ）では実行せず、コマンドを示す")
    r, called = offer(o, "y", bin_name="b1")
    ok(r.returncode == 0 and called is not None and Path(called[0]).resolve() == o.resolve() and called[1] == "1" and called[2:] == FS_ARGS,
       f"y で、プロジェクトのフォルダから固定した版を、利用状況の送信を止めて実行する {called} {r.stderr.strip()[-80:]!r}")
    r, called = offer(o, "n", bin_name="b2")
    ok(r.returncode == 0 and called is None and " ".join(FS_ARGS) in r.stdout, "n なら実行せず、後で入れるコマンドを示す")
    r, called = offer(o, "EOF", bin_name="b3")
    ok(r.returncode == 0 and called is None, "入力がない（EOF）なら実行しない")
    r, called = offer(o, "y", code=1, bin_name="b4")
    ok(r.returncode == 0 and called is not None and "失敗" in r.stdout and " ".join(FS_ARGS) in r.stdout, "npx が失敗しても止めず、コマンドを示す")
    put_skill(o / ".claude" / "skills")
    r, called = offer(o, "y", bin_name="b5")
    ok(r.returncode == 0 and called is None and "[y/N]" not in r.stdout, "入っていれば聞かない")
    i = template_copy_dir(tmp, "i")
    log2 = fake_npx(tmp / "b6")
    src = ("import sys, json, builtins; sys.path.insert(0, '_tools'); import setup\n"
           "a = json.load(open('_examples/answers/browser-game.json', encoding='utf-8'))\n"
           "setup.ask = lambda q: a.get(q['key'], '')\n"
           "builtins.input = lambda q='': (print(q), 'y' if 'find-skills' in q else '')[1]\n"
           "sys.argv = ['setup.py']; setup.main()\n")
    r = sh(i, "-c", src, extra={"PATH": f"{tmp / 'b6'}{os.pathsep}/usr/bin{os.pathsep}/bin", "GITIGNORE_OFFLINE": "1"})
    ok(r.returncode == 0 and log2.exists() and "find-skills" in r.stdout, f"端末で答えるセットアップは、最後に聞いて実行する {r.stderr.strip()[-100:]!r}")

    print("external：権限・決まり・配布")
    ask_rules = json.loads((ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))["permissions"]["ask"]
    ok({"Bash(npx skills:*)", "Bash(npx --yes skills*)", "Bash(npx -y skills*)", "Bash(DISABLE_TELEMETRY=1 npx*)"} <= set(ask_rules), "settings.json の ask に npx skills の形がある")
    rules = (ROOT / "CLAUDE.md").read_text(encoding="utf-8")
    ok("find-skills" in rules and "skills-lock.json" in rules and "`-g`" in rules, "CLAUDE.md に、探し方と、承認と記録の決まり（-g を使わない）がある")
    sg = ROOT / "_examples" / "SETUP-GUIDE.md"
    ok(sg.is_file() and " ".join(FS_ARGS) in sg.read_text(encoding="utf-8"), "セットアップの案内に、同じ版の入れるコマンドがある")
    ad = tmp / "ad"
    ad.mkdir()
    r = run(TOOLS / "adopt.py", "--target", ad, "--apply")
    ok(r.returncode == 0 and (ad / "skills-lock.json").is_file() and (ad / ".claude" / "skills" / "cpt-grill-me" / "LICENSE").is_file(), "adopt --apply で skills-lock.json とスキルの LICENSE を配る")
    mine = '{"version": 2, "skills": {"x": {}}}\n'
    (ad / "skills-lock.json").write_text(mine, encoding="utf-8")
    r = run(TOOLS / "adopt.py", "--target", ad, "--update", "--apply")
    ok(r.returncode == 0 and (ad / "skills-lock.json").read_text(encoding="utf-8") == mine, "--update は利用者の skills-lock.json を変えない")

    print("external：入れた本体は git で管理せず、配らない")
    z = template_copy_dir(tmp, "z")
    put_skill(z / ".agents" / "skills")
    os.symlink("../../.agents/skills/find-skills", z / ".claude" / "skills" / "find-skills")
    git(z, "init", "-q")
    git(z, "add", "-A")
    tracked = git(z, "ls-files").stdout.splitlines()
    body = [f for f in tracked if f.startswith(".agents/") or f.startswith(".claude/skills/find-skills")]
    ok("skills-lock.json" in tracked and not body, f"skills-lock.json は追跡し、入れた本体とリンクは追跡しない {body}")
    to = tmp / "to"
    to.mkdir()
    r = run(z / "_tools" / "adopt.py", "--target", to, "--apply")
    ok(r.returncode == 0 and (to / ".claude" / "skills" / "cpt-go").is_dir() and not os.path.lexists(to / ".claude" / "skills" / "find-skills"), "adopt は、テンプレートに入っている外のスキルを配らない")
    gi = (to / ".gitignore").read_text(encoding="utf-8").splitlines()
    ok(".agents/skills/find-skills/" in gi and ".claude/skills/find-skills" in gi, "adopt が置く .gitignore にも、同じ 2 行がある")
    team = git_repo(tmp / "team", {".agents/skills/team-skill/SKILL.md": "a\n"})
    r = run(z / "_tools" / "adopt.py", "--target", team, "--apply")
    (team / ".agents" / "skills" / "team-skill" / "extra.md").write_text("x\n", encoding="utf-8")
    own = git(team, "check-ignore", "-q", ".agents/skills/team-skill/extra.md").returncode
    ok(r.returncode == 0 and own == 1, f"後付けで、もとからある .agents/skills のスキルは無視しない（check-ignore {own}）")

    print("external：cpt-grill-me")
    g = ROOT / ".claude" / "skills" / "cpt-grill-me"
    body = (g / "SKILL.md").read_text(encoding="utf-8") if (g / "SKILL.md").is_file() else ""
    lic = (g / "LICENSE").read_text(encoding="utf-8") if (g / "LICENSE").is_file() else ""
    ok("mattpocock/skills" in body and "5863806" in body and "MIT" in body, "出所（リポジトリとコミット）と MIT の表示がある")
    ok("Copyright (c) 2026 Matt Pocock" in lic and "Permission is hereby granted" in lic, "LICENSE に著作権表示と許諾の文がある")
    ok("AskUserQuestion" in body and "4 " in body and "推奨" in body, "質問の出し方（選択式、1 回 4 問まで、推奨）が書かれている")
    for n in ("cpt-setup-project", "cpt-next-cycle"):
        ok("/cpt-grill-me" in (ROOT / ".claude" / "skills" / n / "SKILL.md").read_text(encoding="utf-8"), f"{n} から /cpt-grill-me を案内する")


SUMMARY_HEADS = ["目的", "計画の一覧と状態", "今の計画の合格条件とマイルストーン", "決定事項", "スキルと外部スキル", "git の状態", "待ち"]


def summary_sections(text):
    """summary.py の出力を、## の見出しごとの中身（空でない行）に分ける。"""
    out, cur = {}, None
    for line in text.splitlines():
        if line.startswith("## "):
            cur = line[3:].strip()
            out[cur] = []
        elif cur is not None and line.strip():
            out[cur].append(line)
    return out


def summary_gaps(text):
    """7 つの節のうち、ないか、中身が 1 行もないもの。"""
    sec = summary_sections(text)
    return [h for h in SUMMARY_HEADS if not sec.get(h)]


def t_summary(tmp):
    """状況のまとめ summary.py と /cpt-summary（SPEC の A7、合格条件 8）。"""
    home = tmp / "home"
    home.mkdir()
    env = {**os.environ, "HOME": str(home)}

    def sh(d, *args):
        return subprocess.run([sys.executable, *map(str, args)], cwd=d, env=env, input="", capture_output=True, text=True)

    print("summary：セットアップ前")
    c = template_copy_dir(tmp, "c")
    r = sh(c, "_tools/summary.py")
    ok(r.returncode == 0 and "計画がない" in r.stdout and len(r.stdout.strip().splitlines()) == 1, f"終了コード 0 で「計画がない」の 1 行 {r.stdout.strip()[:80]!r} {r.stderr.strip()[-80:]!r}")

    print("summary：セットアップ直後")
    r = sh(c, "_tools/setup.py", "--answers", "_examples/answers/browser-game.json")
    ok(r.returncode == 0, f"試しのコピーを setup する {r.stderr.strip()[-80:]!r}")
    git_repo(c)
    r = sh(c, "_tools/summary.py")
    ok(r.returncode == 0 and not summary_gaps(r.stdout), f"7 つの節がすべて出て、各節に 1 行以上ある（欠け {summary_gaps(r.stdout)}） {r.stderr.strip()[-80:]!r}")
    heads = list(summary_sections(r.stdout))
    ok(heads == SUMMARY_HEADS, f"節の名前と順番が決まっている {heads}")
    ok(summary_gaps(r.stdout.replace("## 待ち", "## ほか")) == ["待ち"] and summary_gaps("## 目的\n\n## 待ち\nx\n")[0] == "目的", "負例：節がない・中身がないのを見つける")
    sec = summary_sections(r.stdout)
    ok(any("0 件" in l for l in sec.get("決定事項", [])) and any("0 件" in l for l in sec.get("待ち", [])), "決定と待ちがないときは「0 件」（見本の行は数えない）")
    ok(any("find-skills" in l and "入っていない" in l for l in sec.get("スキルと外部スキル", [])) and any("cpt-summary" in l for l in sec.get("スキルと外部スキル", [])),
       "スキルの一覧と、記録にある外部スキルが入っているかを出す")

    print("summary：中身があるとき")
    pf = pdir(c)
    spec = pf / "SPEC.md"
    text = spec.read_text(encoding="utf-8")
    text = text.replace("1. [要記入: 合格条件。例", "1. 目印の合格条件 CRIT [要記入: 例", 1).replace("| M2 | [要記入] | [要記入] | 未着手 |", "| M2 | 目印の作業 MILE | 検査 | 済 |")
    spec.write_text(text, encoding="utf-8")
    dec = c / "DECISIONS.md"
    rows = "".join(f"| 2026-01-0{i} | 目印の決定 D{i} | 理由 | x |\n" for i in range(1, 8))
    d = dec.read_text(encoding="utf-8").replace("\n## 学び", rows + "\n## 学び", 1)
    d = re.sub(r"\n\n(\| 2026-01-01 )", r"\n\1", d)
    dec.write_text(d, encoding="utf-8")
    pg = pf / "PROGRESS.md"
    pg.write_text(pg.read_text(encoding="utf-8").replace("|---|---|---|---|\n", "|---|---|---|---|\n| 承認 | 目印の待ち WAIT | 2026-01-02 | 会話 |\n", 1), encoding="utf-8")
    git_repo(c / "03_outputs" / "app", {"a.txt": "a\n"})
    git_repo(c / "00_references" / "secret-repo", {"a.txt": "a\n"})
    git_repo(c / ".work" / "scratch-repo", {"a.txt": "a\n"})
    git_repo(c / "vendor" / "lib", {"a.txt": "a\n"})
    r = sh(c, "_tools/summary.py")
    sec = {k: "\n".join(v) for k, v in summary_sections(r.stdout).items()}
    now = sec.get("今の計画の合格条件とマイルストーン", "")
    ok("CRIT" in now and "MILE" in now and "済" in now and "M1" in now and "次の一手" in now, "合格条件、マイルストーンの状態、現在地を出す")
    dd = sec.get("決定事項", "")
    ok("7 件" in dd and "D7" in dd and "D3" in dd and "D2" not in dd and dd.index("D7") < dd.index("D3"), f"決定は件数と、新しい順の 5 件 {dd.splitlines()[:2]}")
    ok("1 件" in sec.get("待ち", "") and "WAIT" in sec.get("待ち", ""), "待ちの件数と中身を出す")
    g = sec.get("git の状態", "")
    ok("ブランチ" in g and "未コミット" in g and "03_outputs/app" in g and "vendor/lib" in g, f"ブランチ、未コミット、別のリポジトリを出す {g!r}")
    ok("secret-repo" not in r.stdout and "scratch-repo" not in r.stdout, "00_references/ と .work/ の中の名前は出さない")
    ok(str(c) not in r.stdout and str(c.resolve()) not in r.stdout, "絶対パスは出さない")
    snap = lambda: sorted((p.relative_to(c).as_posix(), p.read_bytes()) for p in c.rglob("*") if p.is_file() and ".git" not in p.parts and "__pycache__" not in p.parts)
    before = snap()
    sh(c, "_tools/summary.py")
    ok(before == snap(), "読むだけ（ファイルを変えない）")

    print("summary：締めた後と、承認待ちの計画")
    r1 = sh(c, "_tools/cycle.py", "close", "--apply")
    r = sh(c, "_tools/summary.py")
    ok(r1.returncode == 0 and r.returncode == 0 and not summary_gaps(r.stdout) and "締め" in r.stdout and "計画がない" not in r.stdout,
       f"すべて締めた状態でも 7 つの節を出す（欠け {summary_gaps(r.stdout)}）")
    r1 = sh(c, "_tools/cycle.py", "start")
    nd = pdir(c)
    plan = nd / "PLAN.md"
    if plan.is_file():
        plan.write_text(plan.read_text(encoding="utf-8").replace("[要記入: 目的]", "目印の次の目的 NEXT").replace("1. [要記入: 合格条件]", "1. 目印の次の条件 NCRIT"), encoding="utf-8")
    r = sh(c, "_tools/summary.py")
    sec = {k: "\n".join(v) for k, v in summary_sections(r.stdout).items()}
    ok(r1.returncode == 0 and "NEXT" in sec.get("目的", "") and "NCRIT" in sec.get("今の計画の合格条件とマイルストーン", "") and "承認待ち" in sec.get("計画の一覧と状態", ""),
       "承認待ちの計画は PLAN.md から読む")
    (nd / "PROGRESS.md").write_bytes(b"\xff\xfe\x00")
    dec.write_bytes(b"\xff\xfe\x00")
    r = sh(c, "_tools/summary.py")
    ok(r.returncode == 0 and not summary_gaps(r.stdout) and "読めない" in r.stdout, "PROGRESS.md と DECISIONS.md が読めなくても止まらない")

    print("summary：外に出してはいけないものを伏せる")
    h = template_copy_dir(tmp, "mask")
    sh(h, "_tools/setup.py", "--answers", "_examples/answers/browser-game.json")
    fresh = sh(h, "_tools/summary.py").stdout
    ok("[要記入:" not in fresh and "3 件（うち未記入 3 件）" in fresh, "未記入の合格条件はそう数え、ひな形の例文は出さない")
    git_repo(h)
    hp = pdir(h)
    hs = hp / "SPEC.md"
    orig = hs.read_text(encoding="utf-8")
    key = "sk" + "-ant-" + "A" * 24
    users, home_ = "/Us" + "ers/taro", "/ho" + "me/hanako"  # 公開前の検査に当たらないように組み立てる
    secret = (f"資料は {users}/client-A/mitsumori.xlsx と 00_references/kokyaku.pdf、鍵は {key}\n"
              "`00_references/kokyaku keiyaku.pdf` と ~/memo/uchiwa.md と .work/draft-x.md と taro@example.com\n"
              "<!-- 内部メモ\nNAIBU\n-->\n置き場は 00_references/ です\n")
    hs.write_text(orig.replace("## 目的\n", "## 目的\n" + secret, 1), encoding="utf-8")
    hd = h / "DECISIONS.md"
    dtext = hd.read_text(encoding="utf-8")

    def put_decisions(rows):
        t = dtext.replace("\n## 学び", "\n" + rows + "\n## 学び", 1)
        hd.write_text(re.sub(r"\n\n+(\| 2026-)", r"\n\1", t), encoding="utf-8")

    put_decisions(f"| 2026-03-03 | 新しい決定 NEWEST | `a|b` で区切る PIPE | x |\n| 2026-01-01 | 古い決定 OLDEST | {home_}/key.pem を使う | x |\n")
    pg = hp / "PROGRESS.md"
    pgo = pg.read_text(encoding="utf-8")
    pg.write_text(pgo.replace("|---|---|---|---|\n", f"|---|---|---|---|\n| 承認 | {users}/keys/prod.pem の利用 | 2026-01-02 | 会話 |\n\n補足\n\n| 名前 | 値 |\n|---|---|\n| SECOND | x |\n", 1), encoding="utf-8")
    lk = h / "skills-lock.json"
    j = json.loads(lk.read_text(encoding="utf-8"))
    j["skills"]["local-skill"] = {"source": f"{users}/skills/local"}
    lk.write_text(json.dumps(j), encoding="utf-8")
    r = sh(h, "_tools/summary.py")
    leaked = [w for w in ("taro", "hanako", "mitsumori", "kokyaku", "keiyaku", "uchiwa", "draft-x", "example.com", key[:12], "NAIBU", "-->") if w in r.stdout]
    ok(r.returncode == 0 and not leaked and "（伏せ字）" in r.stdout and "置き場は 00_references/ です" in r.stdout,
       f"絶対パス、00_references/・.work/ の下、メール、鍵、HTML コメントは出さない {leaked}")
    sec = {k: "\n".join(v) for k, v in summary_sections(r.stdout).items()}
    dd = sec.get("決定事項", "")
    ok("`a|b` で区切る PIPE" in dd and dd.find("NEWEST") < dd.find("OLDEST"), f"決定は日付の新しい順。` の中の | で切らない {dd!r}")
    ok("1 件" in sec.get("待ち", "") and "SECOND" not in sec.get("待ち", ""), f"待ちは最初の表だけを数える {sec.get('待ち')!r}")
    pg.write_text(pgo, encoding="utf-8")
    hd.write_text(dtext.replace("## 決定\n", "## 決定事項\n\n- 箇条書きの決定\n\n## 旧\n", 1), encoding="utf-8")
    dd = "\n".join(summary_sections(sh(h, "_tools/summary.py").stdout).get("決定事項", []))
    ok("数えられない" in dd, f"表のない決定の節を「0 件」にしない {dd!r}")
    hd.write_text(dtext, encoding="utf-8")

    print("summary：仕様の書き方が違うとき")

    def now_with(heading, body):
        t = re.sub(rf"(?ms)^(## {heading}[^\n]*\n).*?(?=^## )", lambda m: m.group(1) + body + "\n", orig, count=1)
        hs.write_text(t, encoding="utf-8")
        return "\n".join(summary_sections(sh(h, "_tools/summary.py").stdout).get("今の計画の合格条件とマイルストーン", []))

    for label, body, want in [("表", "| # | 条件 |\n|---|---|\n| 1 | ZA |\n| 2 | ZB |\n", "合格条件：2 件"), ("箇条書き", "- ZA\n- ZB\n", "合格条件：2 件"),
                              ("1) の番号", "1) ZA\n2) ZB\n", "合格条件：2 件"), ("文章", "ZA と ZB を満たす\n", "数えられない")]:
        o_ = now_with("合格条件", body)
        ok(want in o_ and "ZA" in o_ and "ZB" in o_, f"合格条件が{label}でも、中身を出す {o_[:200]!r}")
    long = "長" * 220 + "（確認：TAIL）"
    o_ = now_with("合格条件", f"1. 起動する（確認：\n   WRAP が 0）\n   - (a) SUB\n2. {long}\n")
    ok("合格条件：2 件" in o_ and "WRAP" in o_ and "SUB" in o_ and "TAIL" in o_, "折り返し、下位の項目、長い行を切り落とさない")
    hs.write_text(orig.replace("## 合格条件", "## 合格条件の変更の記録\n1. OLDCRIT\n\n## 合格条件", 1), encoding="utf-8")
    o_ = sh(h, "_tools/summary.py").stdout
    ok("OLDCRIT" not in o_ and "3 件（うち未記入 3 件）" in o_, "「合格条件の変更の記録」の節を、合格条件にしない")
    o_ = now_with("マイルストーン", "### M1\nZMILE\n")
    ok("ZMILE" in o_ and "マイルストーン：0 件" not in o_, "マイルストーンが表でなくても、中身を出す")
    hs.write_text(orig, encoding="utf-8")

    print("summary：無視している場所のリポジトリと、崩れた計画の表")
    (h / ".gitignore").write_text((h / ".gitignore").read_text(encoding="utf-8") + "tmp/\n", encoding="utf-8")
    for d_ in ("secrets/customer-A", "tmp/client-Acme", ".claude/worktrees/feature-x", "03_outputs/app"):
        git_repo(h / d_, {"a.txt": "a\n"})
    o_ = sh(h, "_tools/summary.py").stdout
    ok("customer-A" not in o_ and "client-Acme" not in o_ and "feature-x" not in o_ and "03_outputs/app" in o_ and "名前は出さない" in o_,
       "無視している場所のリポジトリは名前を出さず数だけ。03_outputs/ の成果物は出す")
    idx = h / "04_plans" / "README.md"
    it = idx.read_text(encoding="utf-8")
    row = next(l for l in it.splitlines() if l.startswith("|") and hp.name in l)
    for label, bad in [("列が崩れた行", row + " A | B |"), ("決まりにない状態", row.replace("進行中", "作業中"))]:
        idx.write_text(it.replace(row, bad), encoding="utf-8")
        r = sh(h, "_tools/summary.py")
        ok(r.returncode == 0 and "計画がない（" not in r.stdout and "doctor.py" in r.stdout and "次は /cpt-next-cycle" not in r.stdout,
           f"{label}：セットアップ前や締めた後と言わず、doctor.py を案内する")
    idx.write_text(it, encoding="utf-8")

    print("summary：伏せ字の抜けと伏せすぎ")
    sys.path.insert(0, str(TOOLS))
    import status as st
    import summary as sm
    u = "/Us" + "ers/"
    leaks = [("00_references/見積書（株式会社ABC）.pdf", "ABC"), ("00_references/顧客A 契約書.pdf", "契約書"), ("00_references/株式会社ABC、第2版.pdf", "第2版"),
             ("00_references/「ABC社」提案.pdf", "ABC"), ("00_references\\顧客A.pdf", "顧客A"), ("00_References/顧客A.pdf", "顧客A"), ("00_references/**/顧客A.pdf", "顧客A"),
             ("00_references/README.md-顧客A版.pdf", "顧客A"), (u + "taro/顧客A（旧）/契約.pdf", "契約"), (u + "Taro Yamada/proj/a.txt", "Yamada"),
             ("file://" + u + "taro/clientA/x.md", "clientA"), ("path:" + u + "taro/proj", "taro"), ("PATH=/usr/bin:" + u + "taro/bin", "taro"),
             ("C:/Us" + "ers/taro/Documents/a.xlsx", "taro"), ("\\\\fileserver\\share\\顧客A\\見積.xlsx", "顧客A"), ("/data/clients/acme/x.csv", "acme"),
             ("/workspaces/acme-internal/src", "acme"), ("~taro/work/a", "taro"), ("<!-- 顧客は ABC 社。単価 100 万", "ABC"),
             ("postgres://admin:S3cretPass@10.0.0.5/db", "S3cret"), ("sk-" + "A" * 30, "AAAAAAAA"), ("AI" + "za" + "B" * 35, "BBBBBBBB"),
             ("xo" + "xp-" + "1" * 30, "11111111"), ("gl" + "pat-" + "C" * 20, "CCCCCCCC"), ("password: hunter2", "hunter2"),
             ("-----BEGIN " + "PRIVATE KEY-----\nMIIEBODY\n-----END " + "PRIVATE KEY-----", "MIIEBODY")]
    bad_ = [t for t, w in leaks if w in sm.clean(t)]
    ok(not bad_, f"よくある形のパス、名前、鍵は残らない {bad_}")
    stuck = [t for t, w in leaks if any(w in sm.clean(pre + t) for pre in ("元データは", "出力先：", "サーバーの", "「", "（"))]
    ok(not stuck, f"直前が日本語でも残らない {stuck}")
    pw = "Abc12345" + "xyz"
    said = [f"APIキー：{pw}", f"パスワードは {pw}", f"パスワードは「{pw}」", f'"password": "{pw}"', f"APIトークン={pw}", f"PW: {pw}"]
    stay = [t for t in said if pw in sm.clean(t)]
    ok(not stay, f"日本語でふつうに書く鍵とパスワードは残らない {stay}")
    head_ = "本文は `-----BEGIN " + "PRIVATE KEY` の行を探す\n次の行\n"
    ok("次の行" in sm.clean(head_) and sm.clean("「<!--」は書かない\n本文1\n<!-- x -->\n本文2") == "「<!--」は書かない\n本文1\n\n本文2"
       and sm.clean("~~~\n<!--\n~~~\n本文\n-->\n") == "~~~\n<!--\n~~~\n本文\n-->\n" and "NAIBU" not in sm.clean("目的 <!-- メモ\nNAIBU\n-->"),
       "鍵の見出しや <!-- の話をしても本文を消さず、本物のコメントは出さない")
    keep = ["パスワードは .env に置く", "token は git に入れない", "置き場は 00_references/ です", "`00_references/*` を無視する", "00_references/README.md を読む", "GET /home/ で 200、/var/ は 404", "icon@2x.png",
            "https://example.com/home/page", "03_outputs/app/main.py", "token の扱いを決めた", "10:30 に A/B を比べる", "`<!--` を出力に残さない", "`~/.claude/skills` にもないときだけ出す"]
    keep.append("成功率は約~1/3の想定")
    got = sm.clean("結果は.work/log.txt に出し、30 件すべて合格すること（確認：check.py）")
    ok(got == "結果は.work/（伏せ字） に出し、30 件すべて合格すること（確認：check.py）", f".work/ は名前だけを伏せ、後ろの条件を消さない {got!r}")
    changed = [t for t in keep if sm.clean(t) != t]
    ok(not changed, f"出してよい文は変えない {changed}")
    two = "a `<!--` を残さない\nb 残る\nc 残る\nd `-->` も残さない\n"
    ok(sm.clean(two) == two and sm.clean("x\n```\n<!--\n```\ny\n<!-- z -->\n") == "x\n```\n<!--\n```\ny\n\n", "` やコードブロックの中の <!-- で、本文を消さない")
    ok("ABC" not in sm.clip("ゲーム <!-- 依頼元は ABC 社 --> です"), "計画の表の説明のコメントも出さない")

    print("summary：節の選び方と件数、表の読み方")
    crit = lambda t: "\n".join(sm.criteria(t))
    for label, text, want, no in [
        ("記録の節が先", "## 合格条件を変えた記録\n- OLD\n## 合格条件と確認方法\n1. NEW\n", "NEW", "OLD"),
        ("変更履歴の節が先", "## 合格条件 変更履歴\n- OLD\n## 合格条件と確認方法\n1. NEW\n", "NEW", "OLD"),
        ("前の版の節が先", "## 前の版の合格条件\n1. OLD\n## 今回の合格条件\n1. NEW\n", "NEW", "OLD"),
        ("コードの中の ##", "## 合格条件\n1. A\n```\n## 見出し\n```\n2. B\n3. C\n", "合格条件：3 件", None),
        ("注記の箇条書きと表", "## 合格条件\n- 注記\n| # | 条件 |\n|---|---|\n| 1 | A |\n| 2 | B |\n| 3 | C |\n", "合格条件：3 件", None),
        ("番号と字下げなしの確認", "## 合格条件\n1. A\n- 確認：x\n2. B\n- 確認：y\n", "合格条件：2 件", None)]:
        got = crit(text)
        ok(want in got and (no is None or no not in got), f"{label} {got[:100]!r}")
    for head in ("## このサイクルのマイルストーン", "## 4. 実装のマイルストーン"):
        got = "\n".join(sm.milestones(head + "\n| # | 内容 | 状態 |\n|---|---|---|\n| M1 | ZM | 済 |\n"))
        ok("ZM" in got and "1 件" in got, f"{head} も読む {got!r}")
    dr = tmp / "dec"
    dr.mkdir()
    rows = "".join(f"| 2026-11-0{i} | D{i} | r | x |\n" for i in range(1, 7)) + "| 2026/12/09 | SLASH | r | x |\n| 12/10 | SHORT | r | x |\n"
    (dr / "DECISIONS.md").write_text("## 決定\n| 日付 | 決定 | 理由 | 記録 |\n|---|---|---|---|\n" + rows, encoding="utf-8")
    got = "\n".join(sm.decisions(dr, None))
    ok("SLASH" in got and "SHORT" in got, f"日付の書き方が混じっても、足した決定が落ちない {got!r}")
    wr = st.wait_rows("## 待ち\n| 種類 | 内容 |\n|---|---|\n| 承認 | A |\n| 判断 | B |\n\n| 種類 | 意味 |\n|---|---|\n| 承認 | x |\n")
    ok([r_[1] for r_ in wr] == ["A", "B"], f"凡例の表があっても、待ちの行を消さない {wr}")
    wr = st.wait_rows("## 待ち\n| いつから | 内容 |\n|---|---|\n| — | なし |\n")
    ok(wr == [], f"見出しが「種類」でない表と、「なし」の行は数えない {wr}")
    wr = st.wait_rows("## 待ち\n| いつから | 内容 |\n|---|---|\n| 2026-01-01 | E |\n")
    ok(wr == [["2026-01-01", "E"]], f"見出しが「種類」でない表の行は数える {wr}")
    head2 = "## 待ち\n| 種類 | 意味 |\n|---|---|\n| 承認 | x |\n\n| 種類 | 内容 | いつから | どこに |\n|---|---|---|---|\n| 承認 | A | d | w |\n"
    wr = st.wait_rows(head2 + "### 追加\n| 種類 | 内容 |\n|---|---|\n| 判断 | B |\n")
    ok([r_[1] for r_ in wr] == ["A", "B"], f"上に凡例の表があっても、下に待ちの表が続いても、待ちの行を数える {wr}")
    wr = st.wait_rows("## 待ち\n| 種類 | 内容 |\n|---|---|\n| 承認 | A |\n| -- | |\n")
    ok([r_[1] for r_ in wr] == ["A"], f"| -- | の行で、直前の待ちを消さない {wr}")
    ok(sm.table(["| M1 | ` の扱いを直す | 完了 |"]) == [["M1", "` の扱いを直す", "完了"]], "閉じていない ` があっても列を分ける")

    print("summary：/cpt-summary のスキル")
    sp = ROOT / ".claude" / "skills" / "cpt-summary" / "SKILL.md"
    s = sp.read_text(encoding="utf-8") if sp.is_file() else ""
    ok("_tools/summary.py" in s and "SUMMARY.md" in s and "上書き" in s and "00_references" in s, "summary.py を使い、SUMMARY.md を上書きし、秘匿の資料を書かないと決めている")
    ok("（伏せ字）" in s and "手で直さず" not in s, "貼る前に読み、残っていれば伏せると決めている")
    ok("渡す前に、利用者が読む" in s, "外に渡す前に利用者が読むと決めている")


GUIDES = ["SETUP-GUIDE.md", "USAGE-GUIDE.md", "CONTINUE-GUIDE.md"]


def broken_links(root, files):
    """files の中の相対リンクで、行き先がないもの。"""
    out = []
    for f in files:
        for target in re.findall(r"\]\(([^)\s]+)\)", f.read_text(encoding="utf-8")):
            path = target.split("#")[0]
            if path and "://" not in target and not (f.parent / path).exists():
                out.append(f"{f.relative_to(root).as_posix()} → {target}")
    return out


def doc_files(root):
    """利用者が読む文書とスキル（リンクを確かめる対象）。"""
    pats = ["README.md", "_examples/*.md", "_examples/prompts/*.md", "_tools/README.md", "_templates/README.md", ".claude/skills/*/SKILL.md"]
    return [f for pat in pats for f in sorted(root.glob(pat))]


def t_docs(tmp):
    """利用案内の文書（M14、SPEC の D44）。"""
    print("docs：README と案内の形")
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    n = len(readme.splitlines())
    ok(n <= 45 and all(f"](_examples/{g})" in readme for g in GUIDES) and "](CHANGELOG)" in readme, f"README.md は短く（{n} 行）、3 つの案内と CHANGELOG にリンクする")
    ok("自身のプロジェクト向けの README に書き換えてかまいません" in readme and "テンプレートの説明を受けたい時は、`/cpt-help` と入力して質問してください" in readme,
       "書き換えてよいことと、/cpt-help で聞けることを書いている")
    ex = ROOT / "_examples"
    ok(all((ex / g).is_file() for g in GUIDES + ["README.md"]) and not (ROOT / "docs").exists(), "_examples/ に目次と 3 つの案内があり、docs/ はない")
    old = [f.relative_to(ROOT).as_posix() for f in ROOT.rglob("*") if f.is_file() and f.suffix in (".md", ".py", ".json", "")
           and not {".git", ".work", "__pycache__"} & set(f.parts) and f.name not in ("CHANGELOG", "selftest.py")
           and re.search(r"usecases|setup-mcp-and-skills", f.read_text(encoding="utf-8", errors="ignore"))]
    ok(not old, f"docs/ の文書への参照が残っていない {old}")
    gone = broken_links(ROOT, doc_files(ROOT))
    ok(not gone, f"相対リンクがすべて存在する {gone}")
    bad = tmp / "bad.md"
    bad.write_text("[x](nai.md) [y](https://example.com) [z](#a)\n", encoding="utf-8")
    ok(broken_links(tmp, [bad]) == ["bad.md → nai.md"], "負例：切れたリンクを見つける")
    texts = {g: (ex / g).read_text(encoding="utf-8") if (ex / g).is_file() else "" for g in GUIDES}
    miss = sorted({t for x in texts.values() for t in re.findall(r"([a-z_]+\.py)", x)} - {f.name for d_ in (TOOLS, ROOT / ".claude" / "hooks") for f in d_.glob("*.py")})
    ok(all(texts.values()) and not miss, f"案内のスクリプトがすべて _tools/ か .claude/hooks/ にある {miss}")
    need = {"SETUP-GUIDE.md": ["後付け", "移行", "複製して改造", "知的作業", "専門作業", "adopt.py", "/cpt-setup-project", ".mcp.json"],
            "CONTINUE-GUIDE.md": ["/cpt-next-cycle", "03_outputs/", "--slug", "adopt.py", "harvest.py", "/cpt-handoff", "--update"],
            "USAGE-GUIDE.md": ["git で管理", "reviewer", "implementer", "/permissions", "check_publish.py"]}
    lack = [f"{g}:{w}" for g, ws in need.items() for w in ws if w not in texts[g]]
    ok(not lack, f"案内に、受け持つ内容がある {lack}")

    stale = [f.relative_to(ROOT).as_posix() for f in sorted(ROOT.glob("0*_*/README.md")) if "[README.md](../README.md)" in f.read_text(encoding="utf-8")]
    ok(not stale, f"フォルダの README が、区分の表を直下の README だと言っていない {stale}")

    print("docs：読み先と配布")
    h = (ROOT / ".claude" / "skills" / "cpt-help" / "SKILL.md").read_text(encoding="utf-8")
    ok(all(f"_examples/{g}" in h for g in GUIDES) and not re.search(r"^\d\. `README\.md`", h, re.M), "/cpt-help は 3 つの案内を読み、直下の README を読み先にしない")
    to = tmp / "adopted"
    to.mkdir()
    r = run(TOOLS / "adopt.py", "--target", to, "--apply")
    ok(r.returncode == 0 and all((to / "_examples" / g).is_file() for g in GUIDES), "adopt は 3 つの案内を置く")
    gone = broken_links(to, doc_files(to))
    ok(not gone, f"後付け先でもリンクが切れない {gone}")
    for g in GUIDES:
        if (to / "_examples" / g).is_file():
            (to / "_examples" / g).write_text("# 古い\n", encoding="utf-8")
    r = run(TOOLS / "adopt.py", "--target", to, "--update", "--apply")
    ok(r.returncode == 0 and all((to / "_examples" / g).is_file() and (to / "_examples" / g).read_text(encoding="utf-8") == texts[g] for g in GUIDES),
       "--update で 3 つの案内を新しくする")
    d = tmp / "doc2"
    shutil.copytree(ROOT, d, ignore=shutil.ignore_patterns(".git", ".work", "__pycache__"))
    for g in ("SETUP-GUIDE.md", "CONTINUE-GUIDE.md"):
        (d / "_examples" / g).unlink(missing_ok=True)
    out = run(d / "_tools" / "doctor.py", "--root", d).stdout
    ok(all(re.search(rf"NG\s.*_examples/{g}", out) for g in ("SETUP-GUIDE.md", "CONTINUE-GUIDE.md")), "案内がないと doctor は NG")


def t_rule(tmp):
    """RULE.md（SPEC の A8、合格条件 6）。"""
    print("rule：RULE.md と読み込み")
    rule = (ROOT / "RULE.md").read_text(encoding="utf-8")
    heads = [l[3:] for l in rule.splitlines() if l.startswith("## ")]
    ok(len(heads) == 5 and all(w in "".join(heads) for w in ("言語", "道具", "秘密", "命名", "その他")), f"RULE.md の 5 節 {heads}")
    ok("例" in rule, "RULE.md に例がある")
    claude = (ROOT / "CLAUDE.md").read_text(encoding="utf-8")
    ok("\n@RULE.md\n" in claude, "CLAUDE.md が @RULE.md で読み込む")
    retro = (ROOT / ".claude" / "skills" / "cpt-retro" / "SKILL.md").read_text(encoding="utf-8")
    ok("`RULE.md` のルールを足す" in retro and "`CLAUDE.md` のルールを足す" not in retro, "cpt-retro の提案先は RULE.md")
    fix = claude.split("## このファイルの直し方", 1)[-1]
    hist = (ROOT / "HISTORY.md").read_text(encoding="utf-8")
    ok("RULE.md" in fix and "`RULE.md` のルールの追加・削除" in hist and "`CLAUDE.md` のルールの追加・削除" not in hist,
       "CLAUDE.md の直し方と HISTORY.md も、ルールの足し先を RULE.md にしている")

    print("rule：doctor は RULE.md を点検する")
    d = tmp / "doc"
    shutil.copytree(ROOT, d, ignore=shutil.ignore_patterns(".git", ".work", "__pycache__"))
    line = lambda: [l for l in run(d / "_tools" / "doctor.py", "--root", d).stdout.splitlines() if l.rstrip().endswith("RULE.md") or " RULE.md " in l]
    L = line()
    ok(bool(L) and L[0].lstrip().startswith("OK"), f"RULE.md があれば OK {L[:1]}")
    (d / "RULE.md").unlink()
    L = line()
    ok(bool(L) and L[0].lstrip().startswith("NG"), f"RULE.md を消したコピーでは NG {L[:1]}")

    print("rule：adopt は、なければ配り、あれば 1 バイトも変えない")
    empty = tmp / "without"
    empty.mkdir()
    r = run(TOOLS / "adopt.py", "--target", empty, "--apply")
    ok(r.returncode == 0 and (empty / "RULE.md").is_file() and (empty / "RULE.md").read_bytes() == (ROOT / "RULE.md").read_bytes(),
       "RULE.md のないプロジェクトには配る")
    mine = "# 自分の決まり\n- 日本語で書く\n".encode("utf-8")
    kept = tmp / "with"
    kept.mkdir()
    (kept / "RULE.md").write_bytes(mine)
    r1 = run(TOOLS / "adopt.py", "--target", kept, "--apply")
    r2 = run(TOOLS / "adopt.py", "--target", kept, "--update", "--apply")
    ok(r1.returncode == 0 and r2.returncode == 0 and (kept / "RULE.md").read_bytes() == mine, "--apply も --update --apply も、既存の RULE.md を変えない")
    ok(not any("RULE.md は新しい版と中身が違う" in l for l in r2.stdout.splitlines()), "RULE.md の違いは注意に出さない（利用者が書くファイル）")

    print("rule：setup は RULE.md を上書きしない")
    s = tmp / "set"
    s.mkdir()
    (s / "RULE.md").write_bytes(mine)
    af = tmp / "rule.json"
    af.write_text(json.dumps(base_answers("build", "new"), ensure_ascii=False), encoding="utf-8")
    r = run(TOOLS / "setup.py", "--answers", af, "--out", s, "--force")
    ok(r.returncode == 0 and (s / "RULE.md").read_bytes() == mine, "setup.py --force でも RULE.md は変わらない")


def main():
    names = sys.argv[1:] or ["setup", "plans", "checks", "cycle", "migrate", "gitzones", "names", "skills", "guide", "docs", "rule", "external", "summary", "adopt", "gitignore", "doctor", "harvest", "handoff", "status", "hooks", "seed", "publish", "hooks_wiring"]
    tests = {n[2:]: f for n, f in globals().items() if n.startswith("t_")}
    unknown = [n for n in names if n not in tests]
    if unknown:
        sys.exit(f"知らない検査: {unknown}（{', '.join(tests)}）")
    os.environ.setdefault("GITIGNORE_OFFLINE", "1")  # セットアップが作る .gitignore で、ネットを使わない
    with tempfile.TemporaryDirectory() as d:
        for n in names:
            sub = Path(d) / n
            sub.mkdir()
            tests[n](sub)
    print(f"\n結果: NG {len(FAILS)} 件")
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()

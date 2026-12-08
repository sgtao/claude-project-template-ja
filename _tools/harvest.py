#!/usr/bin/env python3
"""逆向きの取り込み：プロジェクトの仕組みのファイルを、テンプレートと比べて分ける。読むだけで、どちらのファイルも変えない。

分類（上から順に判定し、最初に当たったもの）:
  古い                 テンプレートの過去の版と一致（テンプレートが新しい。adopt.py --update の対象）
  設定の違い           frontmatter の model:・tools: の行を除くと、今か過去の版と一致（プロジェクトで選んだ設定。戻さない）
  プロジェクトで直した どの版とも一致しない（戻す候補。差分を報告に載せる）
  プロジェクトだけ     テンプレートにない
  テンプレートだけ     プロジェクトにない（プロジェクトが古い）
今の版と一致するファイルは報告しない。比べる前に改行（CRLF）と行末の空白をそろえる。

使い方:
  python3 _tools/harvest.py --from ../my-project [--template <テンプレート>] [--out report.md]

規則のファイルは CLAUDE.md を比べる。プロジェクトに CLAUDE.template.md（後付けの形）があれば、それも CLAUDE.md と比べる。
"""
import argparse
import difflib
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import plans  # noqa: E402  計画の表（04_plans/README.md）を読む

HERE = Path(__file__).resolve().parent.parent
TREES = ["_tools", "_templates", ".claude/skills", ".claude/agents", ".claude/hooks"]
FILES = ["HISTORY.md"]
SPEC_FILES = ("SPEC.md", "BRIEF.md", "PLAYBOOK.md")
SKIP_PARTS = {"__pycache__", ".DS_Store"}
SETTING_KEYS = ("model:", "tools:")
ABS_PATH = re.compile(r"/(?:Users|home)/[A-Za-z0-9._-]+/|[A-Za-z]:\\Users\\[A-Za-z0-9._-]+\\")
CLASSES = ["プロジェクトで直した", "プロジェクトだけ", "設定の違い", "古い", "テンプレートだけ"]


def is_template(root):
    """テンプレートのリポジトリか（セットアップ前で、git の履歴がある）。
    セットアップ前＝04_plans/README.md の表に計画の行がない。旧い構成（直下に仕様のファイル）も、セットアップ済みとみなす。"""
    rows = [r for r in plans.read_rows(root) if "_bad" not in r]
    return (root / ".git").exists() and not rows and not any((root / n).exists() for n in SPEC_FILES)


def norm(text):
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    return "\n".join(l.rstrip() for l in lines).strip("\n")


def strip_settings(text):
    """先頭の frontmatter から model:・tools: の行を除く。"""
    lines = text.split("\n")
    if not lines or lines[0].strip() != "---":
        return text
    out, in_fm = [lines[0]], True
    for l in lines[1:]:
        if in_fm and l.strip() == "---":
            in_fm = False
        elif in_fm and l.lstrip().startswith(SETTING_KEYS):
            continue
        out.append(l)
    return "\n".join(out)


def read(path):
    try:
        return norm(path.read_text(encoding="utf-8", errors="replace"))
    except OSError:
        return None


def git(root, *args):
    r = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else ""


def past_versions(template, rel):
    """テンプレートの git の履歴にある、rel の過去の版（名前を変えた版も含む）。"""
    out = git(template, "log", "--follow", "--name-only", "--format=%x00%H", "--", rel)
    vers = []
    for block in out.split("\x00")[1:]:
        parts = [p for p in block.strip().split("\n") if p]
        if len(parts) >= 2:
            body = git(template, "show", f"{parts[0]}:{parts[-1]}")
            if body:
                vers.append(norm(body))
    return vers


def files_in(root, trees, files):
    found = set()
    for t in trees:
        base = root / t
        if base.is_dir():
            for p in base.rglob("*"):
                if p.is_file() and not (SKIP_PARTS & set(p.parts)) and p.suffix != ".pyc":
                    found.add(p.relative_to(root).as_posix())
    for f in files:
        if (root / f).is_file():
            found.add(f)
    return found


def project_markers(project, diff_lines):
    """戻す候補の差分のうち、プロジェクト固有に見える行。"""
    name = project.name
    marks = []
    for l in diff_lines:
        if not l.startswith("+") or l.startswith("+++"):
            continue
        if name in l or ABS_PATH.search(l) or re.search(r"03_outputs/[A-Za-z0-9._-]+", l):
            marks.append(l)
    return marks


def classify(project, template, trees=TREES):
    """[(分類, プロジェクトの相対パス, テンプレートの相対パス, 差分の行)] を返す。"""
    project, template = Path(project).resolve(), Path(template).resolve()
    pairs = {r: r for r in files_in(project, trees, FILES) | files_in(template, trees, FILES)}
    # 規則のファイル：CLAUDE.md は常に比べる。後付け（CLAUDE.template.md あり）なら、それも比べる
    # （CLAUDE.md にはプロジェクトで足したルールが、CLAUDE.template.md にはテンプレートの規則の写しがある）
    pairs["CLAUDE.md"] = "CLAUDE.md"
    if (project / "CLAUDE.template.md").exists():
        pairs["CLAUDE.template.md"] = "CLAUDE.md"
    results = []
    for prel, trel in sorted(pairs.items()):
        p, t = read(project / prel), read(template / trel)
        if p is None and t is None:
            continue
        if t is None:
            results.append(("プロジェクトだけ", prel, trel, []))
            continue
        if p is None:
            results.append(("テンプレートだけ", prel, trel, []))
            continue
        if p == t:
            continue
        olds = past_versions(template, trel)
        if p in olds:
            results.append(("古い", prel, trel, []))
            continue
        ps = strip_settings(p)
        if ps in [strip_settings(v) for v in [t] + olds]:
            results.append(("設定の違い", prel, trel, []))
            continue
        # 差分は、いちばん近い版（今か過去）と取る。古い版から始めて足したルールが、今の版との差に埋もれないように
        base, label = t, "今の版"
        if olds:
            best = max(range(len(olds)), key=lambda i: difflib.SequenceMatcher(None, olds[i], p).ratio())
            if difflib.SequenceMatcher(None, olds[best], p).ratio() > difflib.SequenceMatcher(None, t, p).ratio():
                base, label = olds[best], f"{best + 1} つ前の版"
        diff = list(difflib.unified_diff(base.split("\n"), p.split("\n"), f"template/{trel}（{label}）", f"project/{prel}", lineterm="", n=2))
        results.append(("プロジェクトで直した", prel, trel, diff))
    return results


def report(project, template, results, max_lines=80):
    out = [f"# harvest の報告", "", f"- プロジェクト：`{project}`", f"- テンプレート：`{template}`", ""]
    out.append("| 分類 | 件数 |")
    out.append("|---|---|")
    for c in CLASSES:
        out.append(f"| {c} | {sum(1 for r in results if r[0] == c)} |")
    for c in CLASSES:
        rows = [r for r in results if r[0] == c]
        if not rows:
            continue
        out += ["", f"## {c}", ""]
        for _, prel, trel, diff in rows:
            label = prel if prel == trel else f"{prel}（テンプレートの {trel} と比較）"
            marks = project_markers(Path(project), diff) if diff else []
            out.append(f"- `{label}`" + (f"　※プロジェクト固有に見える行が {len(marks)} 行" if marks else ""))
            if diff:
                body = diff[:max_lines] + ([f"…（ほか {len(diff) - max_lines} 行）"] if len(diff) > max_lines else [])
                out += ["", "```diff", *body, "```", ""]
    return "\n".join(out) + "\n"


def main():
    ap = argparse.ArgumentParser(description="プロジェクトとテンプレートの仕組みのファイルを比べる（読むだけ）")
    ap.add_argument("--from", dest="project", required=True)
    ap.add_argument("--template")
    ap.add_argument("--out")
    a = ap.parse_args()
    template = Path(a.template).resolve() if a.template else HERE
    project = Path(a.project).resolve()
    if not project.is_dir():
        sys.exit(f"プロジェクトのフォルダがありません: {project}")
    if not is_template(template):
        print(f"{template} はテンプレートのリポジトリではありません（仕様のファイルがあるか、.git がない）。"
              "--template でテンプレートのフォルダを指定してください", file=sys.stderr)
        sys.exit(2)
    results = classify(project, template)
    text = report(project, template, results)
    if a.out:
        Path(a.out).write_text(text, encoding="utf-8")
        print(f"報告を書きました: {a.out}")
    for c in CLASSES:
        n = sum(1 for r in results if r[0] == c)
        if n:
            print(f"  {c}: {n} 件")
    if not a.out:
        print(text)


if __name__ == "__main__":
    main()

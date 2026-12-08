#!/usr/bin/env python3
"""今の状況の事実を、7 つの節で出す（読むだけ）。標準ライブラリのみで動く（Python 3.9）。

  目的／計画の一覧と状態／今の計画の合格条件とマイルストーン／決定事項／スキルと外部スキル／git の状態／待ち

/cpt-summary が、この出力に第三者向けの説明を足して SUMMARY.md を作る。5 行で見たいだけなら status.py。
どの節も 1 行以上出す（ないときは「0 件」「なし」）。読めない節には「読めない」と書き、終了コードは常に 0。
計画がない（セットアップ前）ときは 1 行だけ。出力は外の人に渡るので、絶対パスと、00_references/・.work/ の中は出さない。

使い方:
  python3 _tools/summary.py [--root <フォルダ>]   （--root は試し用。既定はこのリポジトリ）
"""
import argparse
import datetime
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common_git as cg  # noqa: E402
import plans  # noqa: E402
import skills_ext  # noqa: E402
import status  # noqa: E402  1 行の切り詰め、待ちの表、未コミットの数え方

DEFAULT_ROOT = Path(__file__).resolve().parent.parent
NO_PLAN = "計画がない（セットアップ前です）。/cpt-setup-project から始めてください"
HIDDEN = ("00_references", ".work")  # git で管理しない場所。中のリポジトリの名前も出さない
PURPOSE_MAX = 10
LATEST = 5


def read(path):
    """(本文, None) か (None, 理由)。"""
    if not path.is_file():
        return None, f"{path.name} がない"
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, ValueError):
        return None, f"{path.name} が読めない"
    return (None, f"{path.name} が読めない") if "\0" in text else (text, None)


def section(text, heading):
    """見出し（## の行）が正規表現 heading に合う最初の節の中身。なければ None。"""
    out = None
    for line in text.splitlines():
        if re.match(r"^##\s", line):
            if out is not None:
                break
            if re.match(heading, line):
                out = []
        elif out is not None:
            out.append(line)
    return out


def table(lines):
    """節の中の表の行（セルのリスト）。区切り行と空の行は除く。1 行目は見出し。"""
    rows = []
    for line in lines:
        t = line.strip()
        if not t.startswith("|"):
            continue
        cells = [c.strip() for c in t.strip("|").split("|")]
        if not all(re.fullmatch(r":?-{2,}:?", c) or not c for c in cells):
            rows.append(cells)
    return rows


class Plan:
    """まとめの対象の計画：今の計画。なければ（すべて締めた後は）いちばん新しい計画。"""

    def __init__(self, root):
        self.root = root
        self.current = plans.current_plan_dir(root)
        self.row = plans.current_row(root)
        self.dir = self.current
        if self.dir is None:
            last = plans.latest_row(root)
            if last and (root / plans.PLANS_DIR / last["フォルダ"]).is_dir():
                self.dir, self.row = root / plans.PLANS_DIR / last["フォルダ"], last
        self.doc = plans.plan_doc(self.dir) if self.dir else None

    def rel(self, path):
        return path.relative_to(self.root).as_posix()

    def doc_text(self):
        if self.doc is None:
            return None, "仕様のファイルがない"
        return read(self.doc)

    def progress(self):
        if self.dir is None:
            return None, "計画のフォルダがない"
        return read(self.dir / "PROGRESS.md")


def purpose(root, plan):
    text, why = plan.doc_text()
    if text is None:
        return [f"なし（{why}）"]
    body = section(text, r"^##\s+(\d+\.\s*)?目的")
    lines = [status.clip(l) for l in body or [] if l.strip() and not l.strip().startswith("<!--")]
    if not lines:
        return [f"なし（{plan.doc.name} に「目的」の節がない）"]
    more = [f"（ほか {len(lines) - PURPOSE_MAX} 行）"] if len(lines) > PURPOSE_MAX else []
    return lines[:PURPOSE_MAX] + more


def plan_list(root, plan):
    rows = plans.read_rows(root)
    if not rows:
        return ["0 件（04_plans/README.md の表に計画がない。直下に仕様のファイルを置く旧い構成）"]
    return ["- 読めない行（表の列が 5 つでない）" if "_bad" in r else
            status.clip(f"- {r['状態']}　{r['フォルダ']}　{r['種類']}　{r['作成日']}　{r['一行の説明']}") for r in rows]


def current(root, plan):
    out = []
    if plan.current is None:
        out.append("今の計画はない（次は /cpt-next-cycle）。以下は、いちばん新しい計画のもの")
    if plan.doc is not None:
        state = f"（{plan.row['状態']}）" if plan.row else ""
        out.append(f"正本：{plan.rel(plan.doc)}{state}")
    progress, why = plan.progress()
    if progress is None:
        out.append(f"現在地：なし（{why}）")
    else:
        for key in ("状態", "次の一手"):
            line = status.find_line(progress, key)
            out.append(status.clip(line) if line else f"{key}：なし（PROGRESS.md に「- {key}」の行がない）")
    text, why = plan.doc_text()
    if text is None:
        return out + [f"合格条件：なし（{why}）", f"マイルストーン：なし（{why}）"]
    crit = [status.clip(l) for l in section(text, r"^##\s+.*合格条件") or [] if re.match(r"^\d+\.\s", l)]
    out.append(f"合格条件：{len(crit)} 件")
    out += crit
    rows = table(section(text, r"^##\s+(\d+\.\s*)?マイルストーン") or [])
    head, rows = (rows[0], rows[1:]) if rows else ([], [])
    out.append(f"マイルストーン：{len(rows)} 件")
    for r in rows:
        cell = {h: r[i] for i, h in enumerate(head) if i < len(r)}
        if "状態" in cell and "内容" in cell:
            out.append(status.clip(f"- {r[0]}　{cell['状態']}　{cell['内容']}"))
        else:
            out.append(status.clip("- " + "　".join(r)))
    return out


def decisions(root, plan):
    text, why = read(root / "DECISIONS.md")
    if text is None:
        return [f"0 件（{why}）"]
    body = section(text, r"^##\s+決定\s*$")
    if body is None:
        return ["0 件（DECISIONS.md に「## 決定」の節がない）"]
    rows = [r for r in table(body)[1:] if not r[0].startswith("（例）")]  # 1 行目は表の見出し
    if not rows:
        return ["0 件"]
    out = [f"{len(rows)} 件（DECISIONS.md の「決定」。以下は新しい順に {min(len(rows), LATEST)} 件）"]
    for r in reversed(rows[-LATEST:]):
        why_text = f"（理由：{r[2]}）" if len(r) > 2 and r[2] else ""
        out.append(status.clip(f"- {r[0]}　{r[1] if len(r) > 1 else ''}{why_text}"))
    return out


def skills(root, plan):
    base = root / ".claude" / "skills"
    names = sorted(d.name for d in base.iterdir() if (d / "SKILL.md").is_file()) if base.is_dir() else []
    lock = root / skills_ext.LOCK
    locked, lock_note = {}, "なし"
    if lock.is_file():
        try:
            locked = dict(json.loads(lock.read_text(encoding="utf-8")).get("skills", {}))
        except (OSError, ValueError, AttributeError, TypeError):
            lock_note = "読めない"
    own = [n for n in names if n.startswith("cpt-")]
    other = [n for n in names if not n.startswith("cpt-") and n not in locked]
    out = [f"テンプレートのスキル（cpt-）：{len(own)} 個" + (f"（{'、'.join(own)}）" if own else ""),
           "このプロジェクトのほかのスキル：" + ("、".join(other) if other else "なし")]
    if not locked:
        return out + [f"外から入れるスキル（{skills_ext.LOCK}）：{lock_note}"]
    out.append(f"外から入れるスキル（{skills_ext.LOCK}）：{len(locked)} 個")
    for name, entry in sorted(locked.items()):
        source = entry.get("source") if isinstance(entry, dict) else None
        here = "入っている" if skills_ext.installed(root, name) else "入っていない"
        out.append(f"- {name}（出所 {source or '不明'}、この環境に{here}）")
    return out


def repo_line(name, repo):
    code, out = cg.git(["symbolic-ref", "--short", "-q", "HEAD"], repo, timeout=10)
    if code == 0:
        branch = f"ブランチ {out.strip()}"
    else:
        code, out = cg.git(["rev-parse", "--short", "HEAD"], repo, timeout=10)
        branch = f"ブランチなし（コミット {out.strip()}）" if code == 0 else "ブランチは読めない"
    n = status.count(repo)
    return f"{name}：{branch}／未コミット " + (f"{n} 件" if n is not None else "は読めない")


def git_state(root, plan):
    out = [repo_line("外側", root) if cg.is_git_root(root) else "外側：git なし"]
    others = cg.output_repos(root) + [d for d in cg.nested_repos_outside_outputs(root)
                                      if d.relative_to(root).parts[0] not in HIDDEN]
    if not others:
        return out + ["別のリポジトリ：なし"]
    out.append(f"別のリポジトリ：{len(others)} 個")
    return out + ["- " + repo_line(cg.rel_posix(root, d), d) for d in others]


def waiting(root, plan):
    text, why = plan.progress()
    if text is None:
        return [f"0 件（{why}）"]
    rows = status.wait_rows(text)
    out = [f"{len(rows)} 件"]
    for r in rows:
        kind, what, since, where = (r + [""] * 4)[:4]
        out.append(status.clip(f"- {kind}　{what}（{'、'.join(x for x in (since, where) if x)}）"))
    return out


SECTIONS = [("目的", purpose), ("計画の一覧と状態", plan_list), ("今の計画の合格条件とマイルストーン", current),
            ("決定事項", decisions), ("スキルと外部スキル", skills), ("git の状態", git_state), ("待ち", waiting)]


def build(root):
    root = Path(root)
    if not root.is_dir():
        return ["読めない（フォルダがありません）"]
    try:
        plan = Plan(root)
        if plan.current is None and plans.latest_row(root) is None:
            return [NO_PLAN]
    except Exception:  # 表が壊れていても、ほかの節は出す
        plan = None
    lines = [f"# 状況のまとめ（作成日 {datetime.date.today().isoformat()}）"]
    for title, fn in SECTIONS:
        try:
            body = fn(root, plan)
        except Exception:  # どんな形でも落とさない
            body = ["読めない"]
        lines += ["", f"## {title}", *(body or ["なし"])]
    return lines


def main():
    ap = argparse.ArgumentParser(description="今の状況の事実を 7 つの節で出す（読むだけ）")
    ap.add_argument("--root", default=str(DEFAULT_ROOT))
    a = ap.parse_args()
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    print("\n".join(build(Path(a.root).resolve())))


if __name__ == "__main__":
    main()

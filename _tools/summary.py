#!/usr/bin/env python3
"""今の状況の事実を、7 つの節で出す（読むだけ）。標準ライブラリのみで動く（Python 3.9）。

  目的／計画の一覧と状態／今の計画の合格条件とマイルストーン／決定事項／スキルと外部スキル／git の状態／待ち

/cpt-summary が、この出力に第三者向けの説明を足して SUMMARY.md を作る。5 行で見たいだけなら status.py。
どの節も 1 行以上出す（ないときは「0 件」「なし」）。読めない節には「読めない」と書き、終了コードは常に 0。
計画がない（セットアップ前）ときは 1 行だけ。
出力は外の人に渡るので、よくある形の絶対パス、00_references/・.work/ の下の名前、メールアドレス、鍵やパスワードの形の
文字列は（伏せ字）にし、HTML コメントは出さない。伏せ漏れはありうる（顧客名、型にない形）ので、渡す前に読む。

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
import check_publish  # noqa: E402  鍵の形の型
import common_git as cg  # noqa: E402
import plans  # noqa: E402
import skills_ext  # noqa: E402
import status  # noqa: E402  1 行の切り詰め、待ちの表、未コミットの数え方

DEFAULT_ROOT = Path(__file__).resolve().parent.parent
NO_PLAN = "計画がない（セットアップ前です）。/cpt-setup-project から始めてください"
HIDDEN = ("00_references", ".work", "secrets", ".claude")  # この下のリポジトリは、名前も数も出さない
PURPOSE_MAX = 10
BODY_MAX = 60  # 合格条件・マイルストーンを、そのまま出すときの行数の上限
LATEST = 5
MASKED = "（伏せ字）"
# 伏せ字は、漏らすより伏せすぎる側にする。パスの始まりを見つけたら、空白や（）を含む名前を想定して、
# ` ・表の | ・「。」・行末まで伏せる
_REST = r"[^`|。\n]*"
_ROOTS = r"(?:Users|home|Volumes|private|var|tmp|opt|mnt|srv|root|data|media|workspaces?)"
_STARTS = [
    r"file://",
    r"(?<![A-Za-z0-9_.\-/])/" + _ROOTS + r"/(?=[^\s`|])",           # /Users/… 。URL や相対パスの途中は除く
    r"(?<![A-Za-z0-9_])~(?:[A-Za-z][A-Za-z0-9_\-]*)?/(?!\.claude/skills/?(?![^\s`|。、）)]))(?=[^\s`|])",  # ~/… 、~名前/…（スキルの置き場の話は除く）
    r"(?<![A-Za-z0-9_])[A-Za-z]:[\\/](?![\\/])",                    # C:\… 、C:/…
    r"\\\\[\w.\-$]+\\",                                      # \\サーバー\…
    # 00_references/ の下の名前。置き場そのものの話（直後が空白）と README.md は除く
    r"(?<![A-Za-z0-9_])(?i:00_references)[\\/](?!README\.md(?![^\s`|。、）)])|\*?(?![^\s`|。、）)]))",
]
# 直前の文字の条件は ASCII にする（\w はかな・漢字にも当たり、「元データは/Users/…」が残るため）
_LABEL = r"(?:password|passwd|(?<![A-Za-z])pw|secret|token|api[_\- ]?key|APIキー|APIトークン|パスワード|トークン|シークレット|秘密鍵)"
_VALUE = r"(?:(?![\"'`|])[!-~])"  # 鍵やパスワードの 1 文字
_PATH = re.compile("(?P<head>" + "|".join(_STARTS) + ")" + _REST)
# .work/ は作業用のファイルなので、名前だけを伏せる（後ろの文は残す）
_WORK = re.compile(r"(?<![A-Za-z0-9_])(\.work[\\/])(?!\*?(?![^\s`|。、）)]))[^\s`|。、，（）()「」]+")
MASKS = [
    (_WORK, r"\1" + MASKED),
    (re.compile(r"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY(?: BLOCK)?-----[ \t]*\n.*?(?:-----END[^\n]*-----|\Z)", re.S), MASKED),
    (re.compile(r"(?<=://)[^/\s:@`|]+:[^/\s@`|]+(?=@)"), MASKED),  # URL の中の 利用者:パスワード
    (check_publish.SECRET, MASKED),
    (re.compile(r"(?<![A-Za-z0-9])(?:sk-|AIza|xox[a-z]-|glpat-)[A-Za-z0-9_\-]{16,}"), MASKED),
    (re.compile(r"(?i)(" + _LABEL + r"[\"']?\s*[:=：＝]\s*[\"'「『`]?)" + _VALUE + "{4,}"), r"\1" + MASKED),
    # 「パスワードは …」は、数字を含む 6 文字以上だけ（「パスワードは .env に置く」を残す）
    (re.compile(r"(?i)(" + _LABEL + r"\s*は\s*[\"'「『`]?)(?=" + _VALUE + r"*\d)" + _VALUE + "{6,}"), r"\1" + MASKED),
    (re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.(?!(?:png|jpe?g|gif|svg|webp)\b)[A-Za-z]{2,}"), MASKED),
]


def _hide_path(m):
    head = m.group("head")
    kept = re.match(r"(?i)00_references", head)
    return (kept.group(0) + "/" if kept else "") + MASKED


def mask(text):
    for pattern, new in MASKS:
        text = pattern.sub(new, text)
    return _PATH.sub(_hide_path, text)


def clean(text):
    """HTML コメントを除き、ひな形の例文を [要記入] に縮め、外に出せないものを伏せる。"""
    # ` とコードブロックの中の <!-- はコメントではない。行をまたぐのは、前後が空白の <!-- だけ。
    # ほかは同じ行の中で閉じるもの。閉じていなければ行末まで捨てる（「<!--」のように引いて書いたものは残す）
    text = re.sub(r"(?ms)(?P<code>^[ \t]*(?P<f>```|~~~).*?^[ \t]*(?P=f)|(?P<t>`+)[^\n]*?(?P=t))"
                  r"|(?<!\S)<!--(?=\s).*?-->|<!--[^\n]*?-->|<!--(?![」』\"'）)])[^\n]*",
                  lambda m: m.group("code") or "", text)
    return mask(re.sub(r"\[要記入[^\]\n]*\]", "[要記入]", text))


def clip(text):
    return status.clip(clean(text))


def read(path):
    """(本文, None) か (None, 理由)。"""
    if not path.is_file():
        return None, f"{path.name} がない"
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, ValueError):
        return None, f"{path.name} が読めない"
    return (None, f"{path.name} が読めない") if "\0" in text else (clean(text), None)


OLD_HEAD = r"記録|履歴|変更|前の|旧"  # 合格条件・マイルストーンの、今のものではない節


def section(text, *headings, skip=None):
    """見出し（## の行）が headings の正規表現に合う節の中身。前の正規表現を優先する。skip に当たる見出しは除く。
    コードブロックの中の ## は見出しにしない。なければ None。"""
    lines, heads, fenced = text.splitlines(), [], False
    for i, line in enumerate(lines):
        if line.lstrip().startswith("```"):
            fenced = not fenced
        elif not fenced and re.match(r"^##\s", line):
            heads.append(i)
    for pattern in headings:
        for n, i in enumerate(heads):
            if re.match(pattern, lines[i]) and not (skip and re.search(skip, lines[i])):
                return lines[i + 1:heads[n + 1] if n + 1 < len(heads) else len(lines)]
    return None


def table(lines):
    """節の中の表の行（セルのリスト）。区切り行と空の行は除く。1 行目は見出し。"""
    rows = []
    for line in lines:
        t = line.strip()
        if not t.startswith("|"):
            continue
        t = re.sub(r"`[^`]*`", lambda m: m.group(0).replace("|", "\0"), t.strip("|"))  # ` で囲んだ中の | では切らない
        cells = [c.strip().replace("\0", "|") for c in re.split(r"(?<!\\)\|", t)]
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
    lines = [status.clip(l) for l in body or [] if l.strip()]
    if not lines:
        return [f"なし（{plan.doc.name} に「目的」の節がない）"]
    more = [f"（ほか {len(lines) - PURPOSE_MAX} 行）"] if len(lines) > PURPOSE_MAX else []
    return lines[:PURPOSE_MAX] + more


BROKEN = "計画の表に、読めない行か決まりにない状態がある。python3 _tools/doctor.py で確かめる"


def broken(rows):
    return any("_bad" in r or r["状態"] not in plans.STATUSES for r in rows)


def plan_list(root, plan):
    rows = plans.read_rows(root)
    if not rows:
        return ["0 件（04_plans/README.md の表に計画がない。直下に仕様のファイルを置く旧い構成）"]
    out = ["- 読めない行（表の列が 5 つでない）" if "_bad" in r else
           clip(f"- {r['状態']}　{r['フォルダ']}　{r['種類']}　{r['作成日']}　{r['一行の説明']}") for r in rows]
    return out + ([BROKEN] if broken(rows) else [])


def body_lines(lines):
    """節の中身を、そのまま出す形にする（空行を除く。長い行は切らない：確認の方法が末尾にあるため）。"""
    out = [l.rstrip() for l in lines if l.strip()]
    more = [f"（ほか {len(out) - BODY_MAX} 行。正本を読む）"] if len(out) > BODY_MAX else []
    return out[:BODY_MAX] + more


def criteria(text):
    body = section(text, r"^##\s+(\d+\.\s*)?(このサイクルの|この版の|今回の)?合格条件\s*([（(【].*)?$", r"^##\s+.*合格条件", skip=OLD_HEAD)
    if body is None:
        return ["合格条件：なし（仕様に「合格条件」の節がない）"]
    # 数えるのは、番号の行 → 表の行 → 箇条書き の順で、最初にあるもの（注記や「確認：」の行を数えないため）
    items = ([l for l in body if re.match(r"\d+[.)．）]\s", l)] or [" ".join(r) for r in table(body)[1:]]
             or [l for l in body if re.match(r"[-*]\s", l)])
    if items:
        empty = sum("[要記入]" in i for i in items)
        head = f"合格条件：{len(items)} 件" + (f"（うち未記入 {empty} 件）" if empty else "")
    else:
        head = "合格条件：件数は数えられない（番号の行も表もない）" if body_lines(body) else "合格条件：0 件"
    return [head] + body_lines(body)


def milestones(text):
    body = section(text, r"^##\s+(\d+\.\s*)?マイルストーン", r"^##\s+.*マイルストーン", skip=OLD_HEAD)
    if body is None:
        return ["マイルストーン：なし（仕様に「マイルストーン」の節がない）"]
    rows = table(body)
    if not rows:
        lines = body_lines(body)
        return ["マイルストーン：件数は数えられない（表がない）" if lines else "マイルストーン：0 件"] + lines
    head, rows = rows[0], rows[1:]
    out = [f"マイルストーン：{len(rows)} 件"]
    for r in rows:
        cell = {h: r[i] for i, h in enumerate(head) if i < len(r)}
        if "状態" in cell and "内容" in cell:
            out.append(status.clip(f"- {r[0]}　{cell['状態']}　{cell['内容']}"))
        else:
            out.append(status.clip("- " + "　".join(r)))
    return out


def current(root, plan):
    out = []
    if plan.current is None:
        why_none = f"今の計画が分からない（{BROKEN}）" if broken(plans.read_rows(root)) else "今の計画はない（次は /cpt-next-cycle）"
        out.append(why_none + "。以下は、いちばん新しい計画のもの")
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
    return out + criteria(text) + milestones(text)


def decisions(root, plan):
    text, why = read(root / "DECISIONS.md")
    if text is None:
        return [f"0 件（{why}）"]
    body = section(text, r"^##\s+(\d+\.\s*)?決定(事項)?\s*$")
    if body is None:
        return ["0 件（DECISIONS.md に「## 決定」の節がない）"]
    rows = [r for r in table(body)[1:] if not r[0].startswith("（例）")]  # 1 行目は表の見出し
    if not rows:
        listed = not table(body) and any(re.match(r"\s*([-*]|\d+\.)\s", l) for l in body)
        return ["件数は数えられない（「決定」の節が表でない。DECISIONS.md を読む）" if listed else "0 件"]
    dates = [re.match(r"(\d{4})[-/](\d{1,2})[-/](\d{1,2})", r[0]) for r in rows]
    if all(dates):  # 日付の順（同じ日は書いた順）。読めない日付が混じるときは、書いた順のまま
        rows = [r for _, _, r in sorted((tuple(map(int, d.groups())), i, r) for i, (d, r) in enumerate(zip(dates, rows)))]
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
    nested = [d for d in cg.nested_repos_outside_outputs(root) if d.relative_to(root).parts[0] not in HIDDEN]
    ignored = [d for d in nested if cg.is_git_root(root) and cg.git(["check-ignore", "-q", cg.rel_posix(root, d)], root, timeout=10)[0] == 0]
    others = cg.output_repos(root) + [d for d in nested if d not in ignored]
    note = [f"ほかに {len(ignored)} 個（git で無視している場所にあるので、名前は出さない）"] if ignored else []
    if not others:
        return out + ["別のリポジトリ：なし"] + note
    out.append(f"別のリポジトリ：{len(others)} 個")
    return out + ["- " + repo_line(cg.rel_posix(root, d), d) for d in others] + note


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
        if plan.current is None and not plans.read_rows(root):
            return [NO_PLAN]
    except Exception:  # 表が壊れていても、ほかの節は出す
        plan = None
    lines = [f"# 状況のまとめ（作成日 {datetime.date.today().isoformat()}）"]
    for title, fn in SECTIONS:
        try:
            body = fn(root, plan)
        except Exception:  # どんな形でも落とさない
            body = ["読めない"]
        lines += ["", f"## {title}", *map(mask, body or ["なし"])]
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

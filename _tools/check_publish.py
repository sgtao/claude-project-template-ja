#!/usr/bin/env python3
"""公開前の個人情報の検査：push する前に、コミットの作者欄と、足した行に個人の情報や秘密がないかを確かめる。標準ライブラリのみ。

不合格になるもの:
  - 範囲のコミットの作者・コミッターのメールが noreply のアドレス（noreply@… か …@….noreply.…）でない（表示では伏せる）
  - 範囲のコミットメッセージの、個人の絶対パス・秘密らしい文字列・noreply でない Co-Authored-By などのメール
  - 範囲のコミットで足した行（あとで消した行も含む）に、個人の絶対パス（/Users/<名前>/、/home/<名前>/、C:\\Users\\<名前>\\）や、
    秘密らしい文字列（API キーの形、秘密鍵の始まり）がある
  - 範囲で足した・改名したファイルに .env・.env.*（.env.example などの見本は除く）がある
見ないもの（限界）: バイナリの中身、名前に空白を含むホームのパス、末尾に / のない /home/<名前>、ここに型がない種類の秘密
文書の説明（「/Users/<名前>/」のような書き方や、短い接頭辞だけ）は、実物らしい長さと文字のときだけ当てるので当たらない。
.claude/publish-allow.txt（1 行 1 パス、glob 可、# はコメント）に書いたファイルは、中身の検査から外す。

使い方:
  python3 _tools/check_publish.py                    # 未 push のコミット（上流がなければ全履歴）
  python3 _tools/check_publish.py --range A..B
  python3 _tools/check_publish.py --worktree         # まだコミットしていない変更の足した行だけ（メールは見ない）
  python3 _tools/check_publish.py --repo 03_outputs/app
終了コード: 不合格があれば 1、なければ 0。
"""
import argparse
import fnmatch
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# 型は文字列を分けて組み立てる（このファイル自身の中身が、型に当たらないように）
_PREFIXES = ["sk" + "-ant-", "sk" + "-proj-", "gh" + "p_", "gh" + "o_", "gh" + "s_", "gh" + "u_", "gh" + "r_",
             "github" + "_pat_", "xox" + "b-"]
SECRET = re.compile("(?:" + "|".join(re.escape(p) for p in _PREFIXES) + r")[A-Za-z0-9_\-]{20,}"
                    + "|" + "AK" + r"IA[0-9A-Z]{16}"
                    + "|" + "-----BEGIN" + r" (?:[A-Z0-9]+ )*PRIVATE KEY(?: BLOCK)?-----")
PERSONAL_PATH = re.compile(r"(?<![A-Za-z0-9.])/Users/[A-Za-z0-9._\-]+|(?<![A-Za-z0-9.])/home/[A-Za-z0-9._\-]+/"
                           r"|[A-Za-z]:\\{1,2}Users\\{1,2}[A-Za-z0-9._\-]+")
ENV_FILE = re.compile(r"(^|/)\.env(\.[^/]+)?$")
ENV_SAMPLE = re.compile(r"\.(example|sample|template|dist)$")
GENERIC_HOMES = {"<名前>", "you", "user", "username", "name", "me", "xxx", "USER", "runner", "Shared", "Public"}
TRAILER = re.compile(r"^\s*[A-Za-z-]+-by:.*<([^<>@\s]+@[^<>\s]+)>", re.I)


def git(repo, *args):
    # 日本語のファイル名を引用符つきにせず（読み飛ばさないため）、UTF-8 でない中身も落ちずに読む
    r = subprocess.run(["git", "-C", str(repo), "-c", "core.quotepath=off", *args], capture_output=True,
                       encoding="utf-8", errors="replace")
    return r.returncode, r.stdout


def zlist(text):
    return [n for n in text.split("\0") if n]


def is_noreply(email):
    user, _, domain = email.lower().partition("@")
    return user in ("noreply", "no-reply") or "noreply" in domain.split(".")


def content_findings(line):
    """1 行の中の、個人の絶対パスと秘密らしい文字列。"""
    line = line.replace("\\/", "/")  # JSON などの \/ の書き方
    out = [f"個人の絶対パス（{m.group()[:8]}…）" for m in PERSONAL_PATH.finditer(line) if not is_generic_home(m.group())]
    if SECRET.search(line):
        out.append("秘密らしい文字列")
    return out


def mask(email):
    user, _, domain = email.partition("@")
    return (user[:1] + "***@" + domain) if domain else "***"


def allow_list(repo):
    p = Path(repo) / ".claude" / "publish-allow.txt"
    if not p.exists():
        return []
    return [l.strip() for l in p.read_text(encoding="utf-8").splitlines() if l.strip() and not l.startswith("#")]


def default_range(repo):
    code, _ = git(repo, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}")
    return "@{u}..HEAD" if code == 0 else "HEAD"


def added_lines(diff_text):
    """git diff の出力から (ファイル, 行) の足した行を取り出す。"""
    cur, out = None, []
    for l in diff_text.splitlines():
        if l.startswith("+++ "):
            cur = l[6:].rstrip("\t") if l.startswith("+++ b/") else None  # 空白を含む名前の後ろにはタブが付く
        elif l.startswith("+") and not l.startswith("+++") and cur:
            out.append((cur, l[1:]))
    return out


def is_generic_home(match):
    name = re.split(r"[/\\]", match.strip("/\\"))[-1]
    return name in GENERIC_HOMES or not name.strip(".")


def main():
    ap = argparse.ArgumentParser(description="公開前の個人情報の検査")
    ap.add_argument("--repo", default=str(ROOT))
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--range")
    g.add_argument("--worktree", action="store_true")
    a = ap.parse_args()
    repo = Path(a.repo).resolve()
    if git(repo, "rev-parse", "--git-dir")[0] != 0:
        sys.exit(f"git のリポジトリではありません: {repo}")
    allow = allow_list(repo)
    fails = []

    def must(*args):
        code, out = git(repo, *args)
        if code != 0:
            sys.exit(f"git の読み取りに失敗しました（範囲を確かめてください）: git {' '.join(args[:3])}")
        return out

    untracked = []
    if a.worktree:
        rng = "まだコミットしていない変更"
        # まだコミットがないリポジトリでは、空の状態と比べる
        base = "HEAD" if git(repo, "rev-parse", "-q", "--verify", "HEAD")[0] == 0 else git(repo, "hash-object", "-t", "tree", "/dev/null")[1].strip()
        diff = must("diff", base, "--no-color", "--unified=0")
        names = zlist(must("diff", base, "--name-only", "-z", "--diff-filter=ACR"))
        untracked = zlist(must("ls-files", "-z", "--others", "--exclude-standard"))
        names += untracked
    else:
        rng = a.range or default_range(repo)
        for line in must("log", "--format=%H%x09%ae%x09%ce", rng, "--").splitlines():
            sha, ae, ce = line.split("\t")
            for who, mail in (("作者", ae), ("コミッター", ce)):
                if not is_noreply(mail):
                    fails.append(f"{sha[:7]} の{who}のメールが noreply ではない（{mask(mail)}）")
        # コミットメッセージも push すれば公開される
        parts = must("log", "--format=%x01%H%x02%B", rng, "--").split("\x01")
        for part in parts[1:]:
            sha, _, body = part.partition("\x02")
            for line in body.splitlines():
                for what in content_findings(line):
                    fails.append(f"{sha[:7]} のコミットメッセージ：{what}")
                m = TRAILER.match(line)
                if m and not is_noreply(m.group(1)):
                    fails.append(f"{sha[:7]} のコミットメッセージ：noreply でないメール（{mask(m.group(1))}）")
        # 差し引きの差分ではなく、コミットごとの差分を読む（足してすぐ消したものも、push すれば公開されるため）
        opts = ["--no-color", "--diff-merges=first-parent", "--format="]
        diff = must("log", "-p", "--unified=0", *opts, rng, "--")
        names = [n for n in must("log", "--name-only", "--diff-filter=ACR", *opts, rng, "--").splitlines() if n]

    for name in sorted(set(names)):
        if ENV_FILE.search(name) and not ENV_SAMPLE.search(name):
            fails.append(f"{name}：秘密の設定ファイル（.env）を足している")
    if a.worktree:  # 追跡していない新しいファイルは diff に出ないので、中身を足した行として読む
        for name in untracked:
            p = repo / name
            try:
                diff += f"\n+++ b/{name}\n" + "".join("+" + l + "\n" for l in p.read_text(encoding="utf-8").splitlines())
            except (OSError, UnicodeDecodeError):
                pass
    for name, line in added_lines(diff):
        if any(fnmatch.fnmatch(name, pat) for pat in allow):
            continue
        fails += [f"{name}：{what}" for what in content_findings(line)]

    fails = list(dict.fromkeys(fails))  # 同じ内容の行は 1 回だけ出す
    print(f"公開前の検査（{repo.name}、{rng}）")
    for f in fails:
        print(f"  不合格  {f}")
    if fails:
        print("直し方：今後のコミットは、このリポジトリだけ git config user.email <noreply のアドレス>。"
              "足した行は直してからコミットし直す。すでにコミットしたものを消すには履歴の書き換えが要る（承認を待つ操作）")
    print(f"結果: 不合格 {len(fails)} 件")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()

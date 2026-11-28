#!/usr/bin/env python3
"""git まわりの小さな共通部品。doctor.py と status.py が使う。標準ライブラリのみ（Python 3.9）。

成果物のリポジトリは、2 つの形がある。
  - 03_outputs/ そのものが別リポジトリ（03_outputs/.git）
  - 03_outputs/<名前>/ が別リポジトリ（03_outputs/<名前>/.git）
"""
import os
import subprocess
from pathlib import Path

OUT = "03_outputs"
# 入れ子のリポジトリを探すとき、中に入らないフォルダ
SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__"}


def git(args, cwd, timeout=30):
    """git を呼ぶ。(終了コード, 標準出力) を返す。git がない・時間切れのときは (127, "")。"""
    try:
        r = subprocess.run(["git", *args], cwd=str(cwd), capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.SubprocessError):
        return 127, ""
    return r.returncode, r.stdout


def is_git_root(path):
    """path 自身が git の作業ツリーの最上位か（.git はフォルダでもファイルでもよい）。"""
    return (Path(path) / ".git").exists()


def output_repos(root):
    """成果物の別リポジトリのフォルダの一覧（2 つの形の両方）。03_outputs/ 自身が先。"""
    out = Path(root) / OUT
    if not out.is_dir():
        return []
    repos = [out] if is_git_root(out) else []
    repos += sorted(p for p in out.iterdir() if p.is_dir() and is_git_root(p))
    return repos


def nested_repos_outside_outputs(root):
    """03_outputs/ の外にある入れ子の別リポジトリ（.git を持つフォルダ）。見つけたフォルダの中には入らない。"""
    root = Path(root)
    found = []
    for cur, dirs, _files in os.walk(root):
        cur = Path(cur)
        if cur != root and is_git_root(cur):
            found.append(cur)
            dirs[:] = []
            continue
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not (cur == root and d == OUT))
    return found


def rel_posix(root, path):
    return Path(path).relative_to(root).as_posix()


def tracked_files(root, rel):
    """外側のリポジトリ（root）が、rel の下で追跡しているパス。"""
    code, out = git(["ls-files", "-z", "--", rel], root)
    return [p for p in out.split("\0") if p] if code == 0 else []


def is_gitlink(root, rel):
    """外側のリポジトリが、rel を gitlink（mode 160000）として追跡しているか。"""
    code, out = git(["ls-files", "-s", "-z", "--", rel], root)
    if code != 0:
        return False
    for entry in out.split("\0"):
        meta, _, path = entry.partition("\t")
        if path == rel and meta.split(" ")[0] == "160000":
            return True
    return False


def is_ignored(root, rel):
    """外側の .gitignore に入っているか。追跡の有無とは別に、.gitignore の中身だけで判定する。"""
    code, _ = git(["check-ignore", "-q", "--no-index", "--", rel.rstrip("/") + "/"], root)
    return code == 0


def has_submodule_config(root, rel):
    """外側の .gitmodules に、rel が submodule として書かれているか。"""
    if not (Path(root) / ".gitmodules").exists():
        return False
    code, out = git(["config", "-f", ".gitmodules", "--get-regexp", r"^submodule\..*\.path$"], root)
    return code == 0 and any(l.split(None, 1)[-1].strip() == rel for l in out.splitlines())

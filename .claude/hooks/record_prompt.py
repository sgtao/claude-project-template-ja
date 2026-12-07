#!/usr/bin/env python3
"""UserPromptSubmit フック：利用者の質問の原文を .work/pending/<セッション>.json に控える（git で管理しない作業用の置き場）。

記録（conv.py add）の「質問は原文のまま」を、手で写さずに守るため。標準出力には何も出さない（Claude の文脈に入れない）。
どんな失敗でも終了コード 0（質問を止めない）。セットアップ前は何もしない。
"""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    import _hooklib as h

    data = h.read_input()
    root = h.project_root(data)
    sid = h.safe_id(data.get("session_id"))
    prompt = data.get("prompt") or ""
    if sid and prompt and h.is_set_up(root):
        d = h.pending_dir(root)
        d.mkdir(parents=True, exist_ok=True)
        (d / f"{sid}.json").write_text(json.dumps({"at": time.time(), "prompt": prompt}, ensure_ascii=False),
                                       encoding="utf-8")
except Exception:
    pass
sys.exit(0)

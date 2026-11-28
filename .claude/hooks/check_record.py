#!/usr/bin/env python3
"""Stop フック：応答を終える前に、このセッションの質問が 02_conversations に記録されたかを確かめる。

判定：このセッションの控え（record_prompt.py が書く）より新しい記録ファイル（02_conversations/MMDD-NN_*.md）がなければ「記録がまだ」。
記録があれば控えを消す。1 日より古い控えは、どのセッションのものでも消す。

動き（.claude/hooks/config.json の record_check。既定は remind）:
  remind : Claude に 1 回だけ「記録してから終えて」と返す（hookSpecificOutput.additionalContext）。
           促したことを控えに書き、同じ質問では 2 回促さない（stop_hook_active が true のときも何もしない）
  notify : 利用者に「記録がまだです」と見せるだけ（systemMessage。Claude は続けない）
  off    : 何もしない
セットアップ前（仕様のファイルか 02_conversations/ がない）は何もしない。どんな失敗でも終了コード 0。
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
REMIND = ("02_conversations への記録がまだです。HISTORY.md の手順（python3 _tools/conv.py add）で、この質問と回答を記録してから終えてください。"
          "質問の原文は控えてあるので、--q-file を省けます。記録が要らない場合は、そのまま終えてかまいません。")
try:
    import _hooklib as h

    data = h.read_input()
    root = h.project_root(data)
    if h.is_set_up(root):
        h.clean_old_pending(root)
        p = h.pending_dir(root) / f"{h.safe_id(data.get('session_id'))}.json"
        if p.exists():
            pend = json.loads(p.read_text(encoding="utf-8"))
            at = pend.get("at", 0)
            if h.latest_record_mtime(root) > at:
                p.unlink()
            else:
                mode = h.config(root).get("record_check", "remind")
                if mode == "remind" and not data.get("stop_hook_active") and not pend.get("reminded"):
                    p.write_text(json.dumps({**pend, "reminded": True}, ensure_ascii=False), encoding="utf-8")
                    print(json.dumps({"hookSpecificOutput": {"hookEventName": "Stop", "additionalContext": REMIND}},
                                     ensure_ascii=False))
                elif mode == "notify":
                    print(json.dumps({"systemMessage": "02_conversations への記録がまだです"}, ensure_ascii=False))
except Exception:
    pass
sys.exit(0)

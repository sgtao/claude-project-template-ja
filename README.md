# claude-project-template-ja

Claude Code で、長い制作・知的作業・専門作業を最後までやり切るためのテンプレートです。
計画・記憶・検査をファイルとスクリプトに出して、結果を安定させます。

> このファイルは、自身のプロジェクト向けの README に書き換えてかまいません。テンプレートの使い方の案内は [`_examples/`](_examples/README.md) に残ります。

## 始め方

1. 新しいフォルダに最新のリリースを展開して、git を初期化する

   ```bash
   mkdir my-project && cd my-project
   gh release download --repo sgtao/claude-project-template-ja --archive tar.gz -O - | tar xz --strip-components=1
   git init && git add -A && git commit -m "init from template"
   ```
2. Claude Code を開いて `/cpt-setup-project` と入力し、質問に答える（端末で答えるなら `python3 _tools/setup.py`）
   - テンプレートの説明を受けたい時は、`/cpt-help` と入力して質問してください
3. 作られた `04_plans/<今の計画>/KICKOFF.md` の枠の中を、最初のメッセージとして Claude に渡す

`gh` がないとき、進行中の既存プロジェクトに入れるとき、移行や複製から始めるときは、[セットアップの案内](_examples/SETUP-GUIDE.md)を見てください。

## 案内

| 知りたいこと | 読むもの |
|---|---|
| 始め方、対象の選び方、最初の設定 | [セットアップの案内](_examples/SETUP-GUIDE.md) |
| 日々の使い方（スキルとコマンド、ファイルの置き場） | [使い方の案内](_examples/USAGE-GUIDE.md) |
| 改版、複数の成果物、別のプロジェクトへの移行 | [続け方の案内](_examples/CONTINUE-GUIDE.md) |
| 版ごとの変更と、更新の手順 | [CHANGELOG](CHANGELOG) |

使い方に迷ったら、Claude Code で `/cpt-help` と聞いてください。

## 必要なもの
- Claude Code、Python 3.9 以上（追加のパッケージは不要）、git
- find-skills（スキルを探すスキル）や MCP を使う場合だけ Node.js

---

🤖 Built with [Claude.ai](https://claude.ai/)

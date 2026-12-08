# セットアップの案内

テンプレートを手に入れて、プロジェクトを始めるまでの手順。始めた後は [使い方の案内](USAGE-GUIDE.md)、
版を重ねる・成果物を増やすときは [続け方の案内](CONTINUE-GUIDE.md) を見る。

## 対象と始め方を選ぶ

このテンプレートは、**何を作るか（対象）** と **どこから始めるか（始め方）** の 2 つで形を決める。どちらもセットアップの質問で選ぶ。

| 対象 | 正本のファイル | 向いている仕事 | 主な検査 |
|---|---|---|---|
| 制作（build） | `SPEC.md` | アプリ、ゲーム、映像、音楽、絵、ツール | テスト、計測、スクリーンショット |
| 知的作業（knowledge） | `BRIEF.md` ＋ `LEDGER.csv`（証拠台帳） | 調査、分析、レビュー、執筆、意思決定 | `check_ledger.py` |
| 専門作業（craft） | `PLAYBOOK.md` ＋ `05_evals/cases.csv`（評価ケース表） | 繰り返す作業を手順書・チェックリスト・スクリプト・スキルにする | `check_cases.py`、`check_skill.py` |

| 始め方 | こんなとき | 仕様のファイルに足される節 | 最初のマイルストーン |
|---|---|---|---|
| 新規（new） | 何もないところから作る | なし | 粗くても最後まで通る版（専門作業は実例 1 件を通す） |
| 後付け（adopt） | 進行中のプロジェクトを、この進め方で続ける | 今の状態（後付け） | 今の状態の把握と、基準のテストの記録 |
| 移行（migrate） | 別の技術・新しい版・新しい形へ移す | 移行元と移行先（同等性の基準、切り戻し） | 基準の検査と、最小の 1 か所の移行 |
| 複製して改造（fork） | 他のリポジトリ・スキル・OSS を写して作り替える | 複製元（時点、ライセンス、同期の方針、変える点・変えない点） | 複製をそのまま動かし、元のテストを通す |

専門作業の進め方：過去の実例を `01_docs/` に置く → 今の手順と判断の基準を書き出す → 手順ごとに自動化の水準を決める（迷ったら低いほう）
→ 実例から評価ケース（正例・境界・負例）を作って通るまで直す → 熟練者と初めての人の 2 つの役割で審査する。

依頼の書き方の例（[プロンプト例](https://github.com/sgtao/claude-project-template-ja/tree/main/_examples/prompts)）と、
専門作業の見本（[craft-sample](https://github.com/sgtao/claude-project-template-ja/tree/main/_examples/craft-sample)）は、テンプレートの `_examples/` にある。

## 新規・移行・複製して改造で始める

### 1. テンプレートを新しいフォルダに写す
最新のリリースを展開する（履歴は引き継がない）。

```bash
mkdir my-project && cd my-project
gh release download --repo sgtao/claude-project-template-ja --archive tar.gz -O - | tar xz --strip-components=1
git init && git add -A && git commit -m "init from template"
```

- 公開する予定があるときは、最初のコミットの前に `git config user.email` を noreply のアドレスにする
  （公開前の点検 `check_publish.py` が作者欄を確かめる。後から直すには履歴の書き換えが要る）
- `gh` がないとき（上の 2 行目だけを置き換える）：<タグ> に [リリース](https://github.com/sgtao/claude-project-template-ja/releases) の版を入れる。
  `curl -sL https://github.com/sgtao/claude-project-template-ja/archive/refs/tags/<タグ>.tar.gz | tar xz --strip-components=1`
  （リリース前の変更を含む最新は、`refs/tags/<タグ>.tar.gz` の部分を `refs/heads/main.tar.gz` にする）
- テンプレートを `git clone` してあるとき：`mkdir my-project && git -C claude-project-template-ja archive HEAD | tar x -C my-project`
  の後、`cd my-project` して git を初期化する

### 2. セットアップする
Claude Code を開いて `/cpt-setup-project` と入力する（選択式で聞かれる）。端末で答えるなら次のコマンド。

```bash
python3 _tools/setup.py
```

- 質問は「ユーザーしか知らないこと」だけを聞く。数値の合格条件、技術の選定、マイルストーンは、次の手順で Claude が案を作る
- 答えは `_examples/answers/current.json` に残る（やり直しや `--answers` での再実行に使う）。
  個人情報や秘密を書いたときは、コミットの前に消すか `.gitignore` に入れる
- 目的が詰め切れないときは、`/cpt-grill-me` で質問してもらう
- 移行：移行元が別のリポジトリなら、`01_docs/` に置く（読むだけ）か、`TARGET_DIR` に移行先の作業場所を書く
- 複製して改造：複製元は `01_docs/` に置き（読むだけ）、作り替える写しは `03_outputs/<名前>/` に置く
- 成果物のフォルダの `.gitignore` はセットアップが作る（作り直すのは `python3 _tools/gitignore.py --dir <フォルダ> --langs <言語> --force`）

### 3. 点検して、Claude に渡す

```bash
python3 _tools/doctor.py
```

「合格条件の点検」の NG は、この時点では正常。Claude Code を開き、`04_plans/<今の計画>/KICKOFF.md` の枠の中を最初のメッセージとして渡す。
仕様のファイルの [要記入] が埋まったら、内容を確かめる。ここからの流れは [使い方の案内](USAGE-GUIDE.md) にある。

## 後付けで始める（進行中のプロジェクトに入れる）
先に、入れる先のプロジェクトをコミットしておく。テンプレートを `git clone https://github.com/sgtao/claude-project-template-ja` で取得し、
その親フォルダで実行する。仕組みだけを入れる。もとからある `CLAUDE.md`・`README.md`・`settings.json`・同じ名前のスキルは上書きしない。

```bash
python3 claude-project-template-ja/_tools/adopt.py --target my-app            # 試し（予定だけ出す）
python3 claude-project-template-ja/_tools/adopt.py --target my-app --apply --link
cd my-app && python3 _tools/doctor.py
```

この時点の `doctor.py` の「仕様のファイル: まだない」は正常（`README.md` のないプロジェクトでは、その NG も出る）。
その後、`my-app` で Claude Code を開き、`/cpt-setup-project` で始め方に「後付け」を選び、作られた `KICKOFF.md` の枠の中を最初のメッセージとして渡す。

- `--link` は、もとからある `CLAUDE.md` の末尾に `@CLAUDE.template.md` の 1 行を足す（ルールが食い違うときは、もとのほうを優先する）
- もとから `.claude/settings.json` があると、フックは自動では入らない。表示される案内のとおりに `hooks` の節を手で写す
- もとから仕様のファイル（`SPEC.md` など）・`PROGRESS.md`・`KICKOFF.md` があると、セットアップは止まる。`--force` で作り直すと、
  上書きする前のファイルを今の計画のフォルダの `pre-setup-<日付>/` に写すので、中身を新しい仕様の「今の状態（後付け）」に移す

## セットアップで作られるもの

版ごとの文書は計画のフォルダ `04_plans/<YYMMDD>_<テーマ>_v<X>-<Y>-<Z>/`（例：`261206_shooting-game_v0-1-0`）に入り、
版をまたぐ台帳は直下に残る。ひな形は [`_templates/`](../_templates/README.md) にある。

| 対象 | 計画のフォルダ | 直下 |
|---|---|---|
| 制作 | `SPEC.md`、`PROGRESS.md`、`KICKOFF.md` | `DECISIONS.md` |
| 知的作業 | `BRIEF.md`、`PROGRESS.md`、`KICKOFF.md` | `DECISIONS.md`、`LEDGER.csv` |
| 専門作業 | `PLAYBOOK.md`、`PROGRESS.md`、`KICKOFF.md` | `DECISIONS.md`、`05_evals/cases.csv` |

どれが今の計画かは [`04_plans/README.md`](../04_plans/README.md) の表（`python3 _tools/plans.py list`）で分かる。
セットアップのやり直しは `python3 _tools/setup.py --force`。`DECISIONS.md`・`LEDGER.csv`・`05_evals/cases.csv` は上書きしない。

## 追加の道具（必要なときだけ）

### find-skills（足りないスキルを探すスキル）
本体は同梱していない。セットアップの最後に、入れるかを聞かれる。後で入れるときは次を実行する（Node.js 22.20 以上。ネットから取得して実行する）。

```bash
DISABLE_TELEMETRY=1 npx --yes skills@1.10.1 install --frozen-lockfile -a claude-code
```

記録は [`skills-lock.json`](../skills-lock.json)（`vercel-labs/skills`、MIT）。

### MCP（有効化は手動）
テンプレートの `.mcp.json.example` に、API キーの要らない 2 つを設定例として入れてある。後付けでは配られないので、テンプレートから写す。

| サーバー | 用途 | 使う場面 |
|---|---|---|
| `playwright` | ブラウザを操作し、スクリーンショットやコンソールを見る | ゲーム、Three.js、Web アプリの確認 |
| `context7` | ライブラリの最新のドキュメントを引く | 新しいライブラリや、版の違いが効く実装 |

1. Node.js が入っていることを確かめる：`node -v`
2. 設定例を写す：`cp .mcp.json.example .mcp.json`。使わないサーバーの項目は消す
3. Claude Code を開き直し、このリポジトリの MCP サーバーを使うかを聞かれたら承認する。`/mcp` で接続の状態を確かめる

コマンドで足すとき（`.mcp.json` に書き込まれる）：`claude mcp add --scope project playwright -- npx -y @playwright/mcp@latest`

足すときの目安：検査に使うもの（画面を見る、実行する）を優先する。API キーは `.mcp.json` に直接書かず、環境変数で渡す
（`"env": {"KEY": "${KEY}"}`。値は `.env` か OS の設定）。外部のサービスに書き込む道具は、承認を待つ操作の対象。

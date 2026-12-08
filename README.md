# claude-project-template-ja

Claude Code で、長い制作・知的作業・専門作業を最後までやり切るためのテンプレートリポジトリ。
Opus や Sonnet でも結果が安定するように、計画・記憶・検査をファイルとスクリプトに出してある。

- **制作**（アプリ、ゲーム、映像、音楽、絵、ツール）は `SPEC.md` を使う
- **知的作業**（調査、分析、レビュー、執筆、意思決定）は `BRIEF.md` と証拠台帳 `LEDGER.csv` を使う
- **専門作業**（繰り返す作業を、手順書・チェックリスト・スキル・スクリプトにする）は `PLAYBOOK.md` と評価ケース表 `05_evals/cases.csv` を使う
- 始め方は 4 つ：**新規**、進行中のプロジェクトへの**後付け**、別の技術や版への**移行**、他のリポジトリを**複製して改造**
- 会話は毎ターン `02_conversations/` に記録し、振り返ってルールに戻す。版を重ねるときは `04_plans/` に版ごとの計画を置いて締める

型の選び方と、始め方ごとの手順は [docs/usecases.md](docs/usecases.md) にある。

## 始め方（5 分）

```bash
# 1. 最新のリリースを新しいフォルダに展開して、git を初期化する（履歴は引き継がない）
mkdir my-project && cd my-project
gh release download --repo sgtao/claude-project-template-ja --archive tar.gz -O - | tar xz --strip-components=1
git init && git add -A && git commit -m "init from template"
#   gh がないときは、タグを指定する（<タグ> は https://github.com/sgtao/claude-project-template-ja/releases の版）:
#   curl -sL https://github.com/sgtao/claude-project-template-ja/archive/refs/tags/<タグ>.tar.gz | tar xz --strip-components=1
#   main の最新（リリース前の変更を含む）なら refs/tags/<タグ>.tar.gz の部分を refs/heads/main.tar.gz にする。
#   手元にテンプレートのフォルダがあるときの手順は docs/usecases.md の「始め方」にある

# 2. ヒアリングに答える（どちらか）
python3 _tools/setup.py          # 端末で答える
#   または Claude Code を開いて  /cpt-setup-project  と入力する（選択式で聞かれる）

# 3. 点検する（「合格条件の点検」だけ NG なのは、この時点では正常）
python3 _tools/doctor.py

#    find-skills（スキルを探すスキル）は、手順 2 の最後に聞かれる。入れなかったときは、後で次を実行する（Node.js 22.20 以上）:
#    DISABLE_TELEMETRY=1 npx --yes skills@1.10.1 install --frozen-lockfile -a claude-code

# 4. Claude Code を開き、04_plans/<今の計画>/KICKOFF.md の枠の中を最初のメッセージとして渡す
```

進行中の既存プロジェクトに入れるときは、手順 1 の代わりに、テンプレートを `git clone https://github.com/sgtao/claude-project-template-ja` で取得し、
その親フォルダで次を実行して、`cd my-app` の後に手順 2 へ進む
（既存のファイルは上書きしない。詳しくは [docs/usecases.md](docs/usecases.md) の「後付けの始め方」）。
既存の `.claude/settings.json` があるときは、フックは自動では入らない。表示される案内のとおりに `hooks` の節を手で写す。

```bash
python3 claude-project-template-ja/_tools/adopt.py --target my-app            # 試し
python3 claude-project-template-ja/_tools/adopt.py --target my-app --apply --link
```

古い版のこのテンプレートで始めたプロジェクトを新しくするときは、[CHANGELOG](CHANGELOG) の「0.1.0 から更新する人へ」（0.0.3 以前の版からは、先に「0.0.3 から更新する人へ」）の順に行う。

ヒアリングの答えは `_examples/answers/current.json` に残る（やり直しや `--answers` での再実行に使う）。
個人情報や秘密を答えに書いたときは、コミットの前に消すか `.gitignore` に入れる。

テンプレートには、仕様や記憶のファイルはまだない。ひな形は `_templates/` にあり、
ヒアリングの後で、選んだ型に必要なものだけが作られる。版ごとの文書は、計画のフォルダ
`04_plans/<YYMMDD>_<テーマ>_v<X>-<Y>-<Z>/`（例：`261206_shooting-game_v0-1-0`）に入り、版をまたぐ台帳は直下に残る。

| 対象 | 計画のフォルダに作られるファイル | 直下に作られるファイル |
|---|---|---|
| 制作 | `SPEC.md`、`PROGRESS.md`、`KICKOFF.md` | `DECISIONS.md` |
| 知的作業 | `BRIEF.md`、`PROGRESS.md`、`KICKOFF.md` | `DECISIONS.md`、`LEDGER.csv` |
| 専門作業 | `PLAYBOOK.md`、`PROGRESS.md`、`KICKOFF.md` | `DECISIONS.md`、`05_evals/cases.csv` |

どれが今の計画かは、[`04_plans/README.md`](04_plans/README.md) の表（`python3 _tools/plans.py list`）で分かる。

始め方（後付け・移行・複製して改造）を選ぶと、仕様のファイルに「今の状態」「移行元と移行先」「複製元」の節と、
それに合う最初のマイルストーンが入る。

その後の流れは次のとおり。人が確かめるのは ★ の 3 点。

| 段階 | やること | 使うもの |
|---|---|---|
| 1. 仕様 | 仕様のファイルの [要記入] を埋める → ★確認 | `KICKOFF.md` |
| 2. 最小版 | 粗くても最後まで通す（知的作業は対象 1 件、専門作業は実例 1 件）→ ★確認 | `/cpt-milestone` |
| 3. 反復 | マイルストーンを 1 つずつ。検査 → 計画と差分の突き合わせ → 記録 → コミット | `/cpt-milestone` |
| 4. 検証 | 機械検査、実物の通し、独立した審査、仕込み検査 | `/cpt-verify` |
| 5. 出力 | ★承認の後、最終の出力 | |
| 公開の前 | 公開するリポジトリは、push の前に作者欄のメール・個人の絶対パス・秘密らしい文字列（コミットメッセージを含む）を点検する | `check_publish.py` |
| 区切り | セッションを終える・別セッションに渡す | `/cpt-handoff` |
| 次の版 | 今の計画を締め、次の版の計画（`PLAN.md`）を作る | `/cpt-next-cycle` |
| 随時 | 一文の依頼を、最初に 1 回だけ聞いて、止まらず実行し、自己評価して直す | `/cpt-go` |
| 随時 | 履歴からルールを見直す | `/cpt-retro` |
| 随時 | 計画や決定を、実行の前に質問してもらって詰める | `/cpt-grill-me` |
| 随時 | 何ができるか、どれを使うかを聞く → [使い方の案内](_examples/USAGE-GUIDE.md) | `/cpt-help` |
| 随時 | 今の状況を、ほかの人にも分かる形にまとめる（`SUMMARY.md`） | `/cpt-summary` |

## ファイルの地図

最初から入っているもの：

| ファイル | 役割 |
|---|---|
| `CLAUDE.md` | Claude の既定ルール（進め方、承認、始め方ごとの注意、検査、モデルの使い分け） |
| `HISTORY.md` | 会話の記録・参照・改善のルール（CLAUDE.md から読み込まれる） |
| `RULE.md` | このプロジェクトの決まり（利用者が書く。CLAUDE.md から読み込まれる。更新やセットアップでは上書きしない） |
| `_templates/` | セットアップで作られるファイルと、途中で作る文書のひな形 → [説明](_templates/README.md) |
| `00_references/` | 秘匿の資料・個人情報を含む資料を置く（git で管理しない。README だけ追跡する） |
| `01_docs/` | 資料、素材、過去の実例、複製元を置く（git で管理する。秘匿の資料は `00_references/` に置く） |
| `02_conversations/` | 会話の記録 |
| `03_outputs/` | 成果物を置く（別の git リポジトリにしてもよい → [docs/usecases.md](docs/usecases.md)） |
| `05_evals/` | 評価の実行記録（実物の入力を通した入出力）と、評価ケース表 |
| `04_plans/` | 版ごとの計画（仕様、進み具合、締めた版の評価ケースの写し） |
| `06_handoff/` | 引き継ぎメモ（セッションの区切りごと） |
| `_tools/` | 検査・記録・セットアップのスクリプト（Python の標準ライブラリだけで動く）→ [一覧](_tools/README.md) |
| `_examples/` | ヒアリングの質問、答えとプロンプトの見本、検査の見本 → [説明](_examples/README.md) |
| `.claude/skills/` | スキル：`cpt-setup-project`、`cpt-milestone`、`cpt-go`、`cpt-verify`、`cpt-handoff`、`cpt-next-cycle`、`cpt-retro`、`cpt-help`、`cpt-grill-me`、`cpt-summary` |
| `skills-lock.json` | 外から入れるスキルの記録（find-skills。本体は同梱しない） |
| `.claude/agents/` | サブエージェント：`reviewer`（Opus、審査）、`implementer`（Sonnet、実装） |
| `.claude/settings.json` | 権限とフックの初期設定 |
| `.claude/hooks/` | フック：起動時の点検（仕様と状態・次の一手・最新の引き継ぎメモ・待ち・未コミットの 5 行）、質問の原文の控え、記録の漏れの知らせ（1 回だけ）。止めるときは `config.json` を直す（`record_check`：remind／notify／off、`session_status`：on／off、`find_skills_notice`：on／off）。git を使っていないフォルダでも動く（未コミットの行は「git なし」になる） |
| `.claude/publish-allow.txt` | `check_publish.py` の中身の検査から外すファイルの一覧 |
| `.mcp.json.example` | MCP の設定例（有効化は手動）→ [手順](docs/setup-mcp-and-skills.md) |

git で管理するかは、次の表の区分で決める。秘匿の資料・個人情報を含む資料は `00_references/` に置く。

| 区分 | フォルダ・ファイル | `.gitignore` |
|---|---|---|
| 管理する | `01_docs/`・`02_conversations/`・`03_outputs/`（別のリポジトリにしないとき）・`04_plans/`・`05_evals/`・`06_handoff/` | 書かない |
| 管理しない（参照のみ） | `00_references/` の中身。秘匿の資料・個人情報を含む資料を置く。人が置くのはよい。Claude は更新しない | `00_references/*` と `!00_references/README.md`（README だけ追跡する） |
| 管理しない（作業用） | `.work/`（作業用コピー、試しの出力、上書き前の写しなど） | `.work/` |
| 管理しない（取り直せる） | 外から入れたスキルの本体（`.agents/skills/<名前>/`）と、そこへのリンク。記録の `skills-lock.json` は管理する | `.agents/skills/find-skills/` と `.claude/skills/find-skills` |
| 別のリポジトリで管理 | `03_outputs/<名前>/`（中に `.git` があるもの） | 1 つずつ足す（`doctor.py` が点検する） |

セットアップや作業の途中で作られるもの（ひな形は [`_templates/`](_templates/README.md) にある）：

「計画」は今の計画のフォルダ（`04_plans/<日付>_<テーマ>_v<X>-<Y>-<Z>/`）の中。それ以外は直下からのパス。

| ファイル | 役割 | いつ |
|---|---|---|
| `SPEC.md`／`BRIEF.md`／`PLAYBOOK.md` | 計画：仕様と合格条件の正本（対象ごとに 1 つ） | セットアップ |
| `LEDGER.csv` | 証拠台帳（資料から拾った事実と出所） | セットアップ（知的作業） |
| `05_evals/cases.csv` | 評価ケース表（正例・境界・負例） | セットアップ（専門作業） |
| `PROGRESS.md` | 計画：現在地、チェックリスト、次の一手。セッションをまたぐ記憶 | セットアップ |
| `DECISIONS.md` | 決めたことと、失敗から決めたルールの台帳 | セットアップ |
| `KICKOFF.md` | 計画：最初のプロンプト（対象と始め方で中身が違う） | セットアップ |
| `06_handoff/` | 引き継ぎメモ（日付と連番のファイル） | `/cpt-handoff` |
| `MANUAL-CHECK.md` | 計画：対話でしか確かめられない動作を、人が確かめる手順 | `/cpt-verify` |
| `PLAN.md` | 計画：次の版の改修計画（承認すると、仕様のファイルになる） | `/cpt-next-cycle` |
| `SUMMARY.md` | 計画：第三者向けの状況のまとめ（作るたびに上書き） | `/cpt-summary` |

セットアップをやり直すときは `python3 _tools/setup.py --force`。`DECISIONS.md`・`LEDGER.csv`・`05_evals/cases.csv` は
書き足していく台帳なので、`--force` でも上書きしない。
成果物の `.gitignore` もセットアップが作る（`_tools/gitignore.py`。すでにあれば作らない）。

## 考え方

1. **完成を数えられる形にする**：合格条件は 10 個以内で、スクリプトか画像で確かめられるものにする
2. **最初に最後まで通す**：粗い最小版で、出力までの道を先に確かめる
3. **記憶をファイルに出す**：1 マイルストーン 1 セッション。次は `PROGRESS.md` と最新の引き継ぎメモ（`python3 _tools/handoff.py latest`）から再開する
4. **検査を機械にする**：制作はテストと画像、知的作業は証拠台帳、専門作業は評価ケース。通るまで次へ進まない
5. **検査そのものを疑う**：新しい検査は、わざと壊した入力で落ちることを確かめる。完成の前に、実物の入力を実際の手順で通す
6. **別の目で見る**：制作の経緯を知らない審査役に見せ、仕込み検査で審査そのものを確かめる
7. **履歴をルールに戻す**：同じ指摘が 2 回出たら、検査かルールにする。版の区切りで今の計画を締めて読み返す

## モデルの使い分け（目安）

| 工程 | モデル |
|---|---|
| 仕様づくり、統合、判断、審査、立て直し | Opus |
| 範囲の決まった実装、抽出、執筆、検査の実行 | Sonnet |

effort は、Opus は medium、Sonnet は high から始め、検査で落ちる工程だけ上げる。
この割り当ては出発点で、自分の課題で確かめて調整する。

## 必要なもの
- Claude Code
- Python 3.9 以上（追加のパッケージは不要）
- git
- MCP か find-skills を使う場合だけ Node.js（`npx`。find-skills は 22.20 以上）

## テンプレートを育てる
プロジェクトで `/cpt-retro` や `/cpt-next-cycle` から生まれたルールや検査のうち、ほかのプロジェクトでも使えるものは、
このテンプレートに戻す。質問を足すときは `_examples/hearing/questions.json` と
`_templates/` のひな形に、同じ名前の `{{KEY}}` を置く。ひな形を直すときは、作られた `SPEC.md` などではなく
`_templates/` のほうを直す（計画のフォルダや台帳は、テンプレートには入れない）。

直したら、テンプレートの自己検査を通す（12 通りのセットアップ、検査の正例と負例、サイクル、後付けを一時フォルダで試す）。

```bash
python3 _tools/selftest.py
```


---

🤖 Built with [Claude.ai](https://claude.ai/)

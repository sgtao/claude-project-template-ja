# _tools/

検査と記録のスクリプト。すべて Python の標準ライブラリだけで動く。リポジトリのトップから実行する。

| スクリプト | 用途 | いつ使うか |
|---|---|---|
| `setup.py` | ヒアリングの答えを `_templates/` のひな形に入れ、仕様のファイル（SPEC.md／BRIEF.md／PLAYBOOK.md）、KICKOFF.md、PROGRESS.md、DECISIONS.md（知的作業は LEDGER.csv、専門作業は 05_evals/cases.csv も）を作る | 最初に 1 回 |
| `adopt.py` | 既存のプロジェクトに、テンプレートの仕組みだけを入れる（既存のファイルは上書きしない。既定は試し）。`--update` は、直した可能性のあるファイルに印を付け、上書き前の写しを残す | 後付けの最初に 1 回（テンプレートの側から実行） |
| `doctor.py` | 必要なファイル（ひな形を含む）、設定の形式、セットアップの状態、成果物の別リポジトリ（`03_outputs/.git`・`03_outputs/<名前>/.git`）を外側が追跡していないか・`.gitignore` に入っているかを点検する（`--root <フォルダ>` は試し用。git の共通部品は `common_git.py`） | セットアップの後、再開のとき |
| `check_spec.py` | 合格条件の点検（未記入、個数、数値か確かめ方の有無、数えられない言葉） | 仕様を書いた後 |
| `check_ledger.py` | 証拠台帳と成果物の検査（引用の一致、ID の参照、網羅、断定の疑い） | 知的作業の成果物を書くたび |
| `check_cases.py` | 評価ケース表の検査（未実行・不合格・負例なし・証拠のパスの欠け） | 専門作業のマイルストーンごと（途中は `--allow-pending`） |
| `check_skill.py` | スキルの形の検査（frontmatter、name、description、参照の切れ、未記入） | スキルを作ったとき、直したとき |
| `seed_errors.py` | 仕込み検査（写しに誤りを入れ、審査が見つけた数を種類ごとに数える。数値・単位・否定・リンク・手順など 7 種類、フォルダも可） | 最終の出力の前 |
| `conv.py` | 会話の記録の作成・追記・一覧・検索・表示（締めた計画の記録も検索する） | 毎ターン（記録）、過去を参照するとき |
| `handoff.py` | 引き継ぎメモを `06_handoff/<MMDD-NN>_<話題>.md` に作る（`new`）・最新のメモを探す（`latest`）・7 節の最初のメッセージの 6 項目を点検する（`check`） | セッションの区切り（`/cpt-handoff`） |
| `skills_ext.py` | find-skills の有無の判定と、入れる手順（版の固定はここ）。単独では実行しない | `setup.py`・`doctor.py`・起動時のフックが使う |
| `summary.py` | 状況の事実を 7 つの節で出す（目的、計画の一覧、合格条件とマイルストーン、決定の件数と最新 5 件、スキル、git、待ち）。読むだけ。よくある形の絶対パス、`00_references/`・`.work/` の下の名前、鍵などは伏せる（漏れはありうるので、渡す前に読む） | `/cpt-summary` が使う。人に説明するとき |
| `status.py` | 今どこまで進んでいるかを 5 行で出す（仕様と状態、次の一手、最新の引き継ぎメモ、待ちの件数と最古の日、未コミットの件数）。読むだけ。`--root <フォルダ>` は試し用。起動時のフック（`.claude/hooks/session_start.py`）も呼ぶ | セッションの最初、再開のとき |
| `gitignore.py` | 成果物のフォルダ（`03_outputs/` の中）に最初の `.gitignore` を作る。複製元の `.gitignore` を優先、制作は github/gitignore の言語別 + 補完、それ以外はテンプレートのもの | セットアップ（自動）、成果物のフォルダを新しく作るとき |
| `check_publish.py` | 公開前の個人情報の検査（作者欄が noreply のアドレスか、足した行とコミットメッセージの個人の絶対パス・秘密らしい文字列、`.env`（改名を含む））。除外は `.claude/publish-allow.txt` | 公開するリポジトリに push する前（`--worktree` でコミット前の変更も） |
| `harvest.py` | プロジェクトの仕組みのファイル（`_tools/`・`_templates/`・スキル・エージェント・フック・CLAUDE.md・HISTORY.md）をテンプレートと比べ、古い／設定の違い／プロジェクトで直した／プロジェクトだけ／テンプレートだけ、に分ける（読むだけ） | プロジェクトで直したことをテンプレートに戻すとき（テンプレートの側から `--from <プロジェクト>`） |
| `cycle.py` | 今の計画を締め（既定は試し）、次の版の `PLAN.md` を承認待ちで作る | 版の区切り（`/cpt-next-cycle`） |
| `plans.py` | `04_plans/` の計画の一覧、承認（`approve`）、旧い構成からの移行（`migrate`。既定は試し） | 今の計画を調べるとき、承認の後、古いプロジェクトを新しくするとき |
| `selftest.py` | テンプレートそのものの自己検査（12 通りのセットアップ、検査の正例・負例、サイクル、後付け、成果物の .gitignore、別リポジトリ、逆向きの取り込み、引き継ぎ、起動時の点検、フック、仕込み検査、公開前の検査） | テンプレートを直したとき |

フック（`.claude/hooks/`）は、Claude Code が自動で動かすスクリプト。`status.py` と `common_git.py` を使う。設定は `.claude/hooks/config.json`。

## 例

```bash
python3 _tools/setup.py --answers _examples/answers/browser-game.json --out .work/try   # 試し書き
python3 _tools/check_spec.py                  # 今の計画の仕様のファイル
python3 _tools/check_ledger.py --doc 03_outputs/report.md --units 01_docs/units.txt
python3 _tools/seed_errors.py seed --in 03_outputs/report.md --out .work/seeded.md --key .work/key.json
python3 _tools/seed_errors.py score --key .work/key.json --report .work/review.md
python3 _tools/conv.py find 合格条件
python3 _tools/check_cases.py --allow-pending
python3 _tools/check_skill.py .claude/skills/*
python3 _tools/cycle.py close                 # 試し。--apply で実行
python3 _tools/adopt.py --target ../my-app    # 試し。--apply で実行
python3 _tools/harvest.py --from ../my-project --out .work/harvest.md
python3 _tools/check_publish.py --repo 03_outputs/app
python3 _tools/selftest.py
```

検査の見本は `_examples/ledger-sample/`（証拠台帳）と `_examples/craft-sample/`（評価ケースとスキル）にある。次で動きを確かめられる。

```bash
python3 _tools/check_ledger.py --ledger _examples/ledger-sample/LEDGER.csv \
  --doc _examples/ledger-sample/report.md --sources _examples/ledger-sample/sources \
  --units _examples/ledger-sample/units.txt
python3 _tools/check_cases.py _examples/craft-sample/cases.csv
python3 _tools/check_skill.py _examples/craft-sample/invoice-check
```

## テンプレートを育てる
プロジェクトで `/cpt-retro` や `/cpt-next-cycle` から生まれたルールや検査のうち、ほかのプロジェクトでも使えるものは、このテンプレートに戻す
（違いを分類するのは `harvest.py`）。ひな形を直すときは、作られた `SPEC.md` などではなく `_templates/` を直す（計画のフォルダや台帳は、テンプレートには入れない）。

質問を足すとき：
1. `_examples/hearing/questions.json` に質問を足す（`key`、`ask`、必要なら `choices`、`when`、`default`）
2. `_templates/` のひな形の、答えを入れたい場所に同じ名前の `{{KEY}}` を書く（始め方や対象ごとに分けるなら `<!-- when ... -->`）
3. 見本の答えで試し書きして確かめる

```bash
python3 _tools/setup.py --answers _examples/answers/browser-game.json --out .work/try-build
python3 _tools/setup.py --answers _examples/answers/contract-review.json --out .work/try-knowledge
```

直したら、テンプレートの自己検査を通す（12 通りのセットアップ、検査の正例と負例、サイクル、後付けを一時フォルダで試す）。

```bash
python3 _tools/selftest.py
```

## 終了コード
どの検査も、不合格があれば 1、なければ 0 を返す。警告だけなら 0。

## 検査を足すとき
- 1 つのスクリプトは 1 つのことを確かめる。結果は「不合格」「警告」に分けて日本語で出す
- 追加のパッケージが要る検査は、このフォルダではなくプロジェクトのテストに置く
- 足したら、この表と、該当するスキル（`.claude/skills/cpt-verify/SKILL.md`）に 1 行足す
- 足した検査が、正例で合格し、負例（わざと壊した入力）で不合格になることを `selftest.py` に足す

## 限界
- `check_ledger.py` の引用の一致は、テキストの資料だけ。PDF や Word は、先にテキストにする
- `check_ledger.py` の「断定の疑い」「ID のない数値」は目安。警告として 1 件ずつ見る
- `seed_errors.py` が自動で入れるのは、文字の並びで決まる 7 種類だけ。論理の誤りや引用の取り違えは手で足す。
  `small`・`contradict` は、手順や表の番号を変えることもある。`contradict` は同じ数値が同じ量を指すかを見ない
- `seed_errors.py` の `step` は、行番号（消した行の次の行）か、消した行の先頭 12 字の引用で採点する。
  審査役は消えた行を引用できないので、前後の行や番号の飛びだけを言葉で指した報告は見逃しになる
- `seed_errors.py` の採点は、行番号と引用の一致だけを見る。言い換えた指摘は見逃し、誤りと言わずに引用しただけでも検出になる。
  前後が短い行（行頭・行末の短い値）は、引用では当たりにくい
- 行の範囲（「119〜123行目」）の指摘は、端の行番号しか数えない。範囲の中の行は見逃しになる
- `seed_errors.py` は、行番号の指摘が多すぎる報告（仕込み数の 8 倍か 40 件、短い文書では行数の半分を超える）は判定しない。誤った指摘の数は数えないので、指摘の中身は人が読む
- `check_publish.py` は、バイナリの中身、名前に空白を含むホームのパス、末尾に `/` のない `/home/<名前>`、型にない種類の秘密を見つけられない。テストで使う仮の名前のパスも当たるので、見本のファイルは `.claude/publish-allow.txt` に入れる
- `harvest.py` の差分には、テンプレートが後で足した行が「プロジェクトにない」と出ることがある（戻す候補は `+` の行）
- `seed_errors.py` にフォルダを渡すと、写すのは `.md` だけ。ほかのファイルへのリンクは、写しの中では切れて見える

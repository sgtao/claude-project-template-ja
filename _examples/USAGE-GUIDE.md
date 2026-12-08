# 使い方の案内

「やりたいこと」から、使うスキル・コマンドを引くための表。分からないことは `/cpt-help` に聞く（この案内を読んで答える）。
始め方は [セットアップの案内](SETUP-GUIDE.md)、版を重ねる・成果物を増やすときは [続け方の案内](CONTINUE-GUIDE.md)。

- スキル（`/cpt-…`）は、Claude Code の入力欄に打つ
- コマンド（`python3 _tools/…`）は、端末でプロジェクトのフォルダから実行する。`adopt.py`・`cycle.py close`・`plans.py migrate` は「試し」が既定で、`--apply` を付けたときだけ変える。ほかの書き込むコマンドに試しはない

## 作業の流れ

人が確かめるのは ★ の 3 点。

| 段階 | やること | 使うもの |
|---|---|---|
| 1. 仕様 | 仕様のファイルの [要記入] を埋める → ★確認 | `KICKOFF.md` |
| 2. 最小版 | 粗くても最後まで通す（知的作業は対象 1 件、専門作業は実例 1 件）→ ★確認 | `/cpt-milestone` |
| 3. 反復 | マイルストーンを 1 つずつ。検査 → 計画と差分の突き合わせ → 記録 → コミット | `/cpt-milestone` |
| 4. 検証 | 機械検査、実物の通し、独立した審査、仕込み検査 | `/cpt-verify` |
| 5. 出力 | ★承認の後、最終の出力。公開するリポジトリは、push の前に点検する | `check_publish.py` |

区切りごとに `/cpt-handoff`。次の版は `/cpt-next-cycle`。同じ指摘が 2 回出たら `/cpt-retro`。
決まりきらないときは `/cpt-grill-me`。人に状況を説明するときは `/cpt-summary`。

## スキル

| やりたいこと | 使うスキル | できあがるもの |
|---|---|---|
| 何ができるか知りたい、使い方を聞きたい | `/cpt-help` | 答え（ファイルは作らない、何も実行しない） |
| プロジェクトを始める（新規・後付け・移行・複製して改造） | `/cpt-setup-project` | `04_plans/<日付>_<テーマ>_v0-1-0/` の仕様のファイル・`PROGRESS.md`・`KICKOFF.md`、直下の `DECISIONS.md` |
| 計画や決定を、実行の前に質問してもらって詰める | `/cpt-grill-me` | 決まったことの一覧と、`DECISIONS.md` の記録（本体は作らない） |
| 仕様に沿って 1 つ進める、中断した作業を再開する | `/cpt-milestone` | マイルストーン 1 つ分の成果物と検査の結果、更新した `PROGRESS.md`、コミット |
| 一文の依頼を、最初の質問 1 回で最後まで実行する | `/cpt-go` | 成果物と、確かめたこと・未検証の一覧 |
| 完成と言ってよいか確かめる | `/cpt-verify` | 機械検査・実物の通し・独立した審査・仕込み検査の報告（合格／不合格／未検証） |
| セッションを区切る、別のセッションに渡す | `/cpt-handoff` | `06_handoff/` の引き継ぎメモと、次のセッションの最初のメッセージ |
| 今の状況を、このプロジェクトを知らない人にも分かる形にする | `/cpt-summary` | 今の計画のフォルダの `SUMMARY.md`（何を作っているか、どこまで進んだか、流用・移行・拡張の前提。作るたびに上書き） |
| 版を締めて、次の改修を計画する | `/cpt-next-cycle` | 前の計画は「締め」、次の版のフォルダと `PLAN.md`（承認すると仕様のファイルになる） |
| 繰り返す指摘や失敗を、決まりや検査にする | `/cpt-retro` | `RULE.md`・合格条件・検査の修正案（承認したものだけ反映） |

## 主なコマンド

| やりたいこと | コマンド | できあがるもの |
|---|---|---|
| 今どこまで進んだかを見る | `python3 _tools/status.py` | 5 行の要約（仕様と状態、次の一手、引き継ぎメモ、待ち、未コミット） |
| 状況の事実を一覧で見る | `python3 _tools/summary.py` | 7 つの節（目的、計画、合格条件とマイルストーン、決定、スキル、git、待ち） |
| 仕組みに欠けがないか点検する | `python3 _tools/doctor.py` | OK／NG の一覧 |
| 端末で質問に答えてセットアップする | `python3 _tools/setup.py` | `/cpt-setup-project` と同じファイル |
| 合格条件の書き方を点検する | `python3 _tools/check_spec.py` | 未記入・数えられない言葉の一覧 |
| 知的作業の成果物と台帳を突き合わせる（`units.txt` は作ってから） | `python3 _tools/check_ledger.py --doc 03_outputs/<成果物> --units 01_docs/units.txt` | 引用の不一致・参照切れ・扱い漏れの一覧 |
| 評価ケース表を点検する（専門作業） | `python3 _tools/check_cases.py` | 未実行・不合格・証拠の欠けの一覧 |
| 作ったスキルの形を点検する | `python3 _tools/check_skill.py <フォルダ>` | 不合格と警告の一覧 |
| 審査が誤りを見つけられるか試す | `python3 _tools/seed_errors.py seed …` と `score …` | 誤りを仕込んだ写し（`.work/`）と、検出の数 |
| 過去の会話を探す | `python3 _tools/conv.py find <語>` | 該当する Q&A の番号と題名 |
| 最新の引き継ぎメモを探す | `python3 _tools/handoff.py latest` | メモのパス |
| 計画の一覧を見る、承認する | `python3 _tools/plans.py list`／`approve` | 計画の一覧／`PLAN.md` が仕様のファイルになる |
| 版を締める、次の版を始める | `python3 _tools/cycle.py close`（試し）→ `close --apply` → `start`（`start` に試しはない） | `/cpt-next-cycle` と同じ |
| 既存のプロジェクトに仕組みを入れる・新しくする | `python3 _tools/adopt.py --target <フォルダ> [--update]`（テンプレートの側で） | 予定の一覧（`--apply` で実行） |
| 旧い構成を `04_plans/` に移す | `python3 _tools/plans.py migrate --slug <テーマ>` | 移す予定の一覧（`--apply` で実行） |
| 成果物のフォルダに `.gitignore` を作る | `python3 _tools/gitignore.py --dir 03_outputs/<名前> --langs <言語>` | `.gitignore` |
| 公開の前に個人情報や秘密を点検する | `python3 _tools/check_publish.py --repo <フォルダ>` | 不合格と注意の一覧 |
| プロジェクトで直したことをテンプレートに戻す | `python3 _tools/harvest.py --from <プロジェクト>`（テンプレートの側で） | 違いの分類と差分 |

詳しい一覧は [`_tools/README.md`](../_tools/README.md)。

## 外から入れるスキルと、自分で足すスキル

「〇〇をするスキルはある？」と聞くと、find-skills が公開のスキルを探す。find-skills は同梱していないので、先に入れる
（[セットアップの案内](SETUP-GUIDE.md)。コマンドは `python3 _tools/doctor.py` の「注意」にも出る）。見つけたスキルを入れるときは、
承認を得てプロジェクトに入れ、`skills-lock.json` に記録する。`-g`（利用者全体に入れる）は使わない。

自分でスキルを足すときは、`.claude/skills/<名前>/SKILL.md` の先頭に `name` と `description`（どんな言葉で呼ばれたら使うか）を書き、
手順は番号を付けて短く書く。確かめられる手順は `_tools/` のスクリプトにして呼ぶ。`python3 _tools/check_skill.py <フォルダ>` で形を確かめる。

## ファイルの置き場

| 場所 | 置くもの |
|---|---|
| `04_plans/` | 版ごとの計画：仕様のファイル、`PROGRESS.md`、`KICKOFF.md`、`PLAN.md`、`SUMMARY.md`、`MANUAL-CHECK.md` |
| `DECISIONS.md` | 決めたことと、失敗から決めたルール |
| `RULE.md` | このプロジェクトの決まり（利用者が書く。更新やセットアップで上書きしない） |
| `01_docs/` | 資料、素材、過去の実例、複製元 |
| `00_references/` | 秘匿の資料・個人情報を含む資料 |
| `02_conversations/` | 会話の記録（ルールは `HISTORY.md`） |
| `03_outputs/` | 成果物（別の git リポジトリにしてもよい） |
| `05_evals/` | 実物の入力を通した入出力の記録と、評価ケース表 |
| `06_handoff/` | 引き継ぎメモ |
| `.work/` | 作業用のファイル |
| `_tools/`・`_templates/` | 道具とひな形（[道具の一覧](../_tools/README.md)、[ひな形](../_templates/README.md)） |
| `.claude/` | スキル、サブエージェント、権限、フック |

## git で管理するもの

| 区分 | フォルダ・ファイル | `.gitignore` |
|---|---|---|
| git で管理する | `01_docs/`・`02_conversations/`・`03_outputs/`（別のリポジトリにしないとき）・`04_plans/`・`05_evals/`・`06_handoff/` | 書かない |
| 管理しない（参照のみ） | `00_references/` の中身。秘匿の資料・個人情報を含む資料を置く。人が置くのはよい。Claude は更新しない | `00_references/*` と `!00_references/README.md` |
| 管理しない（作業用） | `.work/`（作業用コピー、試しの出力、上書き前の写し） | `.work/` |
| 管理しない（取り直せる） | 外から入れたスキルの本体と、そこへのリンク。記録の `skills-lock.json` は管理する | `.agents/skills/find-skills/` と `.claude/skills/find-skills` |
| 別のリポジトリで管理 | `03_outputs/<名前>/`（中に `.git` があるもの） | 1 つずつ足す（`doctor.py` が点検する） |

## Claude の側の設定

| 種類 | 中身 |
|---|---|
| ルール | `CLAUDE.md`（進め方、承認を待つ操作、モデルの使い分け）、`HISTORY.md`（会話の記録）、`RULE.md`（このプロジェクトの決まり） |
| サブエージェント | `reviewer`（Opus。制作の経緯を知らない立場で審査し、ファイルは書き換えない）、`implementer`（Sonnet。範囲の決まった実装、抽出、執筆、検査の実行）。モデルは各ファイルの先頭の `model:` で変える |
| 権限（`.claude/settings.json`） | 確認なし：`_tools/` のスクリプト、git の状態の確認・add・commit。毎回確認：`rm`、`git push`、`git reset`、`git rebase`、`npx skills`。読ませない：`.env`、`secrets/`。今の設定は `/permissions` で見る。自分だけの設定は `.claude/settings.local.json` |
| フック（`.claude/hooks/`） | 起動時の点検、質問の原文の控え、記録の漏れの知らせ（1 回だけ）。`config.json` で止める（`record_check`：remind／notify／off、`session_status`・`find_skills_notice`：on／off）。git を使っていないフォルダでも動く |

Claude Code の版が変わって設定が読み込まれないときは、[公式のドキュメント](https://docs.claude.com/en/docs/claude-code/overview)で確かめる。

## 考え方

1. **完成を数えられる形にする**：合格条件は 10 個以内で、スクリプトか画像で確かめられるものにする
2. **最初に最後まで通す**：粗い最小版で、出力までの道を先に確かめる
3. **記憶をファイルに出す**：1 マイルストーン 1 セッション。次は `PROGRESS.md` と最新の引き継ぎメモから再開する
4. **検査を機械にする**：制作はテストと画像、知的作業は証拠台帳、専門作業は評価ケース。通るまで次へ進まない
5. **検査そのものを疑う**：新しい検査は、わざと壊した入力で落ちることを確かめる。完成の前に、実物の入力を実際の手順で通す
6. **別の目で見る**：制作の経緯を知らない審査役に見せ、仕込み検査で審査そのものを確かめる
7. **履歴をルールに戻す**：同じ指摘が 2 回出たら、検査かルールにする

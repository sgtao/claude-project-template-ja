# 続け方の案内

中断した作業の再開、版の重ね方、成果物の増やし方、別のプロジェクトへの移し方、テンプレートの更新。
始め方は [セットアップの案内](SETUP-GUIDE.md)、日々の使い方は [使い方の案内](USAGE-GUIDE.md)。

## 中断して、再開する
- 区切るとき：`/cpt-handoff`（`06_handoff/` にメモを作り、次のセッションの最初のメッセージを示す）
- 再開するとき：そのメッセージを渡すか、`/cpt-milestone`。どこまで進んだかは `python3 _tools/status.py`

## 成果物を改版する（版を重ねる）
1 つのプロジェクトで改修を重ねるときは、版ごとに計画を締める。

```
/cpt-verify →（公開）→ /cpt-next-cycle → 次の版の PLAN.md を承認 → /cpt-milestone … → /cpt-verify
```

- `/cpt-next-cycle` は、今の計画を「締め」にして、次の版のフォルダと `PLAN.md`（承認待ち）を作る。承認すると仕様のファイルになる
- 手で行うなら、`python3 _tools/cycle.py close`（試し）→ `close --apply` → `start` → `PLAN.md` を埋め、新しい `PROGRESS.md` の
  前の版を指す行とチェックリストを直す → `python3 _tools/plans.py approve`
- 版の番号は、既定では末尾が 1 つ上がる（`cycle.py start` に `--minor`・`--major`・`--version v0-2-0` を付けて変える）
- 会話（`02_conversations/`）、引き継ぎ、評価の記録は移さない。過去の会話は `python3 _tools/conv.py find <語>` で探す
- 版の区切りは、`/cpt-retro` で決まりや検査を見直すのに向いている

## 成果物を増やす

進行中の計画は **1 つだけ**。増やし方は、成果物どうしの関係で選ぶ。

| 場合 | やり方 |
|---|---|
| 同じ目的の成果物がいくつもある | 1 つの計画の合格条件とマイルストーンに並べ、`03_outputs/<名前>/` に分けて置く |
| 終わったら、次の成果物を作る | 今の計画を締めて、次の版を別のテーマで始める：`python3 _tools/cycle.py start --slug <テーマ>`（`/cpt-next-cycle` でテーマを伝えてもよい） |
| 並行して進めたい、対象（制作・知的作業・専門作業）が違う | テンプレートをもう 1 つ、**このプロジェクトの外**に展開する（中に置くと、親の `CLAUDE.md` も読まれる） |

このプロジェクトの配下に、独立した計画を持つ子プロジェクトを作る仕組みはない。次の版で対象を変える指定もない。

### 成果物を別の git リポジトリに置く
プラグインやライブラリのように、成果物だけを公開するときに使う。

```
my-project/                 ← 作業台（仕様、記録、評価）
├── 01_docs/                ← 複製元・参考（読むだけ）
├── 03_outputs/my-plugin/   ← 成果物のリポジトリ（独自の .git。作業台の .gitignore に入れる）
├── 05_evals/               ← 実物の入力を通した記録
└── 04_plans/               ← 版ごとの計画
```

手順：
1. `03_outputs/<名前>/` で `git init` する
2. 作業台の `.gitignore` に `03_outputs/<名前>/` の 1 行を足す（`doctor.py` が点検する）
3. 成果物の側の `.gitignore` を作る：`python3 _tools/gitignore.py --dir 03_outputs/<名前> --langs <言語>`
4. 公開の前に点検する：`python3 _tools/check_publish.py --repo 03_outputs/<名前>`

- コミットはそれぞれのリポジトリで行い、`DECISIONS.md` や報告には、どちらのコミットかを書く
- 成果物のリポジトリの README に、作業台の内部の事情（承認待ちの操作など）を書かない

## 別のプロジェクトに移す

| やりたいこと | やり方 |
|---|---|
| 作ったものを、別の技術や版に移す | 新しいプロジェクトを「移行」で始め、移行元を `01_docs/` に置く（[セットアップの案内](SETUP-GUIDE.md)） |
| この進め方を、別の進行中のプロジェクトでも使う | テンプレートの側で `adopt.py --target <フォルダ>`（試し）→ `--apply`。手順は [セットアップの案内](SETUP-GUIDE.md) の「後付けで始める」 |
| このプロジェクトの決まりや決定を持っていく | `RULE.md` と、`DECISIONS.md` の要る行を手で写す（まとめて引っ越す道具はない） |
| 人や別のプロジェクトに、状況を伝える | `/cpt-summary`（`SUMMARY.md`。渡す前に読む） |

## テンプレートを新しい版にする
更新の手順は版ごとに [CHANGELOG](https://github.com/sgtao/claude-project-template-ja/blob/main/CHANGELOG) にある。先にプロジェクトをコミットする。
テンプレートを `git clone https://github.com/sgtao/claude-project-template-ja` で取得し（取得済みなら `git pull`）、その親フォルダで実行する。

```bash
python3 claude-project-template-ja/_tools/adopt.py --target old-project --update          # 試し
python3 claude-project-template-ja/_tools/adopt.py --target old-project --update --apply
```

- `_tools/`・`_templates/`・`_examples/hearing/` の中の同じ名前のファイルと、`_examples/` の 3 つの案内を新しくし、足りないスキルやフォルダを足す（ファイルは消さない）
- スキルと `CLAUDE.md` は上書きしない。スキルは違いがあることを表示し、`CLAUDE.md` と `settings.json` は新しい版を
  `CLAUDE.template.md`・`.claude/settings.template.json` として横に置くので、見比べて手で取り込む
- 上書きするファイル（直した案内を含む）の前の写しは、`.work/backup/` に残る
- 直下に `SPEC.md` などがある旧い構成なら、プロジェクトの中で `python3 _tools/plans.py migrate --slug <テーマ>`（試し）→ `--apply`
- `.claude/hooks/_hooklib.py` や `record_prompt.py` が旧いという注意が出たら、テンプレートの同じファイルで置き換える
  （置き換えないと、会話の記録の確認や質問の原文の控えが黙って止まる）

## テンプレートに戻す
プロジェクトで生まれた検査・手順・ルールのうち、ほかでも使えるものは、テンプレートに戻す。
テンプレートの側で `python3 _tools/harvest.py --from <プロジェクト>` を実行すると、違いが分類される（読むだけ）。

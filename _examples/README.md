# _examples/

利用の案内と、セットアップの材料・見本。

## 案内

| 知りたいこと | 読むもの |
|---|---|
| 始め方、対象の選び方、最初の設定 | [SETUP-GUIDE.md](SETUP-GUIDE.md) |
| 日々の使い方（やりたいこと → スキル・コマンド）。`/cpt-help` も読む | [USAGE-GUIDE.md](USAGE-GUIDE.md) |
| 改版、複数の成果物、別のプロジェクトへの移行、更新 | [CONTINUE-GUIDE.md](CONTINUE-GUIDE.md) |

## 見本と材料

| 場所 | 中身 |
|---|---|
| `hearing/questions.json` | ヒアリングの質問の正本。`_tools/setup.py` と `/cpt-setup-project` が使う |
| `answers/` | 答えの見本（JSON）。セットアップを実行すると、実際の答えが `current.json` に残る |
| `prompts/` | 一文の依頼を、このテンプレートの形に直した例（下の表） |
| `ledger-sample/` | 証拠台帳と検査の見本（架空の契約書） |
| `craft-sample/` | 専門作業の見本：スキルと評価ケース表（架空の請求書の突き合わせ） |

| 例 | 対象 | 始め方 |
|---|---|---|
| [01 ブラウザゲーム](prompts/01_browser-game.md)／[02 Three.js の映像](prompts/02_threejs-video.md)／[03 Blender・音楽・絵](prompts/03_blender-music-painting.md) | 制作 | 新規 |
| [04 契約書レビュー](prompts/04_contract-review.md)／[05 意思決定の分析](prompts/05_decision-analysis.md)／[06 記事と授業](prompts/06_article-lesson.md) | 知的作業 | 新規 |
| [07 経費精算のチェックを手順書とスキルに](prompts/07_expense-check-skill.md) | 専門作業 | 新規 |
| [08 Vue 2 から Vue 3 への移行](prompts/08_migrate-frontend.md) | 制作 | 移行 |
| [09 手元のスキルを複製して 1 つのプラグインに](prompts/09_fork-skill-plugin.md) | 専門作業 | 複製して改造 |
| [10 途中まで作ったアプリに後付け](prompts/10_adopt-existing-app.md) | 制作 | 後付け |
| [11 定型文なしで一気通貫に（`/cpt-go`）](prompts/11_go-one-pass.md) | 全般 | 新規・後付けなど（セットアップ後） |

プロンプト例は、元の一文の依頼、ヒアリングでの答え方、仕様のファイルに足すとよい合格条件を並べている。合格条件の数値は出発点で、題材に合わせて変える。
見本の動かし方は [`_tools/README.md`](../_tools/README.md) の「例」、質問の足し方は同じ文書の「テンプレートを育てる」にある。

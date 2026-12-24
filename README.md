# skills

個人のエージェントスキル集（サニタイズ済み・公開可）。
Claude Code / OpenCode / Codex 等のスキル機構で使える `SKILL.md` 形式。

## 収録方針

複数の案件で再利用できる判断・手順を収録する。技術やツールに特化したスキルも、この範囲で扱う。
個別案件の理論、評価条件、結果、作業記録、実行基盤が生成した案件専用のスキルは、その案件側で管理する。
既存スキルや利用ツールの機能で足りる場合は、新しいスキルを追加しない。

公開物の位置づけ・互換性の意味・禁止情報・由来の扱いは
[`docs/PUBLIC_SKILLS_POLICY.md`](docs/PUBLIC_SKILLS_POLICY.md) に定める。
Codex / Claude Code / OpenCode 互換は「同じ `SKILL.md` を読み込める」意味であり、
ランタイムやバックエンドが同一であること、リポジトリ全体を監査済みであることを意味しない。
検証は合成サンプルに対するもので、実データへの一般保証ではない。

## 収録スキル

| スキル | 用途 |
| --- | --- |
| [`git-commit-attribution`](skills/git-commit-attribution/SKILL.md) | 作業エージェントが作るGitコミットの著者・コミッターを確認し、GitHubで無関係なアカウントに帰属するのを防ぐ |
| [`jax-performance-tuning`](skills/jax-performance-tuning/SKILL.md) | JAX のコンパイルキャッシュ・BF16/AMP・micro-batch・remat・プロファイリング・Blackwell/cuDNN9 安定化 |
| [`agent-jsonl-compact-reader`](skills/agent-jsonl-compact-reader/SKILL.md) | Codex / Claude Code / OpenCode run JSONLと、OpenCode v2 export JSONを根拠位置つきで閲覧・検索。v2 exportは `view`/`search` 専用で、公開タグv0.6.0以降が対応（配布元: https://github.com/yuki-inaho/agent-jsonl-compact） |
| [`harness2-portable-workflow`](skills/harness2-portable-workflow/SKILL.md) | Harness² の Propose–Probe–Compose を、比較条件を固定し選定後の再評価まで含めて監査（合成タスク・証跡重視。出典: https://github.com/yuki-inaho/harness2 / 上流 Google Research, Apache-2.0） |
| [`write-onboarding-doc`](skills/write-onboarding-doc/SKILL.md) | 新規エージェントが現状の成果物・文書・実行環境を順に確認し、作業を再開するための `ONBOARDING.md` を作成・更新（テンプレート付き） |
| [`write-workdoc-uv`](skills/write-workdoc-uv/SKILL.md) | uv 前提の日本語作業計画書兼記録書（workdoc）を `temp/` に作成（テンプレート付き） |
| [`review-written-workdoc`](skills/review-written-workdoc/SKILL.md) | workdoc を rubric でレビューし、既定で安全な改善を適用 |
| [`write-evidence-based-adr`](skills/write-evidence-based-adr/SKILL.md) | 問題・代替案・観測証跡・実装状況に紐づく ADR を書き、またはレビューする（提案と決着、未検証事項を分離） |
| [`write-pull-request`](skills/write-pull-request/SKILL.md) | 現行差分と検証結果からPR本文を作成・修正する。子リポジトリと親の試験範囲、確認済みと未確認を分ける |
| [`html-work-review`](skills/html-work-review/SKILL.md) | 変更差分や成果物を、スマホ版と PC 版のあるHTMLのレビューページにまとめ、見る場所と判断してほしい点を案内する。書き方の作法は `write-evidence-report` を参照する |
| [`write-evidence-report`](skills/write-evidence-report/SKILL.md) | 調査・設計・実験・進捗の日本語レポートを、根拠と分母を数値のそばに置いて書く。スマホ版と PC 版を1つにした型・タブ式・1枚メモの HTML テンプレート、HTML の静的検査とスマホ幅の計測スクリプト、オフライン配布用の梱包を同梱 |
| [`interrogate`](skills/interrogate/SKILL.md) | 変更や設計の反例を試し、期待結果・実際の結果・再現手順を添えてレビューする（pstack 由来、MIT） |
| [`technical-writing`](skills/technical-writing/SKILL.md) | 初めて試す人、作業手順や仕様を引く人など、読み手の目的に合わせて技術文書を構成する（pstack 由来、MIT） |
| [`japanese-doc-writing`](skills/japanese-doc-writing/SKILL.md) | 日本語の手順書・READMEや報告を、`technical-writing` で構成し、[natural-japanese-writing](https://github.com/RobTar97/japanese-writing-skills)（MIT）で事実の一覧と照合し、[yomiyasu](https://github.com/nanaism/yomiyasu)（MIT）の lint を固定版で通して仕上げる（規則は同梱せずリンクのみ） |
| [`unslop`](skills/unslop/SKILL.md) | 元の事実・語調・確信度を保ちながら、定型句や重複を削って文章を仕上げる（pstack 由来、MIT） |
| [`sharpen`](skills/sharpen/SKILL.md) | 目的を広げず、一次資料・調べ方・判定基準が伝わる依頼文に磨く（pstack 由来、MIT） |
| [`teach`](skills/teach/SKILL.md) | 入出力の流れと設計理由を調べ、読み手の目的に合う例や図で日本語で説明する（pstack 由来、MIT） |
| [`write-issue`](skills/write-issue/SKILL.md) | 不具合・説明と動作の不一致を、原文の該当箇所・再現結果・修正案に結び付けて報告する。文案、本文更新、コメント追加を区別する |
| [`review-writing-clarity`](skills/review-writing-clarity/SKILL.md) | 依頼の目的・意味・根拠を保って文章を推敲する。k16shikano氏の文章規範を[版固定・出典付き](skills/review-writing-clarity/references/upstream.md)で同梱 |
| [`review-measurement-contract`](skills/review-measurement-contract/SKILL.md) | 実験結果・ベンチマーク・進捗指標が主張する比較を支えるか点検（母集団・分母・設定・版の差、再計算、次の最小確認） |
| [`start-with-workdocs`](skills/start-with-workdocs/SKILL.md) | workdoc のチェックリストを上から 1 つずつ実行し、チェック直後に作業記録を更新、DoD まで継続（40 行動ごとのリマインダー付き。利用者の指示文をそのまま使う簡易版） |
| [`start-work-with-docs`](skills/start-work-with-docs/SKILL.md) | 上の詳細版（常用版）。開始時確認、1 項目ずつの対象・完了条件・変更範囲の明示、失敗時は `[ ]` のまま記録、N（既定 40）の変更規則、DoD と成果物実在まで確認する完了判定 |
| [`check-finished-workdoc`](skills/check-finished-workdoc/SKILL.md) | 完了した workdoc の目的・DoD を実際のリポジトリ状態と照合し、証跡付きの「完了照合・調査分析サマリ」章を追記（テンプレート付き） |
| [`start-work-audit-pattern`](skills/start-work-audit-pattern/SKILL.md) | workdoc を正本に、統括・作業・監査の 3 役エージェントで逐次開発するパターン（プロンプトと役割ファイルのテンプレート付き） |
| [`write-workdoc-docker`](skills/write-workdoc-docker/SKILL.md) | `write-workdoc-uv` の Docker / docker compose 版（テンプレート付き） |
| [`handover`](skills/handover/SKILL.md) | Auto-Compact 用の日本語引き継ぎ文書をチャットに出力（ファイルは作らない） |
| [`grill-me`](skills/grill-me/SKILL.md) | 設計木の **frontier を 1 ラウンドで一括**質問（上限は指定数・既定10）。事実は自分で調査し、決定だけを聞く。各問に「なぜ/推奨」 |
| [`skill-creator`](skills/skill-creator/SKILL.md) | スキルの新規作成・改善（frontmatter の罠、推奨構成、同梱の依存ゼロ検証器、公開前サニタイズ） |
| [`supervisor-orchestration`](skills/supervisor-orchestration/SKILL.md) | 監督エージェントの振り分け・検証・統合（Bloom ルーティング、サブエージェント並列、成長ログ） |
| [`herdr-opencode-agmsg`](skills/herdr-opencode-agmsg/SKILL.md) | ユーザー可視の Herdr ペインで OpenCode ワーカーを統括（agmsg の ACK/READY、編集可能な catalog による provider 順序・free 禁止・限定切替、owned tab の終了条件。純粋な判断ヘルパー同梱） |
| [`herdr-authorized-operator`](skills/herdr-authorized-operator/SKILL.md) | 既存の Herdr workspace・tab・pane とエージェントを照合し、承認範囲内で状況確認・入力・送信・情報待ちへの回答を行う非公式手順。明示承認された Herdr 外からの操作にも対応 |
| [`herdr-share-snapshot`](skills/herdr-share-snapshot/SKILL.md) | Herdr のワークスペース・タブ・ペイン・確認済みの会話IDを Markdown または JSON に出力。成果物のパス・サイズ・SHA-256 と SSH 転送情報を引き継ぎに添える |
| [`demo-rehearsal`](skills/demo-rehearsal/SKILL.md) | デモの時間設計（説明秒・理解待ち秒）と聴衆エージェント PDCA（汎用ペルソナ付き） |
| [`playwright-cli-automation`](skills/playwright-cli-automation/SKILL.md) | グローバル playwright-cli でブラウザを自律操作しスクリーンショット収集（コンテナ対処込み） |
| [`mujoco-web-wasm-demo`](skills/mujoco-web-wasm-demo/SKILL.md) | MuJoCo をブラウザで（公式 WASM + three.js）。フック公開とスクショ検証 |
| [`public-repository-privacy-review`](skills/public-repository-privacy-review/SKILL.md) | 公開リポジトリへ出す直前の点検（公開境界・差分・例/fixture・docs・metadata・PR 本文/コメント。機械走査は手掛かり限定、承認ゲートにはしない） |

`write-workdoc-uv` / `write-workdoc-docker` / `review-written-workdoc` / `start-with-workdocs` / `start-work-with-docs` /
`check-finished-workdoc` / `start-work-audit-pattern` / `handover` / `supervisor-orchestration` /
`demo-rehearsal` / `playwright-cli-automation` / `mujoco-web-wasm-demo` / `harness2-portable-workflow` /
`herdr-opencode-agmsg` / `herdr-share-snapshot` には Codex 等向けの
`agents/openai.yaml` を同梱（`skill-creator` は検証スクリプト `scripts/validate_skill.py` も同梱）。`write-onboarding-doc` / `write-workdoc-uv` / `write-workdoc-docker` / `review-written-workdoc` /
`check-finished-workdoc` には `references/` にテンプレート / rubric、`start-work-audit-pattern` には `assets/` にプロンプトと役割ファイルを同梱。

## クイックインストール（curl）

`install.sh` が Claude Code / Codex CLI / OpenCode のスキルディレクトリへ導入します。
clone も git も不要です。

```bash
# 既存のエージェント（~/.claude, ~/.codex, ~/.config/opencode）を自動検出して導入
curl -fsSL https://raw.githubusercontent.com/yuki-inaho/skills/main/install.sh | bash

# エージェントを指定（claude / codex / opencode / all）
curl -fsSL https://raw.githubusercontent.com/yuki-inaho/skills/main/install.sh | bash -s -- --agent claude

# スキルを指定（繰り返し指定可。既定は all）
curl -fsSL https://raw.githubusercontent.com/yuki-inaho/skills/main/install.sh | bash -s -- \
  --agent codex --skill handover --skill write-workdoc-uv

# インストール先を直接指定
curl -fsSL https://raw.githubusercontent.com/yuki-inaho/skills/main/install.sh | bash -s -- \
  --dest "$HOME/.claude/skills"

# 何がどこに入るか確認だけ（書き込まない）
curl -fsSL https://raw.githubusercontent.com/yuki-inaho/skills/main/install.sh | bash -s -- --dry-run
```

- `--agent` 省略時は既存ディレクトリを自動検出し、無ければ 3 つすべての既定パスへ導入。
- `--agent all` は Claude Code / Codex CLI / OpenCode の 3 つ。バイナリ同梱の
  `agent-jsonl-compact install-skills` は Claude Code と Codex の 2 つだけで、OpenCode は対象外。
- 既存の同名スキルディレクトリは置き換える（`rm -rf` 後にコピー）。上書きを避けたい場合は
  `--dest` で別ディレクトリへ入れる。
- `--ref <branch-or-tag>` で取得する ref を変更可（既定 `main`）。
- 環境変数: `CLAUDE_HOME` / `CODEX_HOME` / `XDG_CONFIG_HOME`、および
  `CLAUDE_SKILLS_DIR` / `CODEX_SKILLS_DIR` / `OPENCODE_SKILLS_DIR` でパスを上書きできます。

## インストール（手動 / git clone）

```bash
git clone https://github.com/yuki-inaho/skills.git

# 例: Claude Code の personal skills へ
cp -r skills/skills/<skill-name> ~/.claude/skills/

# 例: OpenCode へ
cp -r skills/skills/<skill-name> ~/.config/opencode/skills/

# 例: Codex CLI へ
cp -r skills/skills/<skill-name> ~/.codex/skills/
```

各スキルは `SKILL.md` の YAML frontmatter（`name` / `description`）だけで動作します。
`references/` はスキル本文から参照される補助資料、`agents/openai.yaml` は Codex 系 UI 用メタデータです。

## サニタイズ方針

公開リポジトリのため、配置前に以下を除去・一般化している:

- マシン固有の絶対パス・ユーザー名（`~/` 表記へ）
- private リポジトリ名・プロジェクト固有の内部パス
- API キー・トークン・認証情報・メールアドレス
- 実データ・会話ログ・PII

## 由来

2026-09-12 時点で著者のローカルスキルライブラリから、JAX GPU 学習プロジェクトで
実際に使用したスキルを抽出して配置した。2026-09-28 に、常用している workdoc 系スキル
（`start-work-with-docs` / `check-finished-workdoc` / `start-work-audit-pattern` / `write-workdoc-docker`）を追加し、
`agent-jsonl-compact-reader` を配布元の最新版へ更新した。

## ライセンス

特に指定なし（必要なら Issue で連絡）。スキル個別に `LICENSE` がある場合は、
そのライセンスが優先される（例: `grill-me`）。

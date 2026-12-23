---
name: japanese-doc-writing
description: 'Use when writing or polishing a Japanese document (manual, README, report, work record, PR body) by combining technical-writing for structure, natural-japanese-writing for a truth ledger and naturalness check, and the yomiyasu lint for a mechanical pass. Triggers: 日本語で手順書を書いて, マニュアルを書いて, japanese writing skills で, yomiyasu で点検, 日本語を推敲して文書にまとめて.'
---

# 日本語文書を、構成・事実照合・機械点検の順で仕上げる

既存の3つのスキルを順に使い、日本語の文書を書いて仕上げる。各スキルの規則はここに写さず、リンク先に従う。このスキルが決めるのは、使う順番、事実の照合の仕方、点検を通すときの条件である。

| 段階 | 使うスキル | 参照先 |
|---|---|---|
| 構成 | technical-writing（このスキル集） | [skills/technical-writing](../technical-writing/SKILL.md) |
| 事実の一覧と自然さ | natural-japanese-writing（MIT） | [RobTar97/japanese-writing-skills・`e4b1700`](https://github.com/RobTar97/japanese-writing-skills/tree/e4b1700464219c60da786f005a061bccffbbd4e3/skills/natural-japanese-writing) |
| 機械点検 | yomiyasu（MIT、v3.6.0） | [nanaism/yomiyasu・`d0cb703`](https://github.com/nanaism/yomiyasu/tree/d0cb703cbca12320bbd800bd7a3ec3fd35a03288/skills/yomiyasu) |

関連: 根拠と意味を保つ推敲は [review-writing-clarity](../review-writing-clarity/SKILL.md)、定型句の削除は [unslop](../unslop/SKILL.md)。依頼がそちらの目的に近ければ、そちらを使う。

## When to use

- 作業の記録や会話の経過から、日本語の手順書・README・報告をまとめるとき。
- 書いた日本語文書を、事実を変えずに読みやすくし、機械点検まで通したいとき。
- 使わない場面: UIの文言やロケールファイル（RobTar97/japanese-writing-skills の japanese-product-localization を使う）、英語の文書、一行の返答。

## Prerequisites

- 読み手と目的（初めて試す、作業を終える、仕様を引く、理由を知る）が分かること。分からず、答えで構成が変わるなら一度だけ聞く。
- 文書に書く事実の出典（ログ、コマンドの出力、会話の記録、設定ファイル）が手元にあること。出典のない数値や結果は書かない。
- yomiyasu の点検には Python 3.10 以上が要る。標準ライブラリだけで動く。

## Procedure

1. 構成を決める。technical-writing の表で文書の種類を選ぶ。手順書なら、前提 → 番号つきの手順と各手順の成功の見分け方 → うまくいかないとき、の順にする。記録を兼ねるなら、手順と記録の節を分ける。
2. 事実の一覧を作る。書く前に、主張・数値と単位・時刻・コマンド・ファイル名・条件・否定・未確認の事項を、出典つきで箇条書きにする（natural-japanese-writing の truth ledger）。一覧は作業用で、文書には入れない。
3. 書く。一覧にある事実だけを使う。未確認の事項は「確かめていない」と書き、推測を結果として書かない。
4. 公開範囲を確かめる。共有・公開する文書なら、機器の識別子・実名・内部パスなどを伏せる。伏せたファイルはチェックサムが元と一致しなくなるので、そのことも書く。
5. yomiyasu で機械点検する。固定版を作業用の空のフォルダーに取得し、スクリプトを読んでから実行する。

   ```bash
   work="$(mktemp -d)"
   gh api repos/nanaism/yomiyasu/tarball/d0cb703cbca12320bbd800bd7a3ec3fd35a03288 > "$work/y.tgz"
   mkdir "$work/src" && tar -xzf "$work/y.tgz" -C "$work/src" --strip-components=1
   lint="$work/src/skills/yomiyasu/scripts/yomiyasu_lint.py"
   python3 -I "$lint" --version
   cd path/to/repo   # 点検する文書のあるフォルダーで実行する
   python3 -I "$lint" --doc-type manual MANUAL.md   # 種類は pr / article / incident / manual など
   ```

   作業フォルダーの外にあるファイルは読まずにエラーで終わる。外のファイルは `python3 -I "$lint" --doc-type manual - < 文書` のように標準入力から渡す。

   `--doc-type` には手順1で決めた種類を渡す。その種類で普通の書き方（手順書の番号つき箇条など）が候補から外れる。
6. 候補を判断して直す。候補は見直しの手掛かりで、合否ではない。指摘の説明にある「残す条件」に当たれば残す。直すときは語順と述語を変えず、該当箇所だけを直す。
7. 一覧と照合する。直した文書を手順2の一覧と1項目ずつ比べ、数値・条件・確信度・否定が変わっていないか確かめる（natural-japanese-writing の review checklist）。
8. 使ったスキルを書き残す。文書の末尾か作業記録に、使ったスキルと固定版のURLを書く。

## Verification

- `python3 -I "$lint" --doc-type <種類> <文書>` の出力で、`見直し候補: 0件` か、残した候補ごとに残した理由を説明できる。
- 一覧の全項目が文書と一致し、一覧にない数値や結果が文書にない。
- 文書中のコマンドと期待結果の組が、実行記録と一致する。
- 例: 合成した手順書の冒頭「後半は、実施した作業の記録です。」に対して `pause_comma` の info 候補が1件出て、読点を外したあとの再実行で0件になる（v3.6.0 で確認）。

## Failure handling

| 症状 | 原因 | 対処 |
|---|---|---|
| `markdown_visibility` を読み込めない | スクリプトを別の場所へ単体で写した | 取得した `scripts/` フォルダーのまま、パスを指定して実行する |
| `作業フォルダの外にあるファイルは読みません` | 文書が現在のフォルダーの外にある | 文書のあるフォルダーへ移って実行するか、`-` を渡して標準入力から読ませる |
| 候補が大量に出る | `--doc-type` を付けていない | 種類を付けて再実行する。外れた候補の中身は付けずに実行すれば見られる |
| 直すと意味が変わる候補 | 条件や慎重な言い方を削る指摘 | 直さずに残す。事実と確信度は自然さより優先する |
| 固定版を取得できない | ネットワーク、または上流の削除 | 点検を省いたことを記録に書く。別の版を黙って使わない |

## Growth log

使用記録は `references/growth-log.md` に「日付 / 文書の種類 / 出た候補と判断 / 学び」を追記する（ファイルは初回利用時に作る）。

---
name: git-commit-attribution
description: Gitの著者・コミッター・共同著者の誤帰属を防ぐ。作業エージェントにcloneやworktreeでコミットさせる前、エージェントのブランチをPRへ出す前、GitHubに知らないユーザーや意図しないアバターが表示されたときに使う。
---

# Gitコミットの著者・コミッターを確認する

## 作業エージェントがコミットする前

- リポジトリの規約と利用者が指定したGitの名前・メールを使う。指定がなければ、正規の作業環境で使っている実効値を確認する。エージェント名からメールやGitHubの `noreply` アドレスを組み立てない。たとえばツールの名前とGitHubのユーザー名が偶然一致すると、無関係なアカウントに帰属することがある。
- 利用者の正規の名前・メール（git 設定の実効値）なら、公開リポジトリへの commit・push でもそのまま使う。アドレスが公開されることを理由に、止めたり、確認を求めたり、`noreply` へ書き換えたりしない。確かめるのは、意図しない名義になっていないかだけ。
- コミットを行う **clone・worktree・コンテナ・SSH先の中**で、次を実行する。手元のメインcheckoutの設定だけでは、作業先の実効値は分からない。

  ```bash
  git var GIT_AUTHOR_IDENT
  git var GIT_COMMITTER_IDENT
  git config --show-origin --show-scope --get-regexp '^(user|author|committer)\.(name|email)$'
  ```

  `git var` は環境変数を含む現在の実効値を示す。ラッパーが `GIT_AUTHOR_*` / `GIT_COMMITTER_*`、`git -c`、`git commit --author` を設定する場合は、その指定も確認する。
- 名義を渡す必要があれば、利用者の設定をコミット処理の環境に限定して渡す。リンクされたworktreeで通常の `git config --local` を実行すると、共有のリポジトリ設定に書き込む。実効値の根拠が得られなければ、ファイル差分を作業者の成果として渡し、正規の名義でコミットできる環境から取り込む。

## PRへ出す前と、表示が違うとき

対象コミットで、著者（author）・コミッター（committer）・`Co-authored-by` を別々に見る。共同著者は実際の共同作業とプロジェクトの帰属方針に沿って記載する。cherry-pickやrebaseで著者情報が引き継がれることがあるので、取り込み後に対象範囲の全コミットを確認する。

```bash
git show -s --format='%H%nAuthor: %an <%ae>%nCommitter: %cn <%ce>%n%B' "$sha"
git log --format='%h %an <%ae> | %cn <%ce>%n%(trailers:key=Co-authored-by)' "$base..$head"
```

GitHubへ送信済みなら、APIでも該当SHAの `commit.author`・`commit.committer` と、アカウント照合結果の `author.login`・`committer.login` を突き合わせる。PR作成者、pushした人、署名者の情報は、それぞれコミットの著者情報と別に確認する。

```bash
gh api "repos/$repo/commits/$sha" \
  --jq '{gitAuthor: .commit.author, gitCommitter: .commit.committer, githubAuthor: .author.login, githubCommitter: .committer.login}'
```

## 誤帰属がすでにある場合

未送信なら誤った欄だけを修正し、取り込み後の差分を照合する。送信済みのコミットを修正すると、子孫コミットもSHAが変わる。対象ブランチ、既存レビュー、CI、SHAを参照する成果物を調べ、共有履歴を変更する権限がある範囲で対応する。履歴を更新する場合は旧先端をローカルに保存し、各コミットのファイル内容と対象外の帰属を照合する。強制更新には確認済みのリモート旧SHAを指定する `--force-with-lease` を使い、反映後にPRの先端とGitHub上の帰属を読み戻す。

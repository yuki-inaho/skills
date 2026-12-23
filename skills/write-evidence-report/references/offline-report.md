# オフラインで読めるレポート

## ２つの条件

- **Self-consistent**：用語、データ範囲、図の入力、補正前後の条件、結果の言い切りが一致している。別実験の図・学習結果・深度補完などを、最終処理の入力だったと誤読させない。
- **Self-contained**：本文の前提が説明され、閲覧に必要なHTML・画像・動画・補足資料が同梱されている。記録された元環境のパスは出典であり、表示時に読みに行かない。

## 収集する範囲

入口HTMLのsrc・href・posterからローカルファイルを集め、リンク先HTMLもたどる。ファイルハッシュと相対パス、外部参考リンク、生成条件をmanifestへ残す。必要な添付資料は含めるが、コードに書かれたデータディレクトリ全体や学習環境まで同梱したとは言わない。

`scripts/package_report.py` はインラインCSS/JSを中心とする静的レポート向け。CSSファイルの追加依存、JavaScriptの動的読込、srcset、iframe等を見つけた場合は、対応を実装して確認するか、自己完結を未達として報告する。検出範囲を一般的な安全検証と呼ばない。

任意の公式サイト・論文のリンクは外部参考として表示し、オフライン閲覧の依存から外す。リンク先の閲覧まで必要な場合は、権限と取得可否を確認して別途同梱する。

## 実行例

スキルディレクトリを基準に実行する。コマンドの実行にラッパーを使う決まりがある環境では、それに従う。

```bash
python3 scripts/package_report.py --source-root /path/to/project \
  --entry /path/to/project/report_YYYY-MM-DD_task.html \
  --output /path/to/new-bundle --archive /path/to/new-bundle.tar.zst
zstd -t /path/to/new-bundle.tar.zst
mkdir /path/to/verification
tar --zstd -xf /path/to/new-bundle.tar.zst -C /path/to/verification
python3 scripts/package_report.py --verify /path/to/verification/new-bundle
```

元の範囲外にある必要なファイルは `--allow-file /exact/file` で個別指定する。範囲外を見つけたからといってホームディレクトリ全体を許可しない。

## 閲覧確認

別の場所へ解凍したindex.htmlを通常のブラウザで開く。サーバーを使わず、ネットワークを切った状態で主ページ、補足、図の拡大、動画再生とシークを確認する。検証ブラウザにだけ特別なfileアクセス許可を付けて成功させない。

字幕・図のラベル・色分けが小さ過ぎないかも目視する。機械的なリンク検査、動画メタデータの読込、単なるスクリーンショット保存だけでは、操作できた証拠にならない。

ZIPやtar.zstを解凍して得たコピーは、配布元の権限を後で変更しても回収されない。社内限定の配布先と閲覧範囲は、ユーザーの指定を引き継ぐ。

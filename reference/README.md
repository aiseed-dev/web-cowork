# reference/ — 再利用・参照用ファイル集

aiseed web cowork（このリポジトリ）はアーカイブ済みです。
後継プロジェクトで再利用・参照できるファイルをここにまとめています。元ファイルはリポジトリ内の元の場所にも残っています。

ライセンスは本リポジトリと同じ AGPL-3.0 です。

## 一覧

| フォルダ | 内容 | 元の場所 | 用途 |
|---|---|---|---|
| `prompts/` | 業種別の Claude 向けデザイン指示（テンプレート JSON の `system_prompt_context` を抜き出したもの） | `templates/*.json` | そのまま再利用 |
| `templates/` | テンプレート定義 JSON（UI フォーム・AI 指示・配色を1ファイルで定義） | `templates/` | 設計の参考 |
| `cloudflare/` | Cloudflare Workers + R2 のお問い合わせフォーム（ハニーポット、レート制限、CORS） | `plugins/contact-form/src/` | そのまま再利用 |
| `components/` | フレームワークに依存しない HTML/JS 部品（ギャラリー、ライトボックス、タグフィルター、ブログ、カレンダー） | `plugins/*/src/` | そのまま再利用 |
| `digikam/` | digiKam の DB（SQLite/MySQL）を直接読むモジュール | `digikam_bridge.py` | 参考（下記の注意あり） |
| `docs/` | aiseed hub 設計、スマホ版サイトビルダー構想、テンプレート仕様、プラグイン仕様 | `docs/` | 設計の参考 |
| `packaging/` | macOS（署名・公証）と Linux（AppImage）のビルドスクリプト | `packaging/` | 参考 |

## digikam_bridge.py を使う場合の注意

コードを読んで確認した範囲の既知の問題です（実際の DB での動作検証はしていません）。

1. **パス解決**：`AlbumRoots.specificPath` はボリュームのマウントポイントからの相対パスです。`identifier`（`volumeid:?uuid=...` など）を解決していないため、`/home` が別パーティションの場合や外付けディスクの場合、フルパスがずれます。
2. **内部タグの混入**：`_Digikam_Internal_Tags_` 配下の子タグ（Current Version、Color Label など）を除外していません。
3. **削除済み画像**：`Images.status` でフィルタしていないため、ゴミ箱に入れた画像が出る可能性があります。
4. **画像形式**：HEIC や RAW は Pillow 単体では開けません（`pillow-heif`、`rawpy` などが必要）。
5. **MySQL**：`mysqlclient` が依存関係に入っていません。

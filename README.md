# aiseed web creator

テンプレート + プラグイン駆動型ホームページ生成ツール。
農園、クライミンググループ、企業サイトなど、あらゆるサイトに1つのアプリで対応。

**必要なもの: Python + Claude Pro/Max のみ。** Node.js 不要。

## セットアップ

```bash
pip install -r requirements.txt
claude login   # 初回のみ
```

## 使い方

```bash
python web_creator.py
```

1. テンプレートを選択（🌿 自然農法 / 🏢 企業 / 🧗 クライミング / ...）
2. プロジェクト名を入力
3. **データタブ** でフォーム入力 + プラグインのデータセクション
4. **ビルドタブ** で生成ボタン → Claude が複数ページサイトを自律生成
5. **デプロイタブ** で Cloudflare Pages / SSH / FTP にワンクリック公開

## アーキテクチャ

```
web-creator/
├── web_creator.py            # メインアプリ（Flet GUI + Agent連携）
├── templates/                # テンプレートJSON
│   ├── natural-farm.json     # 🌿 自然農法の農家
│   ├── corporate.json        # 🏢 企業ホームページ
│   ├── mirai-climbing.json   # 🧗 クライミンググループ
│   └── (your-template.json)  # 自由に追加可能
├── plugins/                  # プラグイン（機能拡張）
│   ├── photo-gallery/        # 📸 フォトギャラリー
│   │   ├── plugin.json
│   │   └── src/              # Claudeが参考にするリファレンスコード
│   └── blog/                 # 📝 ブログ
│       ├── plugin.json
│       └── src/
├── projects/                 # プロジェクトデータ（自動生成）
│   └── my-farm/
│       ├── site_data.json
│       ├── config.json       # デプロイ設定（.gitignore対象）
│       └── output/           # 生成された HTML/CSS/JS
└── requirements.txt
```

## テンプレート

テンプレートJSON 1ファイルが以下を定義:

- **テーマカラー** — UIの配色がテンプレートに合わせて変化
- **データセクション** — フォームフィールドが自動生成（テキスト/ドロップダウン/チェックボックス/日付/マークダウン/画像）
- **システムプロンプト** — Claude へのドメイン特化指示（デザイン方針、トーン）
- **デフォルトページ構成** — 自由にカスタマイズ可能

### 収録テンプレート

| テンプレート | 用途 |
|-------------|------|
| 🌿 自然農法の農家 | 有機農業・自然栽培の農園サイト |
| 🏢 企業ホームページ | 会社概要・採用・IR等の企業サイト |
| 🧗 Mirai Climbing | クライミングコミュニティのサイト |

### 自分のテンプレートを作る

`templates/` に JSON ファイルを追加するだけ。アプリを再起動すれば選択画面に表示されます。
詳細は [docs/template-spec.md](docs/template-spec.md) を参照。

## プラグイン

テンプレートに依存しない共通機能を「プラグイン」として提供します。
プラグインは `plugins/` に配置するだけで、全テンプレートで利用可能です。

| プラグイン | 機能 |
|-----------|------|
| 📸 フォトギャラリー | タグフィルタ、ライトボックス、コレクション、digiKam 一括インポート |
| 📝 ブログ | 記事管理、カテゴリ・タグフィルタ、WordPress XML インポート |

プラグインの `data_sections` はデータタブに自動追加されます。
詳細は [docs/plugin-spec.md](docs/plugin-spec.md) を参照。

## digiKam 連携

[digiKam](https://www.digikam.org/) で管理している写真をサイトに活用できます。

- **画像フィールド** — digiKam ブラウザから写真を選択（WebP自動変換）
- **一括インポート** — タグ・タイトル・説明のメタデータごと一括登録
- **タグフィルタ** — digiKam のタグでギャラリーをフィルタリング

## デプロイ

3つのデプロイ方式に対応:

| 方式 | 説明 |
|------|------|
| **Cloudflare Pages** | 無料CDN、カスタムドメイン対応 |
| **SSH (rsync)** | 自前サーバー、さくらVPS等 |
| **FTP** | レンタルサーバー（ロリポップ、エックスサーバー等） |

## WordPressテーマ参照

WordPress.org のプロ品質テーマを、デザインの参考として使えます。
**WordPress自体は一切使いません。** テーマのスクリーンショットと説明をClaudeに渡し、
そのデザインの方向性を参考にした pure HTML/CSS を生成します。

## SEO

データタブの SEO セクションで以下を設定可能:

- Google Analytics / Google Tag Manager
- meta description / keywords / OGP画像 / favicon
- 構造化データ（LocalBusiness, Organization 等）
- noindex ページ指定

## SaaS との比較

| | お名前.com AIホームページパック | aiseed web creator |
|---|---|---|
| 月額 | 2,596円 | 0円 |
| ページ数 | WordPress依存 | 自由にカスタマイズ |
| 技術 | PHP + MySQL + WordPress | pure HTML/CSS/JS |
| ホスティング | お名前.comサーバー | Cloudflare Pages / SSH / FTP |
| ロックイン | サーバー依存 | HTMLファイルが手元に残る |
| テンプレート | WordPress テーマ | JSONテンプレート + プラグイン + WPテーマ参照 |
| 画像管理 | WordPress メディア | digiKam 連携（メタデータ活用） |
| AI | 独自AI（限定的） | Claude（最新モデル直接） |

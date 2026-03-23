# プラグイン仕様書

aiseed web cowork のプラグインは、ユーザーと Claude が一緒にサイトに組み込むための**指示書**です。
プラグインは `plugins/` ディレクトリに配置するだけで、全テンプレートで利用可能です。

## 設計思想

WordPress のプラグインはシステムが実行するため複雑な API が必要ですが、
aiseed のプラグインは **Claude が コードを読んで組み込む** ため、仕様は最小限です。

- `plugin.json` = Claudeへの指示書（メタデータ + 設定 + 指示）
- リポジトリ内のコード = Claudeが読んで参考にする実装
- インストール = `plugins/` に配置するだけ

## plugin.json スキーマ

```json
{
  "plugin_name": "string（必須・表示名）",
  "plugin_id": "string（必須・英数字ケバブケース）",
  "icon": "string（必須・絵文字1文字）",
  "description": "string（必須・プラグインの説明）",
  "repository": "string（必須・GitHubリポジトリURL）",
  "requires": {
    "api_keys": ["string（必要なAPIキーの名前）"],
    "infrastructure": ["string（必要なインフラ）"]
  },
  "data_sections": [
    {
      "id": "string（セクションID）",
      "title": "string（表示名）",
      "type": "fields | list",
      "item_label_key": "string（list型の場合）",
      "item_subtitle_template": "string（list型の場合）",
      "fields": ["（テンプレートの data_sections と同じ形式）"]
    }
  ],
  "settings": [
    {
      "key": "string",
      "label": "string",
      "type": "text | checkbox | dropdown",
      "default": "any（任意）",
      "choices": ["string（dropdownの場合）"]
    }
  ],
  "imports": [
    {
      "id": "string（インポートID）",
      "label": "string（ボタン表示テキスト）",
      "icon": "string（絵文字）",
      "description": "string（説明）",
      "file_extensions": ["string（対応拡張子）"]
    }
  ],
  "instructions": "string（必須・Claudeへの組み込み指示）"
}
```

### フィールド説明

| フィールド | 必須 | 説明 |
|-----------|------|------|
| `plugin_name` | ✅ | UI表示名 |
| `plugin_id` | ✅ | 一意の識別子 |
| `icon` | ✅ | 絵文字アイコン |
| `description` | ✅ | プラグインの説明 |
| `repository` | ✅ | ソースコードのGitHubリポジトリ |
| `requires.api_keys` | | ユーザーが設定するAPIキーの一覧 |
| `requires.infrastructure` | | 必要なインフラ（cloudflare-workers, supabase 等） |
| `data_sections` | | プラグインが追加するデータセクション。テンプレートの data_sections と同じ形式で、データタブに自動追加される |
| `settings` | | ユーザーが設定する項目（UIで自動生成される） |
| `imports` | | ファイルインポート機能の定義 |
| `instructions` | ✅ | Claudeがプラグインを組み込む際に読む指示 |

## 収録プラグイン

### 📸 フォトギャラリー (`photo-gallery`)

digiKam 連携のフォトギャラリー。タグフィルタ、ライトボックス、コレクション管理。

```
plugins/photo-gallery/
├── plugin.json
└── src/
    ├── gallery-grid.html  # グリッドレイアウト
    ├── lightbox.html      # ライトボックス
    └── tag-filter.js      # タグフィルタ + ライトボックス制御
```

**data_sections:**
- `gallery` — 写真リスト（画像、タイトル、タグ、説明、撮影日）
- `collections` — コレクション管理（名前、説明、カバー画像）

**特殊機能:** `image` フィールドを持つため、「digiKam 一括インポート」ボタンが自動表示される。

### 📝 ブログ (`blog`)

本格的なブログ機能。カテゴリ・タグフィルタ、記事個別ページ、WordPress インポート対応。

```
plugins/blog/
├── plugin.json
└── src/
    ├── blog-list.html   # 記事一覧（カテゴリフィルタ、カードグリッド）
    └── blog-post.html   # 個別記事（前後ナビ、SNSシェア、タグ）
```

**data_sections:**
- `blog` — ブログ記事リスト（タイトル、スラッグ、日付、カテゴリ、タグ、サムネイル、抜粋、本文、ステータス）

**imports:**
- `wordpress-xml` — WordPress WXR エクスポートファイルから記事を一括インポート

**settings:**
- `posts_per_page` — 一覧の表示件数
- `show_date`, `show_category`, `show_tags` — 表示制御
- `page_filename` — 一覧ページのファイル名

## プラグインの例（将来）

### フロントエンドのみ（Google Maps）

```
aiseed-plugin-google-maps/
├── plugin.json
├── README.md
└── src/
    └── snippet.html      # 埋め込みコードのサンプル
```

```json
{
  "plugin_name": "Google Maps",
  "plugin_id": "google-maps",
  "icon": "🗺️",
  "description": "Google Maps埋め込みでアクセスページを強化",
  "repository": "https://github.com/aiseed-lab/aiseed-plugin-google-maps",
  "requires": {
    "api_keys": ["GOOGLE_MAPS_API_KEY"],
    "infrastructure": []
  },
  "settings": [
    {"key": "address", "label": "住所", "type": "text"},
    {"key": "zoom", "label": "ズームレベル", "type": "text", "default": "15"},
    {"key": "style", "label": "地図スタイル", "type": "dropdown",
     "choices": ["標準", "ダーク", "レトロ", "シルバー"]}
  ],
  "instructions": "src/snippet.htmlを参考に、アクセスページにGoogle Mapsのiframe埋め込みを追加してください。APIキーとsettingsの値を使用してください。"
}
```

### バックエンド付き（お問い合わせフォーム）

```
aiseed-plugin-contact-form/
├── plugin.json
├── README.md
└── src/
    ├── form.html         # フォームHTMLサンプル
    ├── worker.js         # Cloudflare Worker
    └── validation.js     # バリデーション
```

```json
{
  "plugin_name": "お問い合わせフォーム",
  "plugin_id": "contact-form",
  "icon": "📧",
  "description": "Cloudflare Workers + Resend APIでメール送信",
  "repository": "https://github.com/aiseed-lab/aiseed-plugin-contact-form",
  "requires": {
    "api_keys": ["RESEND_API_KEY"],
    "infrastructure": ["cloudflare-workers"]
  },
  "settings": [
    {"key": "to_email", "label": "送信先メールアドレス", "type": "text"},
    {"key": "subject_prefix", "label": "件名プレフィックス", "type": "text", "default": "[お問い合わせ]"},
    {"key": "fields", "label": "フォーム項目", "type": "dropdown",
     "choices": ["名前・メール・本文", "名前・メール・電話・本文", "カスタム"]}
  ],
  "instructions": "src/のコードを参考に、フロントエンドにフォームHTMLを生成し、バックエンドのWorkerコードをoutput/workers/に配置してください。Resend APIでメール送信します。"
}
```

### EC・決済（Stripe）

```json
{
  "plugin_name": "Stripe 決済",
  "plugin_id": "stripe-checkout",
  "icon": "💳",
  "description": "Stripe Checkoutで商品販売・決済",
  "repository": "https://github.com/aiseed-lab/aiseed-plugin-stripe",
  "requires": {
    "api_keys": ["STRIPE_PUBLIC_KEY", "STRIPE_SECRET_KEY"],
    "infrastructure": ["cloudflare-workers"]
  },
  "settings": [
    {"key": "currency", "label": "通貨", "type": "dropdown", "choices": ["jpy", "usd"]},
    {"key": "success_page", "label": "決済成功ページ", "type": "text", "default": "thanks.html"}
  ],
  "instructions": "src/のコードを参考に、商品一覧にStripe Checkoutボタンを追加してください。Workerで Checkout Session を作成し、Webhookで決済完了を処理します。"
}
```

## プラグインの使い方（ユーザー視点）

1. プラグインのリポジトリをクローン（または `plugin.json` をダウンロード）
2. アプリの `plugins/` フォルダに配置
3. アプリを起動すると、データタブにプラグインのセクションが表示される
4. プラグイン設定でAPIキーや設定を入力
5. ビルド時にClaudeがプラグインを読み込み、サイトに組み込む

```
web-creator/
├── plugins/
│   ├── photo-gallery/    # 収録済み
│   │   ├── plugin.json
│   │   └── src/
│   ├── blog/             # 収録済み
│   │   ├── plugin.json
│   │   └── src/
│   └── google-maps/      # ユーザーが追加
│       └── plugin.json
├── templates/
└── projects/
```

## plugin_config.json

APIキーや設定値はプロジェクト内の `plugin_config.json` に保存されます。
**このファイルにはAPIキーが含まれるため、.gitignore対象です。**

```json
{
  "google-maps": {
    "api_keys": {
      "GOOGLE_MAPS_API_KEY": "AIza..."
    },
    "settings": {
      "address": "徳島県神山町",
      "zoom": "15",
      "style": "標準"
    }
  }
}
```

## プラグイン開発チェックリスト

- [ ] `plugin.json` が正しいスキーマに従っている
- [ ] `README.md` にセットアップ手順を記載
- [ ] `src/` にClaudeが参考にするコードサンプルがある
- [ ] `instructions` に Claude への組み込み指示が明確に書かれている
- [ ] APIキーの取得手順がREADMEに書かれている
- [ ] インフラ要件（Workers, Supabase等）が明記されている
- [ ] ライセンスを明記

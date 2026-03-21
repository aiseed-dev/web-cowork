# プラグイン仕様書

aiseed web creator のプラグインは、Claudeが読んで理解し、サイトに組み込むための**指示書**です。
各プラグインは独立したリポジトリで開発・配布します。

## 設計思想

WordPress のプラグインはシステムが実行するため複雑な API が必要ですが、
aiseed のプラグインは **Claude が コードを読んで組み込む** ため、仕様は最小限です。

- `plugin.json` = Claudeへの指示書（メタデータ + 設定 + 指示）
- リポジトリ内のコード = Claudeが読んで参考にする実装
- インストール = Claude がコードを理解してサイトに組み込む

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
  "instructions": "string（必須・Claudeへの組み込み指示）"
}
```

### フィールド説明

| フィールド | 説明 |
|-----------|------|
| `plugin_name` | UI表示名 |
| `plugin_id` | 一意の識別子 |
| `repository` | ソースコードのGitHubリポジトリ |
| `requires.api_keys` | ユーザーが設定するAPIキーの一覧 |
| `requires.infrastructure` | 必要なインフラ（cloudflare-workers, supabase 等） |
| `data_sections` | プラグインが追加するデータセクション（任意）。テンプレートの data_sections と同じ形式で、エディタUIに自動追加される |
| `settings` | ユーザーが設定する項目（UIで自動生成される） |
| `instructions` | Claudeがプラグインを組み込む際に読む指示 |

## リポジトリ構成例

各プラグインは独立したリポジトリとして開発します。

### data_sections 付き（フォトギャラリー）

digiKam 連携でデータセクションを持つプラグインの例です。

```
aiseed-plugin-photo-gallery/
├── plugin.json
├── README.md
└── src/
    ├── gallery-grid.html  # グリッドレイアウト
    ├── lightbox.html      # ライトボックス
    └── tag-filter.js      # タグフィルタ + ライトボックス制御
```

`data_sections` を持つプラグインは、有効化するとエディタUIにデータ入力セクションが追加されます。
フォトギャラリーの場合、「ギャラリー」リストセクションと「コレクション」リストセクションが追加され、
digiKam 一括インポートボタンでメタデータ付きの写真を一括登録できます。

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

```
aiseed-plugin-stripe/
├── plugin.json
├── README.md
└── src/
    ├── checkout.html     # 決済ボタンUI
    ├── worker.js         # Stripe Checkout Session作成
    └── webhook.js        # 決済完了Webhook
```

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

### DB連携（Supabase）

```
aiseed-plugin-supabase/
├── plugin.json
├── README.md
└── src/
    ├── client.js         # Supabase JS クライアント
    ├── auth.html         # ログインUI
    └── schema.sql        # テーブル定義例
```

```json
{
  "plugin_name": "Supabase 連携",
  "plugin_id": "supabase",
  "icon": "🔐",
  "description": "Supabaseで認証・データベース・ストレージ",
  "repository": "https://github.com/aiseed-lab/aiseed-plugin-supabase",
  "requires": {
    "api_keys": ["SUPABASE_URL", "SUPABASE_ANON_KEY"],
    "infrastructure": ["supabase"]
  },
  "settings": [
    {"key": "auth_providers", "label": "認証方法", "type": "dropdown",
     "choices": ["メール/パスワード", "Google", "GitHub"]},
    {"key": "enable_storage", "label": "ストレージ使用", "type": "checkbox", "default": false}
  ],
  "instructions": "src/のコードを参考に、Supabase JS clientをサイトに組み込んでください。schema.sqlをデータベース設計の参考にしてください。"
}
```

## プラグインの使い方（ユーザー視点）

1. プラグインのリポジトリをクローン（または `plugin.json` をダウンロード）
2. プロジェクトの `plugins/` フォルダに配置
3. アプリのプラグイン設定でAPIキーや設定を入力
4. ビルド時にClaudeがプラグインを読み込み、サイトに組み込む

```
my-website/
├── template.json
├── site_data.json
├── plugins/
│   ├── google-maps/
│   │   └── plugin.json
│   └── contact-form/
│       └── plugin.json
├── plugin_config.json    # APIキー・設定値（.gitignore対象）
└── output/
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
  },
  "contact-form": {
    "api_keys": {
      "RESEND_API_KEY": "re_..."
    },
    "settings": {
      "to_email": "info@example.com",
      "subject_prefix": "[お問い合わせ]",
      "fields": "名前・メール・本文"
    }
  }
}
```

## プラグイン開発チェックリスト

- [ ] `plugin.json` が正しいスキーマに従っている
- [ ] `README.md` にセットアップ手順を記載
- [ ] `src/` にClaudeが参考にするコードサンプルがある
- [ ] APIキーの取得手順がREADMEに書かれている
- [ ] インフラ要件（Workers, Supabase等）が明記されている
- [ ] ライセンスを明記

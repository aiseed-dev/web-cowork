# MCP / API 仕様書

aiseed web creator が使用する MCP ツールと外部 API の仕様です。

## MCP Server: aiseed

Claude Agent SDK のセッション中に利用可能なツール群です。プロジェクトごとに MCP サーバーが動的に生成されます。

### get_site_data

サイトの全データをJSON形式で取得します。

**パラメータ:** なし

**レスポンス:**
```json
{
  "content": [{
    "type": "text",
    "text": "{\"_template_id\":\"natural-farm\",\"_template_name\":\"自然農法の農家\",\"basic\":{\"name\":\"阿波自然農園\",...},\"items\":[...],\"pages\":[...],\"site\":{...}}"
  }]
}
```

**データ構造:**
```json
{
  "_template_id": "テンプレートID",
  "_template_name": "テンプレート表示名",
  "{section_id}": { ... },       // fields型セクションのデータ
  "{section_id}": [ ... ],       // list型セクションのデータ
  "pages": [                     // ページ構成
    {
      "filename": "index.html",
      "title": "トップページ",
      "description": "ヒーロー画像、紹介、最新情報"
    }
  ],
  "site": {                      // デザイン設定
    "style": "温かみ・ナチュラル",
    "color_theme": "土と緑（アースカラー）",
    "extra_request": "ユーザーの自由リクエスト"
  },
  "wp_theme_ref": {              // WordPressテーマ参照（任意）
    "name": "テーマ名",
    "slug": "theme-slug",
    "screenshot_url": "https://...",
    "description": "テーマの説明",
    "tags": ["tag1", "tag2"],
    "preview_url": "https://..."
  }
}
```

### get_deploy_config

デプロイ設定を取得します。

**パラメータ:** なし

**レスポンス:**
```json
{
  "content": [{
    "type": "text",
    "text": "{\"cf_project_name\":\"my-site\",\"cf_account_id\":\"...\",\"cf_api_token\":\"...\"}"
  }]
}
```

### save_deploy_config

デプロイ設定を保存します。

**パラメータ:**

| 名前 | 型 | 説明 |
|------|-----|------|
| `project_name` | string | Cloudflare Pages プロジェクト名 |

**レスポンス:**
```json
{
  "content": [{
    "type": "text",
    "text": "保存: my-site.pages.dev"
  }]
}
```

### log_action

操作を履歴ファイル（history.json）に記録します。

**パラメータ:**

| 名前 | 型 | 説明 |
|------|-----|------|
| `action` | string | 操作名（例: "site_generated"） |
| `detail` | string | 詳細（例: "5ページ生成完了"） |

**レスポンス:**
```json
{
  "content": [{
    "type": "text",
    "text": "記録: site_generated"
  }]
}
```

**history.json の形式:**
```json
[
  {
    "timestamp": "2026-03-19T15:30:00.000000",
    "action": "site_generated",
    "detail": "5ページ生成完了"
  }
]
```

## Claude Agent SDK 設定

ビルド時に使用される ClaudeAgentOptions:

```python
ClaudeAgentOptions(
    system_prompt=build_system_prompt(...),
    allowed_tools=[
        "Read", "Write", "Edit", "Bash",
        "mcp__aiseed__get_site_data",
        "mcp__aiseed__get_deploy_config",
        "mcp__aiseed__save_deploy_config",
        "mcp__aiseed__log_action"
    ],
    permission_mode="acceptEdits",
    mcp_servers={"aiseed": mcp_server},
    cwd=str(project_dir),
    max_turns=40
)
```

| 設定 | 値 | 説明 |
|------|-----|------|
| `permission_mode` | `acceptEdits` | ファイル編集は自動許可 |
| `max_turns` | `40` | 最大ターン数 |
| `cwd` | プロジェクトディレクトリ | 作業ディレクトリ |

## システムプロンプト構造

`build_system_prompt()` が以下の構造でシステムプロンプトを構築します:

```
[テンプレートのsystem_prompt_context]

## ツール
- get_site_data: サイトの全データ取得
- get_deploy_config / save_deploy_config: デプロイ設定
- log_action: 操作記録
- Write / Edit / Read / Bash: ファイル操作

## 出力先（複数ページ構成）
{output_dir}/ 以下に以下のファイルを生成:
  - css/style.css … 共通スタイルシート
  - index.html   … トップページ（...）
  - about.html   … About（...）
  ...

## デザイン参照: WordPress テーマ「○○」（選択時のみ）
...

## SEO 設定（設定がある場合のみ）
...

## プラグイン: 📸 フォトギャラリー（有効時のみ）
[プラグインの instructions フィールドの内容]

## プラグイン: 📝 ブログ（有効時のみ）
[プラグインの instructions フィールドの内容]

## 複数ページ共通ルール
1. 全ページで共通のヘッダー（ナビゲーション）とフッターを持つ
2. ナビは相対パスリンク（./about.html 等）
3. 共通CSSは css/style.css に分離
4. 全ページに OGPタグ、meta description
5. レスポンシブ・モバイルファースト
6. セマンティックHTML5、日本語
```

プラグインの `instructions` はビルド時に自動的にシステムプロンプトに追加されます。
プラグインの `src/` 内のリファレンスコードは Claude が `Read` ツールで読み取って参考にします。

## 外部 API

### WordPress.org Theme API

テーマ検索に使用。認証不要。

**エンドポイント:**
```
GET https://api.wordpress.org/themes/info/1.2/
```

**パラメータ:**

| 名前 | 値 | 説明 |
|------|-----|------|
| `action` | `query_themes` | テーマ検索 |
| `request[search]` | 検索キーワード | 例: "farm" |
| `request[per_page]` | 数値 | 取得件数（最大12） |

**レスポンス（抜粋）:**
```json
{
  "themes": [
    {
      "name": "Theme Name",
      "slug": "theme-slug",
      "screenshot_url": "https://...",
      "description": "...",
      "tags": {"responsive": "Responsive", ...},
      "homepage": "https://...",
      "preview_url": "https://..."
    }
  ]
}
```

### Cloudflare Pages API v4

サイトのデプロイに使用。

**ベース URL:**
```
https://api.cloudflare.com/client/v4/accounts/{account_id}/pages/projects
```

**認証ヘッダー:**
```
Authorization: Bearer {api_token}
```

**使用エンドポイント:**

| メソッド | パス | 説明 |
|----------|------|------|
| `GET` | `/{project_name}` | プロジェクト存在確認 |
| `POST` | `/` | プロジェクト新規作成 |
| `POST` | `/{project_name}/deployments` | ファイルアップロード＆デプロイ |

**デプロイリクエスト:**
- Content-Type: `multipart/form-data`
- 各ファイルのキー: `/` から始まる相対パス（例: `/index.html`, `/css/style.css`）

**デプロイレスポンス:**
```json
{
  "result": {
    "url": "https://abc123.project-name.pages.dev"
  }
}
```

## プロジェクトデータファイル

### site_data.json

ユーザーが入力した全データ。MCP の `get_site_data` で取得されるデータと同一。

### config.json

デプロイ設定。**機密情報を含むため `.gitignore` 対象。**

```json
{
  "cf_project_name": "my-site",
  "cf_account_id": "abc123...",
  "cf_api_token": "xyz789..."
}
```

### history.json

操作履歴。`log_action` ツールで追記される。

```json
[
  {"timestamp": "2026-03-19T15:30:00", "action": "site_generated", "detail": "7ページ生成完了"},
  {"timestamp": "2026-03-19T15:45:00", "action": "deployed", "detail": "my-site.pages.dev"}
]
```

# アーキテクチャ設計書

## 概要

aiseed web creator は「テンプレート駆動型」のホームページ生成ツールです。
1つのアプリケーションで、農園・クライミングクラブ・カフェなど、あらゆるジャンルのサイトを生成できます。

**設計原則:**
- テンプレートJSON 1ファイルが UI・プロンプト・データ構造のすべてを定義
- Claude Agent SDK がサイトを自律生成（ユーザーはコードを書かない）
- pure HTML/CSS/JS 出力（フレームワーク依存なし）
- Python のみで動作（Node.js 不要）

## システム構成図

```
┌─────────────────────────────────────────────────────┐
│                   Flet GUI (Python)                  │
│                                                      │
│  ┌──────────┐  ┌──────────┐  ┌──────────────────┐   │
│  │ データタブ │  │ ビルドタブ │  │ デプロイタブ      │   │
│  │(動的フォーム)│ │(チャット)  │  │(Cloudflare Pages)│   │
│  └─────┬────┘  └─────┬────┘  └────────┬─────────┘   │
│        │             │                │              │
│        ▼             ▼                ▼              │
│  ┌──────────┐  ┌──────────────┐  ┌──────────┐       │
│  │site_data  │  │Claude Agent  │  │CF API    │       │
│  │  .json    │  │   SDK        │  │(requests)│       │
│  └──────────┘  └──────┬───────┘  └──────────┘       │
│                       │                              │
│                 ┌─────┴──────┐                       │
│                 │ MCP Server │                       │
│                 │  (aiseed)  │                       │
│                 └────────────┘                       │
└─────────────────────────────────────────────────────┘
                        │
                        ▼
              ┌──────────────────┐
              │  output/          │
              │  ├── css/style.css│
              │  ├── index.html   │
              │  ├── about.html   │
              │  └── ...          │
              └──────────────────┘
```

## ディレクトリ構造

```
aiseed-web-creator/
├── web_creator.py          # メインアプリ（Flet GUI + Agent連携）
├── templates/              # テンプレートJSON（ドメイン定義）
│   ├── natural-farm.json   # 🌿 自然農法の農家
│   └── mirai-climbing.json # 🧗 クライミンググループ
├── projects/               # プロジェクトデータ（実行時に自動生成）
│   └── {project-name}/
│       ├── site_data.json  # ユーザー入力データ
│       ├── config.json     # デプロイ設定（CF認証情報）
│       ├── history.json    # 操作履歴
│       └── output/         # 生成された HTML/CSS/JS
├── docs/                   # ドキュメント
├── requirements.txt        # Python依存パッケージ
├── pyproject.toml          # プロジェクトメタデータ
└── .gitignore
```

## コンポーネント詳細

### 1. テンプレートエンジン

テンプレートJSON がアプリ全体の振る舞いを制御します。

```
テンプレートJSON
    │
    ├── theme        → GUI のカラースキーム
    ├── data_sections → フォームUI の動的生成
    ├── system_prompt_context → Claude への指示
    ├── default_pages → ページ構成の初期値
    ├── site_styles  → デザインスタイル選択肢
    └── color_themes → カラーテーマ選択肢
```

**フォーム動的生成の流れ:**
1. テンプレートの `data_sections` を読み取り
2. `type: "fields"` → 固定フィールド群を生成
3. `type: "list"` → リスト型UI（追加/編集/削除ダイアログ）を生成
4. フィールドの `type` に応じてウィジェット生成:
   - `(default)` → TextField
   - `checkbox` → Checkbox
   - `date` → TextField + DatePicker
   - `datetime` → TextField + DatePicker + 時刻
   - `markdown` → TextField(大) + プレビュートグル
   - `choices` → Dropdown

### 2. Claude Agent SDK 連携

ビルド時に Claude Agent SDK を使用してサイトを自律生成します。

```
ユーザー ──[生成ボタン]──> build_system_prompt() でプロンプト構築
                                │
                                ▼
                        ClaudeSDKClient
                         ├── system_prompt（テンプレートのコンテキスト含む）
                         ├── allowed_tools（Read/Write/Edit/Bash + MCP）
                         ├── permission_mode: "acceptEdits"
                         └── max_turns: 40
                                │
                                ▼
                        Claude が自律的にファイル生成
                         ├── get_site_data → データ取得
                         ├── Write → HTML/CSS ファイル作成
                         ├── Read → 品質チェック
                         └── log_action → 操作記録
```

### 3. MCP Server (aiseed)

プロジェクトごとに MCP サーバーを生成し、Claude にプロジェクトデータへのアクセス手段を提供します。

| ツール | 説明 |
|--------|------|
| `get_site_data` | site_data.json の全データ取得 |
| `get_deploy_config` | デプロイ設定の取得 |
| `save_deploy_config` | デプロイ設定の保存 |
| `log_action` | 操作履歴の記録 |

### 4. Cloudflare Pages デプロイ

Cloudflare Pages API v4 を直接呼び出してデプロイします。

```
デプロイフロー:
1. プロジェクト存在確認 (GET /pages/projects/{name})
2. 未作成なら作成 (POST /pages/projects)
3. output/ 以下の全ファイルをアップロード (POST /pages/projects/{name}/deployments)
4. デプロイURL を表示
```

### 5. WordPress テーマ参照

WordPress.org の Theme API を使い、デザインの参考テーマを検索・選択できます。

```
WordPress.org API
    │
    ▼
テーマ検索 → スクリーンショット表示 → ユーザーが選択
    │
    ▼
wp_theme_ref として site_data.json に保存
    │
    ▼
build_system_prompt() で Claude への参照情報として注入
```

**重要:** WordPress 自体は使用しません。テーマのデザイン方向性のみ参考にします。

## データフロー

```
[テンプレートJSON] ──読込──> [GUI フォーム生成]
                                │
                           ユーザー入力
                                │
                                ▼
                         [site_data.json] ──保存──> [プロジェクトディレクトリ]
                                │
                           生成ボタン
                                │
                                ▼
                     [system_prompt 構築]
                      ├── テンプレートのコンテキスト
                      ├── ページ構成
                      └── WPテーマ参照（任意）
                                │
                                ▼
                     [Claude Agent SDK]
                      ├── MCP: get_site_data
                      ├── Write: HTML/CSS/JS
                      └── log_action: 履歴
                                │
                                ▼
                         [output/ ディレクトリ]
                          ├── index.html
                          ├── css/style.css
                          └── (各ページ)
                                │
                    ┌───────────┴───────────┐
                    ▼                       ▼
              [ローカルプレビュー]     [CF Pages デプロイ]
              http://localhost:8080    https://{name}.pages.dev
```

## 技術スタック

| レイヤー | 技術 | 役割 |
|----------|------|------|
| GUI | Flet (Flutter for Python) | クロスプラットフォーム UI |
| AI | Claude Agent SDK | サイト自律生成 |
| ツール連携 | MCP (Model Context Protocol) | Claude にデータアクセス提供 |
| HTTP | requests | WP API / CF API 呼び出し |
| デプロイ | Cloudflare Pages API | 静的サイトホスティング |
| 出力 | pure HTML/CSS/JS | フレームワーク非依存 |

## セキュリティ考慮事項

- **CF API トークン**: `config.json` に保存（`.gitignore` 対象）
- **Claude 認証**: `claude login` による OAuth（API Key 不要）
- **MCP permission_mode**: `acceptEdits`（ファイル編集は許可、その他は確認）
- **出力ファイル**: プロジェクトディレクトリ内に限定

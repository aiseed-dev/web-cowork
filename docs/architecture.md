# アーキテクチャ設計書

## 概要

aiseed web cowork は「AI と一緒にホームページを作る」ツールです。テンプレート + プラグイン駆動型で、
1つのアプリケーションで、農園・クライミングクラブ・企業など、あらゆるジャンルのサイトを AI と一緒に作れます。

**設計原則:**
- テンプレートJSON 1ファイルが UI・プロンプト・データ構造のすべてを定義
- プラグインがテンプレート横断の共通機能を提供（ブログ、ギャラリー等）
- 2つの独立したビルド方式（Claude 直接生成 / 静的ジェネレータ）を共存
- site_data.json がメインのデータソース（GUI フォームで入力）
- pure HTML/CSS/JS 出力（フレームワーク依存なし）
- Python のみで動作（Node.js 不要）

## システム構成図

```
┌──────────────────────────────────────────────────────────────┐
│                      Flet GUI (Python)                       │
│                                                              │
│  ┌──────────────────┐  ┌──────────────────┐  ┌───────────────┐│
│  │ 📋 データタブ      │  │ ⚡ ビルドタブ       │  │ ☁️ デプロイ     ││
│  │(テンプレート+       │  │ ┌──────────────┐ │  │(CF/SSH/FTP)   ││
│  │ プラグインフォーム)  │  │ │方式A:Claude  │ │  │               ││
│  └────────┬─────────┘  │ │  直接生成     │ │  └──────┬────────┘│
│           │             │ ├──────────────┤ │         │         │
│     ┌─────▼──────┐      │ │方式B:静的    │ │  ┌──────▼──────┐  │
│     │site_data   │      │ │  ジェネレータ │ │  │CF API      │  │
│     │  .json     │      │ └──────┬───────┘ │  │SSH rsync   │  │
│     └────────────┘      └────────┼─────────┘  │FTP         │  │
│                                  │             └────────────┘  │
│     ┌────────────┐        ┌──────┴──────┐                      │
│     │ digiKam    │        │             │                      │
│     │ Browser    │   ┌────┴────┐  ┌─────┴──────┐              │
│     │(SQLite直読)│   │Claude   │  │Jinja2      │              │
│     └────────────┘   │Agent SDK│  │+Markdown   │              │
│                      │+MCP    │  │(API不使用) │              │
│                      └────────┘  └────────────┘              │
└──────────────────────────────────────────────────────────────┘
                        │
                        ▼
              ┌──────────────────┐
              │  output/          │
              │  ├── css/style.css│
              │  ├── index.html   │
              │  ├── images/      │
              │  └── ...          │
              └──────────────────┘
```

## ディレクトリ構造

```
web-creator/
├── web_creator.py          # メインアプリ（Flet GUI + Agent連携）
├── templates/              # テンプレートJSON（ドメイン定義）
│   ├── personal-blog.json  # ✍️ 個人ブログ
│   ├── portfolio.json      # 💼 ポートフォリオ
│   ├── natural-farm.json   # 🌿 自然農法の農家
│   ├── corporate.json      # 🏢 企業ホームページ
│   └── mirai-climbing.json # 🧗 クライミンググループ
├── plugins/                # プラグイン（テンプレート横断の共通機能）
│   ├── photo-gallery/      # 📸 フォトギャラリー
│   │   ├── plugin.json
│   │   └── src/            # リファレンスコード
│   └── blog/               # 📝 ブログ
│       ├── plugin.json
│       └── src/
├── static_generator.py     # 静的サイトジェネレーター（Jinja2 + Markdown）
├── projects/               # プロジェクトデータ（実行時に自動生成）
│   └── {project-name}/
│       ├── site_data.json  # ユーザー入力データ（メインのデータソース）
│       ├── config.json     # デプロイ設定（CF認証情報）
│       ├── history.json    # 操作履歴
│       ├── content/        # Markdown コンテンツ（任意、静的ジェネレータ用）
│       └── output/         # 生成された HTML/CSS/JS
│           └── _templates/ # Jinja2 テンプレート（静的ジェネレータ用）
├── docs/                   # ドキュメント
├── packaging/              # バイナリビルド設定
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
2. プラグインの `data_sections` をマージ
3. `type: "fields"` → 固定フィールド群を生成
4. `type: "list"` → リスト型UI（追加/編集/削除ダイアログ）を生成
5. フィールドの `type` に応じてウィジェット生成:
   - `(default)` → TextField
   - `checkbox` → Checkbox
   - `date` → TextField + DatePicker
   - `datetime` → TextField + DatePicker + 時刻
   - `markdown` → TextField(大) + プレビュートグル
   - `image` → digiKam ブラウザ連携 + プレビュー
   - `choices` → Dropdown

### 2. プラグインシステム

テンプレートに依存しない共通機能をプラグインとして提供します。

```
plugins/{plugin-id}/
├── plugin.json          # メタデータ + data_sections + settings + instructions
└── src/                 # Claude が参考にするリファレンスコード
    ├── component.html   # HTML/CSSテンプレート
    └── script.js        # JavaScript
```

**プラグインローダーの流れ:**
1. `plugins/` 内の全 `plugin.json` を読み込み
2. `data_sections` をテンプレートのセクションにマージ → データタブに表示
3. `settings` をプラグイン設定UIに表示
4. ビルド時に `instructions` をシステムプロンプトに注入
5. `src/` のコードを Claude が読んで参考にする

**現在のプラグイン:**

| プラグイン | data_sections | 特殊機能 |
|-----------|---------------|----------|
| 📸 フォトギャラリー | gallery, collections | digiKam一括インポート |
| 📝 ブログ | blog | WordPress XMLインポート |

### 3. digiKam 連携

digiKam の SQLite データベースを直接読み込み、写真をサイトに活用します。

```
digiKam DB (SQLite)
    │
    ▼
digiKam ブラウザ（Flet GUI）
    ├── アルバム一覧
    ├── タグフィルタ
    ├── レーティングフィルタ
    └── 写真プレビュー
         │
    ユーザーが選択
         │
         ▼
    WebP 自動変換（Pillow）
         │
         ▼
    output/images/{name}.webp
```

- **単体選択**: `image` タイプのフィールドで1枚選択
- **複数選択**: `"multiple": true` で複数枚選択
- **一括インポート**: リスト型セクションの `image` フィールドに対して digiKam から一括登録

### 4. Claude Agent SDK 連携

ビルド時に Claude Agent SDK を使用して、ユーザーと Claude が一緒にサイトを作ります。

```
ユーザー ──[生成ボタン]──> build_system_prompt() でプロンプト構築
                                │
                                ├── テンプレートの system_prompt_context
                                ├── ページ構成
                                ├── WPテーマ参照（任意）
                                ├── SEO 設定
                                └── プラグインの instructions
                                │
                                ▼
                        ClaudeSDKClient
                         ├── system_prompt
                         ├── allowed_tools（Read/Write/Edit/Bash + MCP）
                         ├── permission_mode: "acceptEdits"
                         └── max_turns: 40
                                │
                                ▼
                        Claude がユーザーの要望に基づきファイル生成
                         ├── get_site_data → データ取得
                         ├── Write → HTML/CSS ファイル作成
                         ├── Read → 品質チェック
                         └── log_action → 操作記録
```

### 5. 静的ジェネレータ（static_generator.py）

Claude API を使わずに、Jinja2 テンプレートからサイトを再生成する仕組みです。

```
site_data.json ──┐
                  ├──> Jinja2 レンダリング ──> output/*.html
content/*.md ────┘         ▲
                           │
              _templates/*.j2（Claude が初回生成）
```

**データソースの優先順位:**
1. **site_data.json**（メイン）— GUI フォームで入力した構造化データ
2. **content/*.md**（補助）— Markdown の本文。テンプレート変数 `content` で渡される

Markdown は front matter + 本文の形式:
```markdown
---
title: ページタイトル
slug: about
---
本文（Markdown 記法）
```

テンプレート側では `content` が空なら site_data からフォールバック:
```jinja2
{% if content %}
  {{ content | safe }}
{% else %}
  {{ data.basic.description }}
{% endif %}
```

**コレクション:** `content/blog/*.md` のようにサブディレクトリに置くと、
ディレクトリ名がコレクションキーとして認識される（site_data の同名キーとマージ）。

### 6. MCP Server (aiseed)

プロジェクトごとに MCP サーバーを生成し、Claude にプロジェクトデータへのアクセス手段を提供します。

| ツール | 説明 |
|--------|------|
| `get_site_data` | site_data.json の全データ取得 |
| `get_deploy_config` | デプロイ設定の取得 |
| `save_deploy_config` | デプロイ設定の保存 |
| `log_action` | 操作履歴の記録 |

### 7. デプロイ

3つの方式に対応:

| 方式 | 実装 | 用途 |
|------|------|------|
| Cloudflare Pages | CF API v4 直接呼び出し | 無料CDN、推奨 |
| SSH (rsync) | subprocess で rsync 実行 | VPS、さくらサーバー等 |
| FTP | ftplib | レンタルサーバー |

### 8. WordPress テーマ参照

WordPress.org の Theme API を使い、デザインの参考テーマを検索・選択できます。

**重要:** WordPress 自体は使用しません。テーマのデザイン方向性のみ参考にします。

## データフロー

```
[テンプレートJSON]──┐
                    ├──読込──> [GUI フォーム生成]
[プラグインJSON]───┘              │
                            ユーザー入力
                            + digiKam 画像選択
                                 │
                                 ▼
                          [site_data.json]  ← メインのデータソース
                                 │
                        ┌────────┴────────┐
                        ▼                 ▼
               方式A: Claude        方式B: 静的ジェネレータ
               直接生成              │
                 │              ┌────┴────────────┐
                 │              ▼                  ▼
                 │       [テンプレート生成]   [サイト生成]
                 │       Claude が .j2 作成   Jinja2 レンダリング
                 │       （初回のみ）         （API 不使用）
                 │              │                  ▲
                 │              ▼                  │
                 │       _templates/*.j2 ──────────┤
                 │       content/*.md（任意）───────┘
                 │
                 ▼                 ▼
          [output/ ディレクトリ]  ← どちらも同じ場所に出力
           ├── index.html
           ├── css/style.css
           ├── images/*.webp
           └── (各ページ)
                 │
     ┌───────────┴───────────┐
     ▼                       ▼
[ローカルプレビュー]     [デプロイ]
http://localhost:8080    CF / SSH / FTP
```

## 技術スタック

| レイヤー | 技術 | 役割 |
|----------|------|------|
| GUI | Flet (Flutter for Python) | クロスプラットフォーム UI |
| AI | Claude Agent SDK | AI と一緒にサイト生成（直接生成モード） |
| ツール連携 | MCP (Model Context Protocol) | Claude にデータアクセス提供 |
| テンプレート | Jinja2 | 静的ジェネレータのテンプレートエンジン |
| Markdown | markdown-it-py | コンテンツの Markdown → HTML 変換 |
| 画像管理 | digiKam + Pillow | 写真選択・WebP変換 |
| HTTP | requests | WP API / CF API 呼び出し |
| デプロイ | Cloudflare Pages API / rsync / ftplib | 静的サイトホスティング |
| 出力 | pure HTML/CSS/JS | フレームワーク非依存 |

## セキュリティ考慮事項

- **CF API トークン**: `config.json` に保存（`.gitignore` 対象）
- **Claude 認証**: `claude login` による OAuth（API Key 不要）
- **MCP permission_mode**: `acceptEdits`（ファイル編集は許可、その他は確認）
- **出力ファイル**: プロジェクトディレクトリ内に限定
- **プラグイン API キー**: `plugin_config.json` に保存（`.gitignore` 対象）

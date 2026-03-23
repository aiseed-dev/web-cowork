# aiseed web creator 仕様概要

## 何をするツールか

テンプレートを選んでデータを入力するだけで、HTML/CSS/JS の静的サイトを生成・公開できるデスクトップアプリ。
AI（Claude）がサイトを自律生成する。フレームワーク依存なしの pure HTML 出力。

---

## 全体の流れ

```
テンプレート選択 → データ入力（フォーム） → サイト生成 → プレビュー → デプロイ（公開）
```

---

## テンプレート

1つの JSON ファイルが、フォーム UI・Claude への指示・デザイン設定の全てを定義する。

```json
{
  "template_name": "カフェ",
  "template_id": "cafe",
  "icon": "☕",
  "theme": { "dark": "#1a1612", "accent": "#8b5e3c", "..." },
  "system_prompt_context": "あなたはカフェのHP制作デザイナーです。...",
  "data_sections": [
    {
      "id": "basic", "title": "店舗情報", "type": "fields",
      "fields": [
        {"key": "name", "label": "店名"},
        {"key": "description", "label": "紹介", "multiline": true}
      ]
    },
    {
      "id": "menu", "title": "メニュー", "type": "list",
      "item_label_key": "name",
      "fields": [
        {"key": "name", "label": "メニュー名"},
        {"key": "price", "label": "価格"},
        {"key": "category", "label": "カテゴリ", "choices": ["ドリンク", "フード"]}
      ]
    }
  ],
  "site_styles": ["ナチュラル", "モダン", "レトロ"],
  "color_themes": ["コーヒーブラウン", "クリーム＆グリーン"],
  "default_pages": [
    {"filename": "index.html", "title": "トップ", "description": "ヒーロー、紹介"},
    {"filename": "menu.html", "title": "メニュー", "description": "全メニュー"}
  ],
  "default_data": { "basic": {"name": ""}, "menu": [] }
}
```

### 用意済みテンプレート

| テンプレート | ID |
|---|---|
| ✍️ 個人ブログ | `personal-blog` |
| 💼 ポートフォリオ | `portfolio` |
| 🌿 自然農法の農家 | `natural-farm` |
| 🏢 企業ホームページ | `corporate` |
| 🧗 クライミンググループ | `mirai-climbing` |

---

## データ入力

テンプレートの `data_sections` からフォーム UI を動的生成。

### セクションタイプ

- **fields**: 固定フィールド群（名前、住所、紹介文など）
- **list**: 可変リスト（商品、メニュー、イベントなど）。追加・編集・削除ダイアログ付き

### フィールドタイプ

| type | UI |
|---|---|
| (デフォルト) | テキスト入力 |
| `checkbox` | チェックボックス |
| `date` | 日付ピッカー |
| `datetime` | 日時ピッカー |
| `markdown` | マークダウンエディタ + プレビュー |
| `image` | 画像選択（digiKam連携）+ プレビュー |
| `choices` 指定 | ドロップダウン |

### データの保存先

`projects/{プロジェクト名}/site_data.json` に保存。これがメインのデータソース。

---

## プラグイン

テンプレートに依存しない共通機能。`plugins/` に配置するだけで全テンプレートで使える。

```
plugins/{plugin-id}/
├── plugin.json      # メタデータ + data_sections + Claude への指示
└── src/             # Claude が参考にするリファレンスコード
```

### 収録済みプラグイン

| プラグイン | 機能 |
|---|---|
| 📸 フォトギャラリー | ギャラリー + コレクション管理、digiKam 一括インポート |
| 📝 ブログ | 記事管理、WordPress XML インポート |

プラグインの `data_sections` はテンプレートのフォームにマージされる。
ビルド時に `instructions` が Claude のシステムプロンプトに追加される。

---

## digiKam 連携

digiKam の SQLite DB を直接読み込み、写真を選択してサイトに使う。

- アルバム一覧 / タグフィルタ / レーティングフィルタ
- 選択した写真は WebP に自動変換して `output/images/` に配置
- 単体選択 / 複数選択 / 一括インポート（メタデータ付き）

---

## サイト生成（2方式）

### 方式A: Claude 直接生成

Claude Agent SDK で HTML/CSS/JS を自律生成。

```
site_data.json → システムプロンプト構築 → Claude Agent SDK → output/ にファイル生成
```

- MCP でプロジェクトデータにアクセス（get_site_data 等）
- max_turns: 40
- 生成後にチャットで修正指示可能（「色を変えて」「画像を大きく」等）

### 方式B: 静的ジェネレータ

Jinja2 テンプレート + site_data.json から生成。API 不使用。

```
初回: Claude が _templates/*.j2 を生成（1回だけ API 使用）
以後: site_data.json + Jinja2 → HTML を即座に再生成（無料）
```

- content/*.md で Markdown コンテンツも差し込み可能（任意）
- データ変更後は「サイト生成」ボタン1つで反映

---

## デザイン設定

- **スタイル選択**: テンプレートが提供するスタイル（ナチュラル、モダン等）
- **カラーテーマ**: 配色の選択
- **WordPress テーマ参照**: WP テーマのデザインを参考にできる（WP 自体は不使用）
- **追加リクエスト**: 自由記述

---

## SEO

- Google Analytics / GTM
- meta description / keywords
- OGP 画像
- favicon
- 構造化データ（LocalBusiness 等）
- ページ単位の noindex 設定

---

## デプロイ（3方式）

| 方式 | 用途 |
|---|---|
| **Cloudflare Pages** | 無料 CDN。推奨 |
| **SSH (rsync)** | VPS、さくらサーバー等 |
| **FTP** | レンタルサーバー |

デプロイ設定は `config.json` にローカル保存（.gitignore 対象）。

---

## 出力

pure HTML/CSS/JS。フレームワーク依存なし。

```
output/
├── index.html
├── about.html
├── products.html
├── css/style.css
├── images/*.webp
└── (各ページ)
```

---

## hub 連携（選択制）

デプロイタブで個別にオン/オフ:

| 機能 | 説明 |
|---|---|
| hub 掲載 | 「発見」タブに表示 |
| アクセス解析 | a.js タグ埋め込み（Cookie 不使用、個人追跡なし） |
| フォローバナー | サイトに「hub でフォロー」バナー表示 |

有効時、デプロイ完了後に `POST /api/v1/sites/sync` でサイト情報を hub に同期。
ビルド時に `output/feed.json` も自動生成。

### a.js（アクセス解析タグ）

```html
<script src="https://hub.aiseed.jp/a.js" data-site="awa-farm" defer></script>
```

- < 2KB、Cookie 不使用、個人追跡なし
- ページビュー・リファラー種別・QR 商品別の集計のみ
- `navigator.sendBeacon()` で送信

---

## 技術スタック

| レイヤー | 技術 |
|---|---|
| GUI | Flet (Flutter for Python) |
| AI | Claude Agent SDK + MCP |
| テンプレートエンジン | Jinja2 |
| Markdown | markdown-it-py |
| 画像 | digiKam + Pillow (WebP 変換) |
| デプロイ | CF Pages API / rsync / ftplib |
| 出力 | pure HTML/CSS/JS |

---

## プロジェクト構造

```
projects/{プロジェクト名}/
├── site_data.json     # ユーザー入力データ（メインデータソース）
├── template.json      # テンプレートのコピー（カスタマイズ可）
├── config.json        # デプロイ設定（.gitignore 対象）
├── history.json       # 操作履歴
├── content/           # Markdown（任意、静的ジェネレータ用）
└── output/            # 生成された HTML/CSS/JS
    └── _templates/    # Jinja2 テンプレート（静的ジェネレータ用）
```

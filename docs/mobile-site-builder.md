# スマホ体験版サイトビルダー 仕様書

## コンセプト

aiseed hub アプリ内で、簡単にホームページを作成・公開できる体験版機能。
デスクトップ版 web cowork の簡易版として、スマホだけでサイト公開まで完結する。

```
スマホ（hub アプリ）でサイト作成
│
│ API 経由でデプロイ
▼
Cloudflare Pages で公開（aiseed 管理アカウント）
│
│ a.js 自動埋め込み
▼
hub にコンテンツが増える + アクセス解析も動く
```

### デスクトップ版との違い

| 項目 | デスクトップ版 (web cowork) | スマホ体験版 (hub アプリ内) |
|------|---|---|
| プラットフォーム | Flet (Python) デスクトップアプリ | Flutter モバイルアプリ (hub 内) |
| サイト生成 | Claude Agent SDK / Jinja2 | サーバー側で生成（後述） |
| デプロイ先 | ユーザーの CF アカウント / SSH / FTP | aiseed 管理の CF Pages アカウント |
| ドメイン | `{任意}.pages.dev` | `{maker_id}.aiseed-sites.pages.dev` 等 |
| テンプレート | JSON でフル定義、自由度高 | プリセットから選ぶだけ、簡易 |
| 画像 | digiKam 連携、WebP 変換 | スマホカメラ / フォトライブラリ |
| プラグイン | 自由に追加可能 | 固定（ブログのみ等） |
| 料金 | 無料（ユーザーが CF アカウント用意） | 無料（aiseed が CF アカウント管理） |
| hub 連携 | オプトイン（選択制） | 自動（a.js 自動埋め込み） |

---

## ユーザーフロー

### 1. サイト作成開始

```
hub アプリ → 作り手タブ → 「サイトを作る」ボタン
```

作り手として登録済みでない場合は、ここで作り手登録も兼ねる。

### 2. テンプレート選択

```
┌─────────────────────────┐
│  どんなサイトを作る？      │
│                          │
│  🌿 農園・直売所          │
│  ☕ カフェ・飲食店         │
│  💼 フリーランス          │
│  🏢 小さな会社            │
│  ✍️ ブログ・情報発信       │
│  🧗 サークル・団体        │
│                          │
└─────────────────────────┘
```

デスクトップ版のテンプレート JSON をベースに、スマホ向けに簡略化したプリセットを用意。

### 3. 基本情報入力

テンプレートの `data_sections` から、最低限の項目だけを表示。

```
┌─────────────────────────┐
│  基本情報                  │
│                          │
│  名前                     │
│  ┌──────────────────┐    │
│  │ 阿波自然農園       │    │
│  └──────────────────┘    │
│                          │
│  ひとこと紹介              │
│  ┌──────────────────┐    │
│  │ 自然農法で育てた    │    │
│  │ 野菜を直売          │    │
│  └──────────────────┘    │
│                          │
│  地域                     │
│  ┌──────────────────┐    │
│  │ 徳島県名西郡       │    │
│  └──────────────────┘    │
│                          │
│  カテゴリ                  │
│  [農業 ▼]                │
│                          │
│         [次へ →]          │
└─────────────────────────┘
```

### 4. 写真追加

```
┌─────────────────────────┐
│  写真を追加                │
│                          │
│  メイン写真（ヒーロー画像）  │
│  ┌──────┐                │
│  │  📷  │ タップで選択     │
│  │  +   │                │
│  └──────┘                │
│                          │
│  その他の写真（任意）       │
│  ┌──────┐ ┌──────┐       │
│  │  📷  │ │  📷  │       │
│  │  +   │ │  +   │       │
│  └──────┘ └──────┘       │
│                          │
│         [次へ →]          │
└─────────────────────────┘
```

- スマホのカメラで撮影 or フォトライブラリから選択
- アップロード時に自動で WebP 変換 + リサイズ（max 1600px）
- Cloudflare R2 or Pages のアセットとして保存

### 5. デザイン選択

```
┌─────────────────────────┐
│  デザインを選ぶ            │
│                          │
│  ┌───────┐ ┌───────┐     │
│  │ ナチュ │ │ モダン │     │
│  │ ラル  │ │       │     │
│  │  ✓   │ │       │     │
│  └───────┘ └───────┘     │
│  ┌───────┐ ┌───────┐     │
│  │ レトロ │ │シンプル│     │
│  │       │ │       │     │
│  └───────┘ └───────┘     │
│                          │
│  カラー                   │
│  🟤 アースカラー  ✓        │
│  🟢 グリーン               │
│  🔵 ブルー                │
│                          │
│      [プレビュー]          │
│      [公開する →]          │
└─────────────────────────┘
```

### 6. 生成 & デプロイ

```
┌─────────────────────────┐
│                          │
│       🔄 生成中...        │
│                          │
│  サイトを作成しています     │
│  ████████░░ 80%          │
│                          │
│  ✅ テンプレート適用        │
│  ✅ 画像最適化             │
│  🔄 HTML 生成中           │
│  ○ デプロイ                │
│                          │
└─────────────────────────┘
```

### 7. 完成

```
┌─────────────────────────┐
│                          │
│       🎉 公開しました！    │
│                          │
│  https://awa-farm        │
│    .aiseed-sites         │
│    .pages.dev            │
│                          │
│  [サイトを見る]            │
│  [QR コードを作る]         │
│  [編集する]               │
│  [SNS でシェア]           │
│                          │
└─────────────────────────┘
```

---

## サイト生成方式

### サーバーサイド生成

スマホからは直接 Claude を呼ばず、aiseed サーバーがユーザーの入力に基づいて生成を担当。

```
hub アプリ
│
│ POST /api/v1/sites/build
│ { template, data, images }
│
▼
aiseed サーバー
│
├─ 方式A: テンプレート + Jinja2（高速・無料）
│   site_data → Jinja2 レンダリング → HTML
│
├─ 方式B: Claude API（高品質・コスト有）
│   site_data → Claude → HTML
│
▼
Cloudflare Pages API でデプロイ
│
├─ a.js 自動埋め込み（全ページ）
├─ feed.json 自動生成
│
▼
公開 URL を返す
```

**推奨: 方式A（Jinja2）をメインにし、Claude は「こだわりモード」等で選択式に。**

体験版は Jinja2 ベースの即時生成がコスト的にも速度的にも適している。

### テンプレートの共有

デスクトップ版の Jinja2 テンプレート（`_templates/*.j2`）をそのまま再利用する。
テンプレートごとに数パターンのデザインを事前生成しておく。

```
aiseed サーバー上のテンプレート:
templates/
├── natural-farm/
│   ├── natural/         # ナチュラルスタイル
│   │   ├── base.j2
│   │   ├── index.j2
│   │   └── style.css
│   ├── modern/          # モダンスタイル
│   │   ├── base.j2
│   │   ├── index.j2
│   │   └── style.css
│   └── retro/
├── cafe/
│   ├── warm/
│   ├── minimal/
│   └── ...
```

---

## データモデル

### サイトデータ（スマホ版）

デスクトップ版の `site_data.json` の簡易版。

```json
{
  "_aiseed": {
    "version": "1.0",
    "generator": "aiseed-hub-app",
    "template": "natural-farm",
    "style": "natural",
    "color_theme": "earth"
  },
  "basic": {
    "name": "阿波自然農園",
    "description": "自然農法で育てた野菜を直売しています",
    "region": "徳島県名西郡",
    "category": "農業"
  },
  "contact": {
    "address": "徳島県名西郡神山町...",
    "phone": "088-XXX-XXXX",
    "email": "info@awa-farm.example.com",
    "hours": "9:00〜17:00",
    "instagram": "@awa_farm"
  },
  "images": {
    "hero": "hero.webp",
    "gallery": ["img1.webp", "img2.webp"]
  },
  "items": [
    {
      "name": "黒田五寸人参",
      "description": "在来種。甘みが強い",
      "price": "¥400/袋",
      "image": "ninjin.webp"
    }
  ],
  "pages": [
    {"filename": "index.html", "title": "トップページ"},
    {"filename": "products.html", "title": "商品一覧"},
    {"filename": "about.html", "title": "農園について"}
  ]
}
```

### デスクトップ版との互換性

スマホ版で作ったサイトは、デスクトップ版 web cowork でも開けるようにする。

```
スマホで作成 → site_data.json をエクスポート → デスクトップ版でインポート
                                               → フル機能で編集・カスタマイズ
```

これにより「体験版で始めて、本格版に移行」の導線が作れる。

---

## API エンドポイント（追加分）

### `POST /api/v1/sites/build`

サイトを生成してデプロイする。

**Headers:** `Authorization: Bearer {session_token}`

**Request:**
```json
{
  "maker_id": "awa-farm",
  "template": "natural-farm",
  "style": "natural",
  "color_theme": "earth",
  "data": {
    "basic": { "name": "阿波自然農園", "..." : "..." },
    "contact": { "..." : "..." },
    "items": [...]
  },
  "images": ["image_upload_id_1", "image_upload_id_2"]
}
```

**Response:**
```json
{
  "ok": true,
  "site_url": "https://awa-farm.aiseed-sites.pages.dev",
  "maker_id": "awa-farm",
  "build_id": "build_abc123",
  "pages": ["index.html", "products.html", "about.html"]
}
```

### `POST /api/v1/sites/images/upload`

画像をアップロードする（ビルド前に個別アップロード）。

**Headers:** `Authorization: Bearer {session_token}`

**Request:** `multipart/form-data`
- `file`: 画像ファイル
- `purpose`: `hero` / `gallery` / `item`

**Response:**
```json
{
  "ok": true,
  "image_id": "img_abc123",
  "url": "https://assets.aiseed.jp/uploads/awa-farm/img_abc123.webp",
  "width": 1600,
  "height": 1200
}
```

サーバー側で自動処理:
- WebP 変換
- リサイズ（max 1600px）
- EXIF 除去（プライバシー）

### `PUT /api/v1/sites/{maker_id}`

既存サイトを更新する。

**Headers:** `Authorization: Bearer {session_token}`

**Request:** `POST /api/v1/sites/build` と同じ形式

**Response:**
```json
{
  "ok": true,
  "site_url": "https://awa-farm.aiseed-sites.pages.dev",
  "build_id": "build_def456",
  "updated_pages": ["index.html", "products.html"]
}
```

### `GET /api/v1/sites/{maker_id}/data`

サイトのデータを取得する（編集画面のデータ復元用）。

**Response:** site_data.json の内容

### `DELETE /api/v1/sites/{maker_id}`

サイトを削除する。

### `GET /api/v1/templates`

利用可能なテンプレート一覧を取得。

**Response:**
```json
{
  "templates": [
    {
      "id": "natural-farm",
      "name": "農園・直売所",
      "icon": "🌿",
      "description": "自然農法・有機農業の農園サイト",
      "styles": [
        {"id": "natural", "name": "ナチュラル", "preview": "https://..."},
        {"id": "modern", "name": "モダン", "preview": "https://..."}
      ],
      "color_themes": [
        {"id": "earth", "name": "アースカラー"},
        {"id": "green", "name": "グリーン"}
      ],
      "fields": [
        {"key": "name", "label": "農園名", "required": true},
        {"key": "description", "label": "紹介文", "required": true},
        {"key": "region", "label": "地域", "required": true}
      ],
      "item_fields": [
        {"key": "name", "label": "商品名"},
        {"key": "price", "label": "価格"},
        {"key": "description", "label": "説明"}
      ]
    }
  ]
}
```

---

## Cloudflare Pages 管理

### aiseed 管理アカウントでの運用

体験版サイトは全て aiseed が管理する1つの Cloudflare アカウントにデプロイ。

```
aiseed の CF アカウント
├── awa-farm (Pages プロジェクト)
│   └── awa-farm.aiseed-sites.pages.dev
├── tanaka-design (Pages プロジェクト)
│   └── tanaka-design.aiseed-sites.pages.dev
└── ...
```

**注意:**
- CF Pages の無料プランには制限あり（プロジェクト数等）
- 有料プランへの移行やサブドメイン戦略を検討する必要あり

### 代替案: 1プロジェクト + パスベース

```
aiseed-sites (1つの Pages プロジェクト)
├── /awa-farm/index.html
├── /awa-farm/products.html
├── /tanaka-design/index.html
└── ...

URL: https://aiseed-sites.pages.dev/awa-farm/
```

プロジェクト数の制限を回避できるが、URL が長くなる。

### a.js 自動埋め込み

ビルド時に全ページの `</body>` 前に自動挿入:

```html
<script src="https://hub.aiseed.jp/a.js" data-site="awa-farm" defer></script>
```

hub 連携は体験版では強制（オプトアウト不可）。
デスクトップ版に移行すれば選択制になる。

### feed.json 自動生成

ビルド時に `output/feed.json` も生成:

```json
{
  "_aiseed": { "version": "1.0", "generator": "aiseed-hub-app" },
  "site": {
    "url": "https://awa-farm.aiseed-sites.pages.dev",
    "name": "阿波自然農園",
    "description": "自然農法で育てた野菜を直売しています"
  },
  "items": [
    {
      "type": "product",
      "name": "黒田五寸人参",
      "price": "¥400/袋",
      "url": "https://awa-farm.aiseed-sites.pages.dev/products.html"
    }
  ],
  "updated_at": "2026-03-23T10:00:00+09:00"
}
```

---

## スマホ版の画面構成（hub アプリ内）

### BottomNavigationBar への統合

```
既存:
[ホーム]  [発見]  [通知]  [設定]

体験版追加後:
[ホーム]  [発見]  [作る]  [通知]  [設定]
                   ↑
             サイトビルダー
```

### 「作る」タブの画面遷移

```
作るタブ
├── サイト未作成 → 「サイトを作る」CTA
├── サイト作成済み → ダッシュボード
│   ├── サイトプレビュー（サムネイル）
│   ├── 「編集する」ボタン
│   ├── 「QR コード」ボタン
│   ├── アクセス数サマリー
│   └── 「デスクトップ版で本格編集 →」導線
│
└── 編集画面
    ├── 基本情報
    ├── 写真管理
    ├── 商品 / メニュー / 記事
    ├── デザイン変更
    └── 「更新する」ボタン
```

---

## デスクトップ版への移行パス

体験版 → 本格版の導線を用意して、web cowork の利用を促進。

```
スマホ体験版で作成
│
│ 「もっと本格的に編集したい？」
│
▼
デスクトップ版 web cowork をダウンロード
│
│ site_data.json をインポート
│ （QR コード or URL 経由）
│
▼
デスクトップ版で編集
├── プラグイン追加（ブログ、ギャラリー等）
├── Claude AI でデザインカスタマイズ
├── SEO 設定
├── 独自ドメイン（自分の CF アカウント）
└── hub 連携をオプトイン/アウト
```

### エクスポート API

```
GET /api/v1/sites/{maker_id}/export
```

デスクトップ版でインポートできる形式（site_data.json + 画像 zip）をダウンロード。

---

## 既存仕様との関係まとめ

### 再利用するもの

| 既存仕様 | 体験版での使い方 |
|---|---|
| テンプレート JSON (`data_sections`) | 入力フォームの項目定義（簡略化して使用） |
| Jinja2 テンプレート (`_templates/*.j2`) | サーバー側でのサイト生成エンジン |
| hub API (`/api/v1/sites/sync`) | ビルド時に自動で hub にデータ同期 |
| a.js アクセス解析 | 全サイトに自動埋め込み |
| feed.json | サイトごとに自動生成 |
| QR コード API (`/api/v1/qr/{maker_id}`) | サイト公開後に QR 生成 |
| Maker / Follower モデル | そのまま使用 |
| Cloudflare Pages API | aiseed アカウントでデプロイ |

### 体験版で省略するもの

| デスクトップ版の機能 | 体験版での扱い |
|---|---|
| Claude Agent SDK 直接生成 | サーバー側 Jinja2 に置き換え |
| digiKam 連携 | スマホカメラ / フォトライブラリ |
| プラグインシステム | 固定機能のみ |
| SSH / FTP デプロイ | aiseed CF アカウントのみ |
| WordPress テーマ参照 | プリセットスタイルに置き換え |
| SEO 詳細設定 | 自動設定（基本的な OGP 等） |
| 静的ジェネレータモード切替 | 常に Jinja2 |
| MCP Server | 不要（サーバー側で直接処理） |

---

## 技術的な検討事項

### 画像ストレージ

- **Cloudflare R2**: S3 互換。Pages と同じアカウントで管理。エグレス無料
- **Pages 直接**: デプロイ時にアセットとして含める（シンプルだがビルド毎に再アップ）

推奨: R2 に画像を保存し、Pages からは相対パスで参照。

### サブドメイン vs パスベース

| 方式 | URL | メリット | デメリット |
|---|---|---|---|
| プロジェクト別 | `awa-farm.pages.dev` | きれい | CF 制限あり |
| 1プロジェクト+パス | `sites.aiseed.jp/awa-farm/` | 制限なし | URL が長い |
| ワイルドカードサブドメイン | `awa-farm.aiseed.jp` | きれい、制限なし | DNS + Workers 必要 |

推奨: ワイルドカードサブドメイン `{maker_id}.aiseed.jp`（将来的に独自ドメインへの移行も容易）

### ビルド時間

- Jinja2 テンプレート + 静的生成: **< 1秒**
- 画像アップロード: ユーザー操作時に事前アップロード済み
- CF Pages デプロイ: **5〜15秒**
- 合計: **ユーザー体感 10〜20秒**

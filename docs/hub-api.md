# aiseed hub 設計書

## コンセプト

aiseed hub は、aiseed web creator でホームページを作った人を **応援する** ためのプラットフォームです。

**作り手**が商品やチラシに QR コードを貼る → **お客さん**がスキャンして作り手をフォロー → 新着情報が届く。

物理的なモノからデジタルの関係を作り、個人で起業した人の集客を助けます。

### 3つの顔

```
                        aiseed hub
                            │
            ┌───────────────┼───────────────┐
            ▼               ▼               ▼
       作り手向け       フォロワー向け     公開ポータル
       (maker)          (follower)         (visitor)

    aiseed で作った     QR から来た人       誰でも見れる
    サイトを登録        Google/Apple で     地域の作り手
    QR コード生成       サインイン          一覧・検索
    フォロワー確認      フォロー・発見
    お知らせ配信        通知を受け取る
```

### 原則

- **QR コードが起点**: 物理的なモノ（商品、名刺、チラシ）から関係が始まる
- **登録は1タップ**: Google / Apple ID でサインイン。パスワード不要
- **作り手は無料**: aiseed でサイトを作れば hub に無料で掲載される
- **サイトへの集客**: 全ページにオリジナルサイトへのリンクを含む
- **オプトイン**: 作り手が明示的に同意した場合のみ hub に掲載

---

## QR コードからフォローまでの流れ

### アプリ未インストールの場合

```
物理世界                          デジタル世界
──────────                        ──────────
手作り野菜の袋
名刺 / チラシ
商品タグ / パッケージ
    │
    │ QR コードを貼る
    │ (aiseed アプリで生成)
    │
    ▼
[QR コード] ─── スキャン ───→  hub.aiseed.jp/m/{maker-id}?p={product}
                                  │
                              ブラウザで開く
                                  │
                          ┌───────▼───────────────┐
                          │  🌿 阿波自然農園       │
                          │                       │
                          │  📦 黒田五寸人参       │
                          │  在来種。甘みが強く... │
                          │                       │
                          │  🌐 サイトを見る →     │
                          │                       │
                          │ ┌──────────────────┐  │
                          │ │ 📱 アプリで開く    │  │
                          │ │ フォローして新着   │  │
                          │ │ 情報を受け取ろう   │  │
                          │ └──────────────────┘  │
                          │                       │
                          │  App Store / Google Play│
                          │  からダウンロード       │
                          └───────────────────────┘
```

簡易 Web ページ（サーバーサイドレンダリング）で作り手の情報を表示。
サイトへのリンクは Web ページからも辿れるので、アプリなしでも価値がある。

### アプリインストール済みの場合

```
[QR コード] ─── スキャン ───→  hub.aiseed.jp/m/{maker-id}?p={product}
                                  │
                              ディープリンク
                            (Universal Links /
                             App Links)
                                  │
                          ┌───────▼───────────────┐
                          │  aiseed hub アプリ      │
                          │                       │
                          │  🌿 阿波自然農園       │
                          │  📦 黒田五寸人参       │
                          │                       │
                          │  [★ フォローする]       │
                          └──────────┬────────────┘
                                     │
                              初回のみ認証
                                     │
                          ┌──────────▼────────────┐
                          │  サインイン             │
                          │                       │
                          │  [G] Google で続ける    │
                          │  [] Apple で続ける    │
                          │                       │
                          │  ※ パスワード不要      │
                          │  ※ メアド入力不要      │
                          └──────────┬────────────┘
                                     │
                              フォロー完了
                                     │
                          ┌──────────▼────────────┐
                          │  フォローしました！     │
                          │                       │
                          │  🌿 阿波自然農園の     │
                          │  新着情報をお届けします │
                          │                       │
                          │  📍 近くの作り手を探す  │
                          └───────────────────────┘

2回目以降:
    ログイン済み → ワンタップでフォロー
```

### ディープリンク設計

```
URL: https://hub.aiseed.jp/m/{maker_id}?p={product_id}

iOS:  Universal Links → apple-app-site-association
Android: App Links → assetlinks.json

アプリがない → 同じ URL でブラウザ用ランディングページを表示
アプリがある → アプリ内の作り手プロフィール画面に遷移
```

---

## ユーザーモデル

### 作り手 (Maker)

aiseed web creator でサイトを作った事業者・個人。

```json
{
  "maker_id": "awa-farm",
  "site_url": "https://awa-farm.pages.dev",
  "name": "阿波自然農園",
  "description": "自然農法で育てた野菜を直売しています",
  "avatar": "https://awa-farm.pages.dev/images/avatar.webp",
  "region": "徳島県名西郡",
  "category": "農業",
  "template_id": "natural-farm",
  "registered_at": "2026-03-01T00:00:00Z",
  "follower_count": 42,
  "products": [...],
  "feed": {...}
}
```

### フォロワー (Follower)

QR コードをスキャンして作り手をフォローした人。

```json
{
  "follower_id": "u_abc123",
  "auth_provider": "google",
  "display_name": "田中",
  "avatar_url": "https://...",
  "following": ["awa-farm", "tanaka-design"],
  "created_at": "2026-03-20T00:00:00Z"
}
```

**プライバシー:**
- フォロワーの個人情報（メールアドレス等）は作り手に公開しない
- 作り手が見れるのは「フォロワー数」と「匿名の表示名」のみ
- フォロワーはいつでもフォロー解除・アカウント削除可能

---

## 認証

### フォロワー認証（Google / Apple Sign-In）

QR からランディングページを開いたユーザーが「フォローする」をタップした時に認証。

```
POST /api/v1/auth/signin
```

```json
{
  "provider": "google",
  "id_token": "eyJhbGciOiJSUzI1NiIs..."
}
```

```json
{
  "ok": true,
  "user": {
    "follower_id": "u_abc123",
    "display_name": "田中",
    "is_new": true
  },
  "session_token": "ses_..."
}
```

- Google: Google Identity Services (One Tap) を使用
- Apple: Sign in with Apple JS を使用
- 初回サインインで自動的にアカウント作成（明示的な「登録」ステップなし）

### 作り手認証（サイトトークン）

aiseed web creator からのデータ同期に使用。hub 管理画面でサイトを登録するとトークンが発行される。

```
Authorization: Bearer {site_token}
```

---

## API エンドポイント

### 作り手向け

#### `POST /api/v1/sites/sync`

デプロイ時にサイトデータを同期する。

**Request:**
```json
{
  "_aiseed": {
    "version": "1.0",
    "generated": "2026-04-01T10:00:00+09:00",
    "generator": "aiseed-web-creator"
  },
  "site": {
    "url": "https://awa-farm.pages.dev",
    "name": "阿波自然農園",
    "description": "自然農法で育てた野菜を直売しています",
    "region": "徳島県名西郡",
    "category": "農業",
    "language": "ja"
  },
  "products": [
    {
      "id": "kurodaninjin",
      "name": "黒田五寸人参",
      "description": "在来種。甘みが強く、丸かじりがおすすめ",
      "price": "¥400/袋",
      "season": "6月〜9月",
      "thumbnail": "https://awa-farm.pages.dev/images/ninjin.webp"
    }
  ],
  "events": [...],
  "blog": [...],
  "business": {
    "name": "阿波自然農園",
    "address": "徳島県名西郡神山町...",
    "hours": "9:00〜17:00"
  }
}
```

**Response:**
```json
{
  "ok": true,
  "maker_id": "awa-farm",
  "synced": { "products": 5, "events": 3, "blog": 2 },
  "qr_codes": {
    "profile": "https://hub.aiseed.jp/api/v1/qr/awa-farm",
    "products": {
      "kurodaninjin": "https://hub.aiseed.jp/api/v1/qr/awa-farm?p=kurodaninjin"
    }
  }
}
```

#### `GET /api/v1/makers/{maker_id}/followers`

フォロワー統計を取得（個人情報は含まない）。

```json
{
  "total": 42,
  "recent_7d": 5,
  "recent_30d": 18
}
```

#### `POST /api/v1/makers/{maker_id}/notify`

フォロワーにお知らせを送る（プッシュ通知 / hub 上の通知）。

```json
{
  "title": "春野菜セットの販売を始めました",
  "body": "トマト、きゅうり、ナスの詰め合わせ。今週末まで送料無料。",
  "url": "https://awa-farm.pages.dev/buy.html",
  "thumbnail": "https://awa-farm.pages.dev/images/spring-set.webp"
}
```

#### `GET /api/v1/qr/{maker_id}`

QR コード画像を生成して返す。

**Parameters:**

| パラメータ | 型 | 説明 |
|---|---|---|
| `p` | string | 商品ID（任意。指定すると商品ページに飛ぶ QR を生成） |
| `size` | int | 画像サイズ px（デフォルト: 512） |
| `format` | string | `png` / `svg`（デフォルト: png） |

**Response:** QR コード画像（image/png or image/svg+xml）

QR コードの中身: `https://hub.aiseed.jp/m/{maker_id}?p={product_id}`

### フォロワー向け

#### `POST /api/v1/follow/{maker_id}`

作り手をフォローする。

**Headers:** `Authorization: Bearer {session_token}`

```json
{
  "ok": true,
  "following": ["awa-farm"]
}
```

#### `DELETE /api/v1/follow/{maker_id}`

フォロー解除。

#### `GET /api/v1/feed`

フォロー中の作り手の新着情報を取得。

**Headers:** `Authorization: Bearer {session_token}`

**Parameters:**

| パラメータ | 型 | 説明 |
|---|---|---|
| `limit` | int | 取得件数（デフォルト: 20） |
| `before` | datetime | カーソルページネーション |

```json
{
  "items": [
    {
      "type": "blog",
      "maker": { "id": "awa-farm", "name": "阿波自然農園", "avatar": "..." },
      "title": "春野菜の植え付けが始まりました",
      "excerpt": "今年も春野菜のシーズンが到来しました。",
      "url": "https://awa-farm.pages.dev/blog/spring-planting.html",
      "thumbnail": "...",
      "published_at": "2026-03-20T10:00:00Z"
    },
    {
      "type": "event",
      "maker": { "id": "awa-farm", "name": "阿波自然農園", "avatar": "..." },
      "title": "いちご狩り体験",
      "date": "2026-04-05",
      "location": "第2農園ハウス",
      "url": "https://awa-farm.pages.dev/events/strawberry-picking.html"
    },
    {
      "type": "notify",
      "maker": { "id": "tanaka-design", "name": "田中デザイン事務所", "avatar": "..." },
      "title": "ポートフォリオを更新しました",
      "body": "新しい制作実績を3件追加しました。",
      "url": "https://tanaka-design.pages.dev/works.html",
      "published_at": "2026-03-19T14:00:00Z"
    }
  ]
}
```

#### `GET /api/v1/discover`

近くの作り手や新着の作り手を発見する。

**Parameters:**

| パラメータ | 型 | 説明 |
|---|---|---|
| `region` | string | 地域（都道府県 or 市区町村） |
| `category` | string | 業種（農業, デザイン, 飲食 等） |
| `sort` | string | `recent` / `popular`（デフォルト: recent） |
| `limit` | int | 取得件数 |

### 公開（認証不要）

#### `GET /api/v1/makers`

登録作り手の一覧（公開ポータル用）。

#### `GET /api/v1/makers/{maker_id}`

作り手の公開プロフィール。ランディングページの表示に使用。

```json
{
  "maker_id": "awa-farm",
  "name": "阿波自然農園",
  "description": "自然農法で育てた野菜を直売しています",
  "avatar": "...",
  "site_url": "https://awa-farm.pages.dev",
  "region": "徳島県名西郡",
  "category": "農業",
  "follower_count": 42,
  "products": [
    {
      "id": "kurodaninjin",
      "name": "黒田五寸人参",
      "description": "在来種。甘みが強く、丸かじりがおすすめ",
      "thumbnail": "..."
    }
  ],
  "recent_posts": [...]
}
```

#### `GET /api/v1/makers/{maker_id}/products/{product_id}`

商品情報（QR の ?p= パラメータ用）。

#### `GET /api/v1/ping`

接続テスト。

---

## 画面構成

### Flutter アプリの画面

```
┌─ BottomNavigationBar ────────────────┐
│                                       │
│  [ホーム]  [発見]  [QR]  [通知]  [設定] │
│                                       │
└───────────────────────────────────────┘

ホーム（フィード）:
  フォロー中の作り手の新着情報
  ブログ更新、イベント、お知らせ

発見:
  地域・業種で作り手を検索
  おすすめの作り手
  近くの作り手（位置情報）

QR スキャン:
  アプリ内カメラで QR を読む
  → 作り手プロフィール画面に遷移

通知:
  フォロー中の作り手からの通知一覧

設定:
  アカウント情報
  通知設定
  フォロー管理
```

### 作り手プロフィール画面（アプリ内）

```
┌─────────────────────────┐
│  ← 戻る                  │
│                          │
│  ┌────────────────────┐  │
│  │ 🌿                  │  │
│  │ 阿波自然農園         │  │
│  │ 徳島県名西郡         │  │
│  │                    │  │
│  │ 自然農法で育てた     │  │
│  │ 野菜を直売しています  │  │
│  └────────────────────┘  │
│                          │
│  [★ フォローする]         │
│                          │
│  ── 商品 ──              │
│  📦 黒田五寸人参         │
│  📦 有機トマト           │
│  📦 自然農ナス           │
│                          │
│  ── 最近の投稿 ──        │
│  📝 春野菜の植え付け...  │
│  📅 いちご狩り体験       │
│                          │
│  🌐 サイトを見る →       │
└─────────────────────────┘
```

### Web ランディングページ: `/m/{maker_id}`（サーバーサイド）

アプリ未インストール時にブラウザで表示。
サーバーサイドで HTML を生成する軽量ページ。

```
┌─────────────────────────┐
│  [aiseed hub]             │
│                          │
│  🌿 阿波自然農園          │
│  自然農法で育てた         │
│  野菜を直売しています     │
│                          │
│  📦 黒田五寸人参         │
│  在来種。甘みが強く...   │
│                          │
│  🌐 サイトを見る →       │
│                          │
│  ┌────────────────────┐  │
│  │ 📱 アプリで開く      │  │
│  │ フォローして新着     │  │
│  │ 情報を受け取ろう     │  │
│  └────────────────────┘  │
│                          │
│  [App Store] [Google Play]│
└─────────────────────────┘
```

OGP メタタグも出力し、SNS シェア時にリッチプレビューを表示。

---

## aiseed web creator との連携

### QR コード生成（web_creator.py 側）

データタブの各商品に「QR コード」ボタンを追加:

1. 商品の `id`（スラッグ）を使って URL を組み立て
2. QR コード画像を生成（qrcode ライブラリ）
3. PNG ダウンロード or 印刷用 PDF 出力

```
URL: https://hub.aiseed.jp/m/{maker_id}?p={product_id}
```

### デプロイ時の同期（オプトイン）

デプロイタブに「aiseed hub に掲載する」チェックボックスを追加:

1. チェックが入っている場合、デプロイ完了後に `POST /api/v1/sites/sync` を呼ぶ
2. site_data.json から必要なデータを抽出して送信
3. 初回は hub 管理画面でサイト登録 → サイトトークン取得

---

## 技術スタック

### モバイルアプリ（Flutter）

| レイヤー | 技術 | 説明 |
|---|---|---|
| フレームワーク | Flutter (Dart) | iOS / Android 両対応。単一コードベース |
| 状態管理 | Riverpod | シンプルで型安全。テストしやすい |
| 認証 | google_sign_in + sign_in_with_apple | Google / Apple ネイティブサインイン |
| HTTP | dio | API クライアント。インターセプター対応 |
| プッシュ通知 | firebase_messaging (FCM) | iOS / Android 両対応のプッシュ通知 |
| ディープリンク | app_links + uni_links | Universal Links / App Links 対応 |
| ローカルDB | drift (SQLite) | オフラインキャッシュ、フィードの先読み |
| QR 読み取り | mobile_scanner | アプリ内 QR スキャン |

### サーバー（Linux）

| レイヤー | 技術 | 説明 |
|---|---|---|
| 言語 | Dart (dart_frog or shelf) or Python (FastAPI) | Dart ならクライアントと型定義を共有可能 |
| データベース | PostgreSQL | 作り手・フォロワー・商品・フィードの格納 |
| 認証検証 | Google/Apple の ID トークンをサーバーで検証 | JWT 検証ライブラリを使用 |
| ランディングページ | サーバーサイド HTML 生成 | アプリ未インストール時の QR 遷移先 |
| QR コード生成 | qr (Dart) or qrcode (Python) | API で QR 画像を動的生成 |
| リバースプロキシ | nginx or Caddy | HTTPS 終端、静的ファイル配信 |
| プロセス管理 | systemd | サーバープロセスの永続化 |
| OS | Ubuntu LTS or Debian | 安定した Linux サーバー |

### aiseed web creator（既存 Python アプリ）

| 機能 | 技術 | 説明 |
|---|---|---|
| QR コード生成 | qrcode (Python) | 商品・プロフィール用 QR をアプリ内で生成 |
| hub 同期 | requests | デプロイ時に API を呼んでデータ送信 |

### リポジトリ構成（案）

```
aiseed-hub/
├── app/                    # Flutter モバイルアプリ
│   ├── lib/
│   │   ├── models/         # データモデル（Maker, Follower, Product 等）
│   │   ├── services/       # API クライアント、認証サービス
│   │   ├── screens/        # 画面（フィード、発見、プロフィール等）
│   │   ├── widgets/        # 共通ウィジェット
│   │   └── main.dart
│   ├── android/
│   ├── ios/
│   └── pubspec.yaml
│
├── server/                 # Linux サーバー API
│   ├── routes/             # API エンドポイント
│   ├── models/             # DB モデル
│   ├── services/           # ビジネスロジック
│   ├── templates/          # ランディングページ HTML テンプレート
│   └── main.dart (or main.py)
│
├── shared/                 # クライアント・サーバー共通の型定義（Dart の場合）
│   └── lib/
│       └── models/
│
└── deploy/                 # デプロイ設定
    ├── nginx.conf
    └── aiseed-hub.service  # systemd ユニットファイル
```

---

## 料金体系（案）

### 作り手向け

| プラン | 月額 | 内容 |
|---|---|---|
| **無料** | ¥0 | hub 掲載、QR コード生成、フォロワー管理、月5回までお知らせ配信 |
| **プロ** | ¥2,000 | 無料枠 + 無制限お知らせ配信 + アクセス解析 + おすすめ枠掲載 |

### フォロワー向け

完全無料。

### データ API（連携パートナー向け）

自治体・観光協会・地域メディア等が、集約データをシステム連携する場合。

| プラン | 月額 | API 呼び出し | 対象 |
|---|---|---|---|
| コミュニティ | 無料 | 1,000回/月 | 個人ブログ・小規模メディア |
| スタンダード | ¥5,000 | 50,000回/月 | 自治体・観光協会 |
| エンタープライズ | 要相談 | 無制限 | 大規模ポータル |

---

## feed.json 仕様

ビルド時に `output/feed.json` として自動生成されるファイル。
サイト単体でも第三者が直接取得できる公開フィードとして機能する。

```
https://awa-farm.pages.dev/feed.json
```

hub はこのフィードを定期取得することでも同期可能（pull 型）。
`POST /api/v1/sites/sync` は push 型の同期。

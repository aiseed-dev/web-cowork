# aiseed ハブ API 仕様

## 概要

aiseed ハブは、aiseed web creator で作成されたサイトの構造化データを集約し、
連携パートナー（自治体ポータル、観光協会、地域メディア等）にAPIとして提供するサービスです。

### データフロー

```
農家・事業者                    aiseed ハブ                     連携パートナー
┌──────────┐    同意の上で     ┌──────────────┐    API利用     ┌──────────────┐
│aiseed web │───デプロイ時に──→│ データ集約    │───（課金）──→│ 自治体ポータル│
│ creator   │    feed.json     │ + 検索API    │              │ 観光サイト    │
│           │    POST          │              │              │ デジタルサイネージ│
└──────────┘                  └──────────────┘              │ 地域メディア  │
                                                            └──────────────┘
```

### 原則

- **オプトイン**: サイトオーナーが明示的に同意した場合のみデータを共有
- **いつでも停止可能**: チェックを外すだけで共有を即座に停止
- **個人情報なし**: パスワード・APIトークン・メールアドレス等は一切含まない
- **サイトへの集客**: 全データにはオリジナルサイトへのURLが含まれる

---

## 認証

### サイトトークン（サイトオーナー用）

ハブ管理画面でサイトを登録するとサイトトークンが発行されます。

```
Authorization: Bearer {site_token}
```

### APIキー（連携パートナー用）

連携パートナーには別途APIキーを発行します（課金対象）。

```
X-API-Key: {api_key}
```

---

## エンドポイント（サイトオーナー向け）

### `POST /api/v1/sites/sync`

デプロイ時にサイトデータを同期します。

**Request:**
```json
{
  "_aiseed": {
    "version": "1.0",
    "generated": "2026-04-01T10:00:00+09:00",
    "generator": "aiseed-web-creator"
  },
  "site": {
    "url": "https://example-farm.com",
    "name": "山田農園",
    "description": "有機野菜の生産・直売",
    "language": "ja"
  },
  "pages": [
    {
      "url": "https://example-farm.com/",
      "title": "トップページ",
      "description": "メインページ"
    }
  ],
  "events": [
    {
      "title": "いちご狩り体験",
      "slug": "strawberry-picking",
      "url": "https://example-farm.com/events/strawberry-picking.html",
      "date": "2026-04-05",
      "date_end": "",
      "time_start": "10:00",
      "time_end": "15:00",
      "category": "体験",
      "location": "第2農園ハウス",
      "location_url": "https://maps.google.com/...",
      "description": "甘くて大粒のいちごを好きなだけ収穫できます。",
      "capacity": "20名",
      "price": "大人1,500円 / 子供800円",
      "booking_url": "https://forms.google.com/...",
      "status": "公開",
      "thumbnail": "https://example-farm.com/images/strawberry.webp"
    }
  ],
  "blog": [
    {
      "title": "春野菜の植え付けが始まりました",
      "slug": "spring-planting",
      "url": "https://example-farm.com/blog/spring-planting.html",
      "date": "2026-03-20",
      "category": "農園日記",
      "tags": "春野菜, トマト, きゅうり",
      "excerpt": "今年も春野菜のシーズンが到来しました。",
      "thumbnail": "https://example-farm.com/images/planting.webp"
    }
  ],
  "business": {
    "name": "山田農園",
    "address": "徳島県名西郡神山町...",
    "phone": "088-XXX-XXXX",
    "hours": "9:00〜17:00"
  }
}
```

**Response:**
```json
{
  "ok": true,
  "site_id": "abc123",
  "synced": {
    "events": 3,
    "blog": 5,
    "pages": 4
  },
  "message": "同期完了"
}
```

### `GET /api/v1/ping`

接続テスト用。

**Response:**
```json
{
  "ok": true,
  "server": "aiseed-hub",
  "version": "1.0"
}
```

### `DELETE /api/v1/sites/data`

全共有データを削除（共有停止時）。

**Response:**
```json
{
  "ok": true,
  "message": "全データを削除しました"
}
```

---

## エンドポイント（連携パートナー向け — 課金対象）

### `GET /api/v1/events`

地域のイベントを検索・取得。

**Parameters:**
| パラメータ | 型 | 説明 |
|-----------|-----|------|
| `region` | string | 地域（都道府県 or 市区町村） |
| `category` | string | カテゴリ（体験, 直売, ワークショップ等） |
| `from` | date | 開始日（YYYY-MM-DD） |
| `to` | date | 終了日 |
| `limit` | int | 取得件数（デフォルト: 20, 最大: 100） |
| `offset` | int | オフセット |

**Response:**
```json
{
  "total": 42,
  "events": [
    {
      "title": "いちご狩り体験",
      "date": "2026-04-05",
      "time_start": "10:00",
      "time_end": "15:00",
      "category": "体験",
      "location": "第2農園ハウス",
      "price": "大人1,500円 / 子供800円",
      "url": "https://example-farm.com/events/strawberry-picking.html",
      "site_name": "山田農園",
      "site_url": "https://example-farm.com",
      "thumbnail": "https://example-farm.com/images/strawberry.webp"
    }
  ]
}
```

### `GET /api/v1/blogs`

地域のブログ記事（新着情報）を検索・取得。

**Parameters:**
| パラメータ | 型 | 説明 |
|-----------|-----|------|
| `region` | string | 地域 |
| `category` | string | カテゴリ |
| `from` | date | 開始日 |
| `limit` | int | 取得件数 |

### `GET /api/v1/sites`

登録サイト一覧（公開サイトのみ）。

**Parameters:**
| パラメータ | 型 | 説明 |
|-----------|-----|------|
| `region` | string | 地域 |
| `type` | string | 業種（農業, 飲食, 宿泊等） |

### `GET /api/v1/sitemap`

集約サイトマップ（全登録サイトのページをまとめたもの）。
Google などの検索エンジンにまとめて送信可能。

**Format:** XML (sitemaps.org 準拠)

### `GET /api/v1/feed/ical`

地域のイベントを iCalendar 形式で出力。
Google Calendar / Apple Calendar から直接購読可能。

**Parameters:**
| パラメータ | 型 | 説明 |
|-----------|-----|------|
| `region` | string | 地域 |
| `category` | string | カテゴリ |

**Format:** text/calendar (RFC 5545)

---

## 料金体系（案）

### 事業者向け（サイトオーナー）

aiseed でサイトを作った事業者が、aiseed アプリ上でどう紹介されるかのプラン。

| プラン | 月額 | 紹介内容 |
|--------|------|---------|
| **無料（デフォルト）** | ¥0 | イベント名・日時・場所・リンクが一覧に掲載。ブログ新着情報。基本的なサイト紹介。 |
| **おすすめ掲載** | ¥500 | 写真付きで大きく表示。地域のおすすめ枠に掲載。 |
| **プロモーション** | ¥2,000 | おすすめ掲載 + クーポン配信 + 新着イベントのプッシュ通知。 |
| **プレミアム** | ¥5,000 | プロモーション + トップページ特集枠 + アクセス解析レポート。 |

aiseed でサイトを作れば自動で紹介される。もっと目立たせたいときだけ有料プランを選べる。

### データAPI利用（連携パートナー向け）

自治体・観光協会・地域メディア等が、集約データをシステム連携する場合。

| プラン | 月額 | API呼び出し | 対象 |
|--------|------|------------|------|
| コミュニティ | 無料 | 1,000回/月 | 個人ブログ・小規模メディア |
| スタンダード | ¥5,000 | 50,000回/月 | 自治体・観光協会 |
| プロフェッショナル | ¥20,000 | 500,000回/月 | 大規模ポータル・サイネージ |
| エンタープライズ | 要相談 | 無制限 | 全国規模のサービス |

---

## feed.json 仕様

ビルド時に `output/feed.json` として自動生成されるファイルです。
サイト単体でも第三者が直接取得できる公開フィードとして機能します。

```
https://example-farm.com/feed.json
```

これにより、ハブを経由せずとも、サイト単体でAPI的なデータ提供が可能です。
（ハブは複数サイトの集約・検索・フィルタリング機能を提供）

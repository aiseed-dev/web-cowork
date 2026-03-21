# テンプレート仕様書

テンプレートJSON は aiseed web creator の中核です。1つのJSONファイルが、UI のフォーム構成・Claude への指示・デザイン設定のすべてを定義します。

> **注意:** ブログやフォトギャラリーなどのテンプレート横断機能は、テンプレートではなく**プラグイン**として提供されます。詳細は [plugin-spec.md](plugin-spec.md) を参照してください。

## ファイル配置

### アプリ内（テンプレート一覧用）

```
templates/
├── natural-farm.json     # 🌿 自然農法の農家
├── corporate.json        # 🏢 企業ホームページ
├── mirai-climbing.json   # 🧗 クライミンググループ
└── your-template.json    # 自由に追加可能
```

アプリ起動時に `templates/` 内の全 `.json` ファイルを自動検出します。

### プロジェクト内（カスタマイズ用）

```
projects/{プロジェクト名}/
├── template.json         # テンプレートのコピー（編集可能）
├── site_data.json        # ユーザーデータ
└── output/               # 生成されたサイト
```

新規プロジェクト作成時にテンプレートが `template.json` として自動コピーされます。
プロジェクトごとに独立しているため、フォーム構成やプロンプトを自由にカスタマイズできます。
テンプレートを配布・販売する場合は、この `template.json` を共有するだけで利用可能です。

## JSON スキーマ

### トップレベル構造

```json
{
  "template_name": "string（必須）",
  "template_id": "string（必須・英数字ケバブケース）",
  "icon": "string（必須・絵文字1文字）",
  "theme": { ... },
  "system_prompt_context": "string（必須）",
  "data_sections": [ ... ],
  "site_styles": [ "string", ... ],
  "color_themes": [ "string", ... ],
  "default_pages": [ ... ],
  "default_data": { ... }
}
```

| フィールド | 型 | 必須 | 説明 |
|------------|-----|------|------|
| `template_name` | string | ✅ | 表示名（日本語可） |
| `template_id` | string | ✅ | 内部ID（英数字・ハイフン） |
| `icon` | string | ✅ | テンプレート選択画面の絵文字 |
| `theme` | object | ✅ | UIカラー定義 |
| `system_prompt_context` | string | ✅ | Claude へのドメイン特化指示 |
| `data_sections` | array | ✅ | フォーム定義 |
| `site_styles` | array | ✅ | デザインスタイルの選択肢 |
| `color_themes` | array | ✅ | カラーテーマの選択肢 |
| `default_pages` | array | ✅ | デフォルトのページ構成 |
| `default_data` | object | ✅ | データの初期値 |

### theme オブジェクト

GUI のカラースキームを定義します。テンプレートに合った配色にすることで、入力時の雰囲気を演出します。

```json
{
  "theme": {
    "dark": "#1c1f16",     // 背景色（最も暗い）
    "mid": "#2a2e22",      // ヘッダー・中間色
    "accent": "#8b6e3b",   // アクセントカラー（ボタン・リンク）
    "green": "#5a7c3a",    // 成功・確認色
    "text": "#e5e2d8",     // メインテキスト色
    "text2": "#a09b8e",    // サブテキスト色（ヒント等）
    "surface": "#252920",  // カード・入力欄の背景
    "border": "#3a3d32"    // ボーダー色
  }
}
```

全8色を指定する必要があります。ダークテーマ前提の配色です。

### system_prompt_context

Claude Agent SDK に渡すシステムプロンプトの「テンプレート固有」部分です。以下を含めることを推奨:

1. **役割定義** — 「あなたは○○の制作専門デザイナーです」
2. **デザイン指示** — フォント、カラーパレット、レイアウトの方針
3. **画像指示** — digiKam 連携の説明（画像は `output/images/` に WebP で配置される）
4. **トーン** — 文章のトーン＆マナー

> **プラグインとの使い分け:** テンプレート固有のセクション（野菜一覧、メニュー等）は `data_sections` に定義し、テンプレート横断の機能（ブログ、ギャラリー等）はプラグインとして `plugins/` に配置します。

```json
{
  "system_prompt_context": "あなたはカフェのHP制作デザイナーです。\n\n## デザイン\nGoogle Fonts: 'Playfair Display'（見出し）、'Noto Sans JP'（本文）\nカラー: ブラウン、クリーム、深緑\n\n## 画像\n画像は digiKam で管理されており、images/ ディレクトリに WebP 形式で配置されています。\n画像が指定されていないセクションは、テキストのみで魅力的にレイアウトしてください。\n\n## トーン\n温かく、くつろげる雰囲気。メニューは美味しそうに。"
}
```

### data_sections 配列

フォームUIを動的に生成するための定義です。2つのタイプがあります。

#### type: "fields" — 固定フィールド群

固定数のフィールドをフォームとして表示します。

```json
{
  "id": "basic",
  "title": "基本情報",
  "type": "fields",
  "fields": [
    {
      "key": "name",
      "label": "店名",
      "hint": "例: CAFE aiseed",
      "default": "",
      "multiline": false
    },
    {
      "key": "style",
      "label": "ジャンル",
      "choices": ["カフェ", "喫茶店", "コーヒースタンド"]
    },
    {
      "key": "organic",
      "label": "オーガニック認証",
      "type": "checkbox",
      "default": false
    }
  ]
}
```

#### type: "list" — リスト型（追加/編集/削除）

可変数のアイテムをリストで管理します。追加・編集・削除のダイアログが自動生成されます。

```json
{
  "id": "menu",
  "title": "メニュー",
  "type": "list",
  "item_label_key": "name",
  "item_subtitle_template": "{category} / {price}",
  "fields": [
    {"key": "name", "label": "メニュー名"},
    {"key": "category", "label": "カテゴリ", "choices": ["ドリンク", "フード", "デザート"]},
    {"key": "price", "label": "価格", "hint": "例: ¥500"},
    {"key": "description", "label": "説明", "multiline": true}
  ]
}
```

| フィールド | 説明 |
|------------|------|
| `item_label_key` | リスト表示時のタイトルに使うフィールドのkey |
| `item_subtitle_template` | サブタイトルのフォーマット（`{key}` で値を埋め込み） |

### フィールド定義

各フィールドで使用可能なプロパティ:

| プロパティ | 型 | 説明 |
|------------|-----|------|
| `key` | string | データの保存キー（必須） |
| `label` | string | 表示ラベル（必須） |
| `hint` | string | プレースホルダーテキスト |
| `default` | any | 初期値 |
| `multiline` | boolean | 複数行テキスト |
| `type` | string | 特殊ウィジェット指定 |
| `choices` | array | ドロップダウン選択肢 |

#### type の種類

| type | ウィジェット | 説明 |
|------|-------------|------|
| _(未指定)_ | TextField | 通常テキスト入力 |
| `checkbox` | Checkbox | オン/オフ切り替え |
| `date` | TextField + DatePicker | 日付選択（YYYY-MM-DD） |
| `datetime` | TextField + DatePicker | 日付時刻（YYYY-MM-DD HH:MM） |
| `markdown` | TextField(大) + プレビュー | マークダウンエディタ |
| `image` | ファイル選択 + プレビュー | 画像アップロード（`output/images/` に保存） |

`image` タイプでは `"multiple": true` を指定すると複数画像を選択できます。

`choices` を指定すると `type` に関わらず Dropdown になります。

### default_pages 配列

初期状態のページ構成を定義します。ユーザーは自由に追加・削除できます。

```json
{
  "default_pages": [
    {
      "filename": "index.html",
      "title": "トップページ",
      "description": "ヒーロー画像、紹介、最新情報"
    },
    {
      "filename": "menu.html",
      "title": "メニュー",
      "description": "ドリンク・フード・デザートの一覧"
    },
    {
      "filename": "contact.html",
      "title": "お問い合わせ",
      "description": "地図、営業時間、メールフォーム"
    }
  ]
}
```

### default_data オブジェクト

`data_sections` の各セクションIDに対応する初期値です。

```json
{
  "default_data": {
    "basic": {"name": "", "style": "カフェ", "organic": false},
    "menu": [],
    "contact": {"email": "", "instagram": ""}
  }
}
```

- `type: "fields"` のセクション → オブジェクト `{}`
- `type: "list"` のセクション → 配列 `[]`

## テンプレート作成チェックリスト

新しいテンプレートを作る際の確認事項:

- [ ] `template_id` はユニークで英数字ケバブケース
- [ ] `icon` は絵文字1文字
- [ ] `theme` の8色が全て指定されている
- [ ] `system_prompt_context` にデザイン指示・画像キーワード・トーンが含まれている
- [ ] `data_sections` の各セクションに対応する `default_data` がある
- [ ] `default_pages` に最低限 `index.html` が含まれている
- [ ] `site_styles` と `color_themes` にそれぞれ2つ以上の選択肢がある
- [ ] 既存テンプレートと `template_id` が重複していない

## 完全なテンプレート例

最小限のテンプレート例:

```json
{
  "template_name": "カフェ",
  "template_id": "cafe",
  "icon": "☕",
  "theme": {
    "dark": "#1a1612",
    "mid": "#2a241e",
    "accent": "#8b5e3c",
    "green": "#5a7c3a",
    "text": "#e8e2d8",
    "text2": "#a09585",
    "surface": "#221e18",
    "border": "#3a342e"
  },
  "system_prompt_context": "あなたはカフェのHP制作デザイナーです。\n温かみのあるデザインで、コーヒーの香りが伝わるような雰囲気を。\nGoogle Fonts: 'Playfair Display'(見出し), 'Noto Sans JP'(本文)\n画像は digiKam から選択され images/ に WebP で配置されます。",
  "data_sections": [
    {
      "id": "basic",
      "title": "店舗情報",
      "type": "fields",
      "fields": [
        {"key": "name", "label": "店名"},
        {"key": "address", "label": "住所"},
        {"key": "hours", "label": "営業時間"},
        {"key": "description", "label": "お店の紹介", "multiline": true}
      ]
    },
    {
      "id": "menu",
      "title": "メニュー",
      "type": "list",
      "item_label_key": "name",
      "item_subtitle_template": "{category} / {price}",
      "fields": [
        {"key": "name", "label": "メニュー名"},
        {"key": "category", "label": "カテゴリ", "choices": ["ドリンク", "フード", "デザート"]},
        {"key": "price", "label": "価格"},
        {"key": "description", "label": "説明", "multiline": true}
      ]
    }
  ],
  "site_styles": ["温かみ・ナチュラル", "モダン・ミニマル", "レトロ・喫茶店風"],
  "color_themes": ["コーヒーブラウン", "クリーム＆グリーン", "モノトーン"],
  "default_pages": [
    {"filename": "index.html", "title": "トップページ", "description": "ヒーロー、紹介、お知らせ"},
    {"filename": "menu.html", "title": "メニュー", "description": "全メニュー一覧"},
    {"filename": "access.html", "title": "アクセス", "description": "地図、営業時間"},
    {"filename": "contact.html", "title": "お問い合わせ", "description": "メールフォーム"}
  ],
  "default_data": {
    "basic": {"name": "", "address": "", "hours": "", "description": ""},
    "menu": []
  }
}
```

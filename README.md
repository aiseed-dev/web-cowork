# aiseed web creator 🌐

テンプレート駆動型ホームページ生成ツール。
農園、クライミンググループ、その他あらゆるサイトに1つのアプリで対応。

**必要なもの: Python + Claude Pro/Max のみ。** Node.js 不要。

## セットアップ

```bash
pip install -r requirements.txt
claude login   # 初回のみ
```

## 使い方

```bash
python aiseed_creator.py
```

1. テンプレートを選択（🌿 自然農法 / 🧗 Mirai Climbing / ...）
2. プロジェクト名を入力
3. データタブでフォーム入力（テンプレートに応じて動的生成）
4. ビルドタブで生成ボタン → Claude が複数ページサイトを自律生成
5. デプロイタブで Cloudflare Pages にワンクリック公開

## アーキテクチャ

```
aiseed_creator/
├── aiseed_creator.py         # 統合アプリ（テンプレート駆動）
├── templates/                # テンプレートJSON
│   ├── natural-farm.json     # 🌿 自然農法の農家
│   ├── mirai-climbing.json   # 🧗 クライミンググループ
│   └── (your-template.json)  # 自由に追加可能
├── projects/                 # プロジェクトデータ（自動生成）
│   ├── my-farm/
│   │   ├── site_data.json
│   │   ├── config.json
│   │   └── output/           # 生成された複数ページサイト
│   └── my-climbing-club/
│       └── ...
└── requirements.txt
```

## テンプレートの仕組み

テンプレートJSON 1ファイルが以下を定義:

- **テーマカラー** — UIの配色がテンプレートに合わせて変化
- **データセクション** — フォームフィールドが自動生成（テキスト/ドロップダウン/チェックボックス/リスト）
- **システムプロンプト** — Claude へのドメイン特化指示（デザイン方針、トーン、画像キーワード）
- **デフォルトページ構成** — 自由にカスタマイズ可能
- **デフォルトデータ** — 初期値

## 自分のテンプレートを作る

`templates/` に JSON ファイルを追加するだけ。アプリを再起動すれば選択画面に表示されます。

```json
{
  "template_name": "カフェ",
  "template_id": "cafe",
  "icon": "☕",
  "theme": { "accent": "#8b5e3c", ... },
  "system_prompt_context": "あなたはカフェのHP制作デザイナーです。...",
  "data_sections": [ ... ],
  "default_pages": [ ... ]
}
```

既存テンプレート（natural-farm.json）をコピーして編集するのが最も簡単です。

## ダウンロード（バイナリ）

[GitHub Releases](../../releases) から各OS用バイナリを配布。
Python 不要、解凍して実行するだけ。

## WordPressテーマ参照（WordPress不要）

WordPress.org に公開されている数千のプロ品質テーマを、デザインの参考として使えます。

1. データタブの「デザイン参照（WordPressテーマ）」で検索（例: "farm", "restaurant"）
2. スクリーンショットを見てテーマを選択
3. 生成ボタンを押すと、Claude がそのテーマのデザイン（レイアウト、配色、雰囲気）を参考にサイトを生成

**WordPress自体は一切使いません。** テーマのスクリーンショットと説明をClaudeに渡し、そのデザインの方向性を参考にした pure HTML/CSS を生成します。WordPressのテーマエコシステムをデザインライブラリとして活用し、WordPress自体は使わない。

## SaaS との比較

| | お名前.com AIホームページパック | aiseed web creator |
|---|---|---|
| 月額 | 2,596円 | 0円 |
| ページ数 | WordPress依存 | 自由にカスタマイズ |
| 技術 | PHP + MySQL + WordPress | pure HTML/CSS/JS |
| ホスティング | お名前.comサーバー | Cloudflare Pages（無料CDN） |
| ロックイン | サーバー依存 | HTMLファイルが手元に残る |
| テンプレート | WordPress テーマ | JSONテンプレート（自作可能）+ WPテーマ参照 |
| AI | 独自AI（限定的） | Claude Sonnet（最新モデル直接） |

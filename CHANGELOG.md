# Changelog

## v0.2.0 — 2025-xx-xx

プラグインアーキテクチャ導入。テンプレートとプラグインの責務を明確に分離。

### プラグインシステム
- プラグインアーキテクチャ導入（`plugins/` ディレクトリ）
- プラグインの `data_sections` がデータタブに自動マージ
- プラグインの `settings` がUI に自動生成
- プラグインの `instructions` がビルド時に Claude のプロンプトに注入
- プラグインの `imports` でファイルインポート機能をサポート

### 📸 フォトギャラリー プラグイン
- ギャラリー機能をコアからプラグインに移行
- グリッドレイアウト + ライトボックス + タグフィルタ
- コレクション管理（複数ギャラリー）
- digiKam 一括インポートボタン対応

### 📝 ブログ プラグイン
- ブログ機能をコアからプラグインに移行（専用タブ廃止）
- 記事一覧ページ（カテゴリフィルタ、ページネーション）
- 個別記事ページ（前後ナビ、SNSシェア、タグ）
- WordPress XML インポート対応
- サムネイル画像（digiKam 連携）

### digiKam 連携
- digiKam ブラウザ（SQLite データベース直接読み込み）
- タグ・アルバム・レーティングでフィルタリング
- 写真選択 → WebP 自動変換 → output/images/ に配置
- 一括インポート（メタデータ付き）

### テンプレート
- 🏢 企業ホームページ テンプレート追加（会社概要・事業・採用・IR）
- テンプレートからブログ・ギャラリーのハードコードを除去（プラグイン化）

### デプロイ
- SSH (rsync) デプロイ対応
- FTP デプロイ対応
- Cloudflare Pages に加えて3方式をサポート

### SEO
- SEO 設定パネル追加
- Google Analytics / Google Tag Manager ID
- meta description / keywords / OGP画像 / favicon
- 構造化データ（LocalBusiness, Organization 等）
- noindex ページ指定

### UI
- タブ構成を簡素化（データ / ビルド / デプロイ の3タブ）
- ブログ専用タブを廃止（データタブに統合）

## v0.1.0 — 2025-xx-xx

初回リリース

- テンプレート駆動型ホームページ生成
- Claude Agent SDK による自律的なサイト生成
- Cloudflare Pages ワンクリックデプロイ
- WordPress テーマ参照機能
- テンプレート: 自然農法の農家 / Mirai Climbing グループ

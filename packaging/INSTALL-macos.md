# aiseed web creator — macOS インストールガイド

## DMG からインストール（推奨）

### 1. aiseed web creator をインストール

1. [GitHub Releases](https://github.com/aiseed-lab/aiseed-web-creator/releases) から最新の DMG をダウンロード
2. DMG を開いて `aiseed web creator.app` を `Applications` フォルダにドラッグ
3. Applications から起動（署名・公証済みのため Gatekeeper 警告は表示されません）

### 2. digiKam をインストール（写真管理）

[digikam.org/download](https://www.digikam.org/download/) から macOS 用 DMG をダウンロード。

### 3. Claude CLI をインストール

```bash
# Homebrew がなければ先にインストール
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"

# npm でインストール
brew install node   # Node.js がなければ
npm install -g @anthropic-ai/claude-code

# 初回認証
claude login
```

---

## ソースからセットアップ（開発者向け）

### 1. 前提ツールをインストール

```bash
brew install python@3.12
```

### 2. aiseed web creator をセットアップ

```bash
# リポジトリをクローン
git clone https://github.com/aiseed-lab/aiseed-web-creator.git
cd aiseed-web-creator

# 仮想環境を作成
python3 -m venv .venv
source .venv/bin/activate

# 依存パッケージをインストール
pip install -r requirements.txt
```

### 3. 起動

```bash
source .venv/bin/activate
python web_creator.py
```

ブラウザまたはデスクトップウィンドウでアプリが起動します。

---

## 使い方の流れ

1. **digiKam** で写真を取り込み、タグを付ける（例: 「トマト」「収穫祭」「畑風景」）
2. **aiseed web creator** を起動してプロジェクトを作成
3. 画像フィールドで **digiKam ボタン** をクリック
4. アルバムやタグで写真を絞り込んで選択
5. 選択した写真は自動的に WebP に変換・最適化されてサイトに組み込まれます

---

## digiKam のデータベースパス（macOS）

初回起動時に digiKam のデータベースが自動検出されます。
手動で指定する場合、macOS での一般的なパス:

- `~/Pictures/digikam4.db`
- `~/Library/Application Support/digikam/digikam4.db`

digiKam の「設定 → データベース」から保存場所を確認できます。

---

## トラブルシューティング

### Python のバージョンが古い

```bash
python3 --version
# 3.10 以上が必要

# 古い場合は brew で最新版をインストール
brew install python@3.12
```

### Flet GUI が表示されない

```bash
# Flet はブラウザモードでも動作します
# 環境変数でブラウザモードを強制
FLET_WEB=true python web_creator.py
```

### digiKam の DB が見つからない

digiKam を一度起動して写真を取り込んでください。
初回起動時にデータベースが作成されます。

### Apple Silicon (M1/M2/M3/M4) での注意

特別な設定は不要です。Homebrew 版の Python と digiKam は Apple Silicon にネイティブ対応しています。
Pillow（WebP変換に使用）も `pip install` で自動的にネイティブ版がインストールされます。

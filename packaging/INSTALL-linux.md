# aiseed web creator — Linux インストールガイド

## かんたんセットアップ（digiKam + aiseed web creator）

### 1. digiKam をインストール

公式推奨の AppImage 版をダウンロード:

```bash
# ダウンロードフォルダに保存
cd ~/Downloads
wget https://download.kde.org/stable/digikam/digikam-9.0.0-Qt6-x86-64.appimage
chmod +x digikam-*.appimage
```

> 最新版は https://www.digikam.org/download/ からダウンロードしてください。

### 2. aiseed web creator をインストール

```bash
# ダウンロードフォルダに保存
cd ~/Downloads
chmod +x aiseed-web-creator-*-x86_64.AppImage
```

### 3. 起動と初期設定

```bash
# digiKam を起動して写真を取り込み・整理
./digikam-*.appimage &

# aiseed web creator を起動
./aiseed-web-creator-*-x86_64.AppImage
```

初回起動時に digiKam のデータベースパスを聞かれます。
通常は自動検出されますが、手動で指定する場合:

- `~/Pictures/digikam4.db`
- `~/.local/share/digikam/digikam4.db`

### 4. デスクトップに登録（オプション）

AppImageLauncher を使うと、AppImage をアプリケーションメニューに登録できます:

```bash
# Ubuntu/Debian
sudo apt install appimagelauncher

# その後、AppImage をダブルクリックすると統合を提案されます
```

または手動で:

```bash
# AppImage を ~/Applications に移動
mkdir -p ~/Applications
mv aiseed-web-creator-*-x86_64.AppImage ~/Applications/
mv digikam-*.appimage ~/Applications/
```

---

## 使い方の流れ

1. **digiKam** で農場の写真を取り込み、タグを付ける（例: 「トマト」「収穫祭」「畑風景」）
2. **aiseed web creator** を起動してプロジェクトを作成
3. 画像フィールドで **digiKam ボタン** をクリック
4. アルバムやタグで写真を絞り込んで選択
5. 選択した写真は自動的に WebP に変換・最適化されてサイトに組み込まれます

---

## AppImage のビルド（開発者向け）

ソースからビルドする場合:

```bash
git clone https://github.com/aiseed-dev/web-creator.git
cd web-creator

# 依存: Python 3.10+, pip, wget
pip install flet  # flet CLI（オプション、なくても動作）

bash packaging/build-appimage.sh
# → dist/aiseed-web-creator-x.x.x-x86_64.AppImage
```

## トラブルシューティング

### AppImage が起動しない
```bash
# FUSE が必要
sudo apt install fuse libfuse2

# または --appimage-extract で展開して実行
./aiseed-web-creator-*.AppImage --appimage-extract
./squashfs-root/AppRun
```

### digiKam の DB が見つからない
デプロイタブ → digiKam 連携 で DB パスを手動指定してください。
digiKam の設定画面 → データベース で保存場所を確認できます。

### digiKam 実行中に「DB がロックされている」エラー
digiKam の SQLite は WAL モードを使うことで同時読み取りが可能です。
digiKam の設定 → データベース → 「WAL を使用」をオンにしてください。

#!/usr/bin/env bash
# ──────────────────────────────────────────────────
# aiseed web creator — AppImage ビルドスクリプト
#
# 前提:
#   - Python 3.10+
#   - flet CLI (`pip install flet`)
#   - wget, fuse (AppImage 実行用)
#
# 使い方:
#   cd /path/to/web-creator
#   bash packaging/build-appimage.sh
#
# 出力:
#   dist/aiseed-web-creator-x86_64.AppImage
# ──────────────────────────────────────────────────
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
BUILD_DIR="$PROJECT_DIR/build/appimage"
APPDIR="$BUILD_DIR/aiseed-web-creator.AppDir"
DIST_DIR="$PROJECT_DIR/dist"
VERSION=$(python3 -c "
import tomllib, pathlib
d = tomllib.loads(pathlib.Path('$PROJECT_DIR/pyproject.toml').read_text())
print(d['project']['version'])
" 2>/dev/null || echo "0.1.0")

echo "=== aiseed web creator AppImage Builder v${VERSION} ==="
echo ""

# ── Step 1: クリーンアップ ──
echo "[1/6] ビルドディレクトリを準備..."
rm -rf "$BUILD_DIR"
mkdir -p "$APPDIR" "$DIST_DIR"

# ── Step 2: flet build linux を試み、失敗時は Python 埋め込みにフォールバック ──
echo "[2/6] アプリケーションをビルド..."

FLET_BUILD_SUCCESS=false

# flet build を試みる（Flutter SDK が必要）
if command -v flet &>/dev/null; then
    echo "  flet build linux を実行中..."
    cd "$PROJECT_DIR"
    if flet build linux --output "$BUILD_DIR/flet-output" 2>/dev/null; then
        FLET_BUILD_SUCCESS=true
        echo "  flet build 成功"
    else
        echo "  flet build 失敗 — Python 埋め込みモードにフォールバック"
    fi
fi

if [ "$FLET_BUILD_SUCCESS" = true ]; then
    # flet build の出力をそのまま使う
    cp -r "$BUILD_DIR/flet-output/"* "$APPDIR/usr/bin/" 2>/dev/null || true
else
    # Python 埋め込みモード: python-appimage ベースのランタイムを構築
    echo "  Python 埋め込みモードでビルド..."
    mkdir -p "$APPDIR/usr/bin" "$APPDIR/usr/lib" "$APPDIR/usr/share/aiseed-web-creator"

    # アプリケーションファイルをコピー
    cp "$PROJECT_DIR/web_creator.py" "$APPDIR/usr/share/aiseed-web-creator/"
    cp "$PROJECT_DIR/digikam_bridge.py" "$APPDIR/usr/share/aiseed-web-creator/"
    cp -r "$PROJECT_DIR/templates" "$APPDIR/usr/share/aiseed-web-creator/"
    [ -d "$PROJECT_DIR/assets" ] && cp -r "$PROJECT_DIR/assets" "$APPDIR/usr/share/aiseed-web-creator/"
    cp "$PROJECT_DIR/requirements.txt" "$APPDIR/usr/share/aiseed-web-creator/"
    cp "$PROJECT_DIR/pyproject.toml" "$APPDIR/usr/share/aiseed-web-creator/"

    # Python の仮想環境を AppDir 内に構築
    echo "  依存パッケージをインストール..."
    python3 -m venv "$APPDIR/usr/share/aiseed-web-creator/venv" --copies
    "$APPDIR/usr/share/aiseed-web-creator/venv/bin/pip" install --quiet --upgrade pip
    "$APPDIR/usr/share/aiseed-web-creator/venv/bin/pip" install --quiet \
        -r "$PROJECT_DIR/requirements.txt"
    # Pillow（オプショナル）
    "$APPDIR/usr/share/aiseed-web-creator/venv/bin/pip" install --quiet Pillow 2>/dev/null || true

    # 起動スクリプト
    cat > "$APPDIR/usr/bin/aiseed-web-creator" << 'LAUNCHER'
#!/usr/bin/env bash
HERE="$(dirname "$(readlink -f "$0")")"
APP_DIR="$HERE/../share/aiseed-web-creator"
export PYTHONHOME="$APP_DIR/venv"
export PYTHONPATH="$APP_DIR:$APP_DIR/venv/lib/python3*/site-packages"
export PATH="$APP_DIR/venv/bin:$PATH"
# digiKam DB の自動検出パスをヒントとして設定
export DIGIKAM_DB_HINT="${DIGIKAM_DB_HINT:-}"
exec "$APP_DIR/venv/bin/python3" "$APP_DIR/web_creator.py" "$@"
LAUNCHER
    chmod +x "$APPDIR/usr/bin/aiseed-web-creator"
fi

# ── Step 3: AppDir 構造を整備 ──
echo "[3/6] AppDir 構造を構築..."
mkdir -p "$APPDIR/usr/share/icons/hicolor/256x256/apps"
mkdir -p "$APPDIR/usr/share/icons/hicolor/scalable/apps"
mkdir -p "$APPDIR/usr/share/applications"
mkdir -p "$APPDIR/usr/share/metainfo"

# アイコン
cp "$PROJECT_DIR/assets/aiseed-web-creator.svg" \
   "$APPDIR/usr/share/icons/hicolor/scalable/apps/aiseed-web-creator.svg"
# .desktop ファイルが rsvg 未対応の環境でも動くよう SVG をルートにもコピー
cp "$PROJECT_DIR/assets/aiseed-web-creator.svg" "$APPDIR/aiseed-web-creator.svg"
# .desktop
cp "$SCRIPT_DIR/aiseed-web-creator.desktop" "$APPDIR/usr/share/applications/"
cp "$SCRIPT_DIR/aiseed-web-creator.desktop" "$APPDIR/aiseed-web-creator.desktop"

# AppStream メタデータ
cat > "$APPDIR/usr/share/metainfo/aiseed-web-creator.appdata.xml" << APPDATA
<?xml version="1.0" encoding="UTF-8"?>
<component type="desktop-application">
  <id>com.aiseed.web-creator</id>
  <name>aiseed web creator</name>
  <summary>Template-driven website generator with digiKam integration</summary>
  <metadata_license>MIT</metadata_license>
  <project_license>MIT</project_license>
  <description>
    <p>農家・小規模事業者向けのホームページ生成ツール。
    Claude AI がテンプレートからサイトを自動生成します。
    digiKam と連携して写真管理・選択ができます。</p>
  </description>
  <url type="homepage">https://github.com/aiseed-dev/web-creator</url>
  <releases>
    <release version="${VERSION}" date="$(date +%Y-%m-%d)"/>
  </releases>
  <content_rating type="oars-1.1"/>
</component>
APPDATA

# ── Step 4: AppRun ──
echo "[4/6] AppRun を作成..."
cat > "$APPDIR/AppRun" << 'APPRUN'
#!/usr/bin/env bash
# aiseed web creator — AppImage エントリポイント
set -euo pipefail

SELF="$(readlink -f "$0")"
HERE="$(dirname "$SELF")"

# XDG 準拠のデータディレクトリ
export XDG_DATA_HOME="${XDG_DATA_HOME:-$HOME/.local/share}"

# digiKam DB の自動検出ヒント
# AppImage 内からでもホームディレクトリにアクセス可能（サンドボックスなし）
if [ -z "${DIGIKAM_DB_HINT:-}" ]; then
    # よくある場所を探す
    for candidate in \
        "$HOME/Pictures/digikam4.db" \
        "$HOME/.local/share/digikam/digikam4.db" \
        "$XDG_DATA_HOME/digikam/digikam4.db"; do
        if [ -f "$candidate" ]; then
            export DIGIKAM_DB_HINT="$candidate"
            break
        fi
    done
fi

# 環境変数の設定
export PATH="$HERE/usr/bin:$PATH"
export LD_LIBRARY_PATH="${HERE}/usr/lib:${LD_LIBRARY_PATH:-}"

exec "$HERE/usr/bin/aiseed-web-creator" "$@"
APPRUN
chmod +x "$APPDIR/AppRun"

# ── Step 5: appimagetool で AppImage を生成 ──
echo "[5/6] AppImage を生成..."
ARCH="$(uname -m)"
APPIMAGETOOL="$BUILD_DIR/appimagetool-${ARCH}.AppImage"

if [ ! -f "$APPIMAGETOOL" ]; then
    echo "  appimagetool をダウンロード..."
    wget -q -O "$APPIMAGETOOL" \
        "https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-${ARCH}.AppImage" \
        || {
            echo "  ERROR: appimagetool のダウンロードに失敗しました"
            echo "  手動でダウンロードしてください:"
            echo "    https://github.com/AppImage/appimagetool/releases"
            exit 1
        }
    chmod +x "$APPIMAGETOOL"
fi

OUTPUT_NAME="aiseed-web-creator-${VERSION}-${ARCH}.AppImage"
ARCH="$ARCH" "$APPIMAGETOOL" "$APPDIR" "$DIST_DIR/$OUTPUT_NAME" 2>&1 | tail -5

# ── Step 6: 完了 ──
echo ""
echo "[6/6] ビルド完了!"
echo ""
echo "  出力: $DIST_DIR/$OUTPUT_NAME"
echo "  サイズ: $(du -h "$DIST_DIR/$OUTPUT_NAME" | cut -f1)"
echo ""
echo "  実行方法:"
echo "    chmod +x $OUTPUT_NAME"
echo "    ./$OUTPUT_NAME"
echo ""
echo "  digiKam と一緒に使う場合:"
echo "    1. digiKam の AppImage をダウンロード: https://www.digikam.org/download/"
echo "    2. 写真を digiKam で整理・タグ付け"
echo "    3. aiseed web creator を起動 → 画像フィールドで digiKam ボタンをクリック"

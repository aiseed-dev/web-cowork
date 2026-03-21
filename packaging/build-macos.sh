#!/usr/bin/env bash
# ──────────────────────────────────────────────────
# aiseed web creator — macOS ビルド・署名・公証スクリプト
#
# 前提:
#   - macOS 上で実行
#   - Python 3.10+
#   - flet CLI (`pip install flet`)
#   - Xcode 15+ (Command Line Tools)
#   - CocoaPods 1.16+ (`brew install cocoapods`)
#   - Apple Developer ID Application 証明書（キーチェーンに登録済み）
#   - Apple Developer ID Installer 証明書（.pkg 作成時のみ）
#   - App Store Connect API キーまたは Apple ID 認証情報
#
# 使い方:
#   cd /path/to/web-creator
#   bash packaging/build-macos.sh
#
# 環境変数（署名・公証に必要）:
#   DEVELOPER_ID        — 署名に使う Developer ID（例: "Developer ID Application: Your Name (TEAMID)"）
#   APPLE_ID            — Apple ID メールアドレス（公証用）
#   APPLE_TEAM_ID       — Apple Developer チーム ID（10桁英数字）
#   APPLE_APP_PASSWORD  — App 用パスワード（https://appleid.apple.com で生成）
#
# オプション環境変数:
#   SKIP_SIGN=1         — 署名・公証をスキップ（開発用）
#   SKIP_DMG=1          — DMG 作成をスキップ
#   ARCH=arm64|x86_64   — 特定アーキテクチャのみビルド（省略時: ユニバーサル）
#
# 出力:
#   dist/aiseed-web-creator-<version>-macos-universal.dmg
# ──────────────────────────────────────────────────
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
BUILD_DIR="$PROJECT_DIR/build/macos"
DIST_DIR="$PROJECT_DIR/dist"
APP_NAME="aiseed web creator"
BUNDLE_ID="com.aiseed.web-creator"
VERSION=$(python3 -c "
import tomllib, pathlib
d = tomllib.loads(pathlib.Path('$PROJECT_DIR/pyproject.toml').read_text())
print(d['project']['version'])
" 2>/dev/null || echo "0.1.0")

# デフォルトフラグ
SKIP_SIGN="${SKIP_SIGN:-0}"
SKIP_DMG="${SKIP_DMG:-0}"

echo "=== aiseed web creator macOS Builder v${VERSION} ==="
echo ""

# ── 前提チェック ──
check_prerequisites() {
    local missing=()

    if [[ "$(uname)" != "Darwin" ]]; then
        echo "ERROR: このスクリプトは macOS でのみ実行できます"
        exit 1
    fi

    command -v python3 &>/dev/null || missing+=("python3")
    command -v flet &>/dev/null || missing+=("flet (pip install flet)")
    command -v xcodebuild &>/dev/null || missing+=("Xcode Command Line Tools")

    if [[ "$SKIP_SIGN" != "1" ]]; then
        if [[ -z "${DEVELOPER_ID:-}" ]]; then
            echo "WARNING: DEVELOPER_ID が未設定です"
            echo "  署名なしでビルドする場合は SKIP_SIGN=1 を設定してください"
            echo ""
            echo "  利用可能な証明書一覧:"
            security find-identity -v -p codesigning | head -20 || true
            echo ""
            missing+=("DEVELOPER_ID 環境変数")
        fi
        if [[ -z "${APPLE_ID:-}" || -z "${APPLE_TEAM_ID:-}" || -z "${APPLE_APP_PASSWORD:-}" ]]; then
            echo "WARNING: 公証に必要な環境変数が不足しています"
            echo "  APPLE_ID, APPLE_TEAM_ID, APPLE_APP_PASSWORD を設定してください"
            missing+=("公証用の環境変数")
        fi
    fi

    if [[ ${#missing[@]} -gt 0 ]]; then
        echo "ERROR: 以下が不足しています:"
        for m in "${missing[@]}"; do
            echo "  - $m"
        done
        exit 1
    fi

    echo "  前提条件 OK"
}

# ── Step 1: 前提チェック ──
echo "[1/7] 前提条件を確認..."
check_prerequisites

# ── Step 2: クリーンアップ ──
echo "[2/7] ビルドディレクトリを準備..."
rm -rf "$BUILD_DIR"
mkdir -p "$BUILD_DIR" "$DIST_DIR"

# ── Step 3: flet build macos ──
echo "[3/7] アプリケーションをビルド..."
cd "$PROJECT_DIR"

FLET_ARGS=()
if [[ -n "${ARCH:-}" ]]; then
    FLET_ARGS+=(--arch "$ARCH")
    echo "  アーキテクチャ: $ARCH"
else
    echo "  アーキテクチャ: ユニバーサル（arm64 + x86_64）"
fi

# サイズ最適化オプション
FLET_ARGS+=(
    --build-version "$VERSION"
    --product "$APP_NAME"
    --org "com.aiseed"
    --project "web-creator"
)

echo "  flet build macos を実行中..."
flet build macos "${FLET_ARGS[@]}" --output "$BUILD_DIR"

# .app バンドルのパスを検出
APP_BUNDLE=$(find "$BUILD_DIR" -name "*.app" -maxdepth 3 | head -1)
if [[ -z "$APP_BUNDLE" ]]; then
    echo "ERROR: .app バンドルが見つかりません"
    echo "  $BUILD_DIR の内容:"
    ls -la "$BUILD_DIR"
    exit 1
fi
echo "  ビルド成功: $APP_BUNDLE"

# ── Step 4: アイコンを設定 ──
echo "[4/7] アプリアイコンを設定..."
ICONSET_DIR="$BUILD_DIR/AppIcon.iconset"
ICON_SVG="$PROJECT_DIR/assets/aiseed-web-creator.svg"

if [[ -f "$ICON_SVG" ]] && command -v rsvg-convert &>/dev/null; then
    # SVG → PNG → icns 変換
    mkdir -p "$ICONSET_DIR"
    for size in 16 32 64 128 256 512 1024; do
        rsvg-convert -w "$size" -h "$size" "$ICON_SVG" \
            > "$ICONSET_DIR/icon_${size}x${size}.png"
    done
    # Retina 用
    for size in 16 32 128 256 512; do
        double=$((size * 2))
        cp "$ICONSET_DIR/icon_${double}x${double}.png" \
           "$ICONSET_DIR/icon_${size}x${size}@2x.png"
    done
    iconutil -c icns "$ICONSET_DIR" -o "$BUILD_DIR/AppIcon.icns"
    # .app に配置
    RESOURCES_DIR="$APP_BUNDLE/Contents/Resources"
    mkdir -p "$RESOURCES_DIR"
    cp "$BUILD_DIR/AppIcon.icns" "$RESOURCES_DIR/AppIcon.icns"
    echo "  アイコン設定完了"
elif [[ -f "$ICON_SVG" ]] && command -v sips &>/dev/null; then
    # sips を使うフォールバック（SVG → PNG → icns）
    # sips は SVG を直接扱えないので、PNG が既にあればそれを使う
    echo "  rsvg-convert が見つかりません。アイコンはデフォルトを使用します"
    echo "  カスタムアイコンには: brew install librsvg"
else
    echo "  SVG アイコンが見つかりません。デフォルトアイコンを使用します"
fi

# ── Step 5: コード署名 ──
if [[ "$SKIP_SIGN" == "1" ]]; then
    echo "[5/7] コード署名をスキップ（SKIP_SIGN=1）"
else
    echo "[5/7] コード署名..."

    # 署名の順序が重要:
    # 1. フレームワーク・ライブラリ（内側から外側へ）
    # 2. ヘルパー・プラグイン
    # 3. メインの実行ファイル
    # 4. .app バンドル全体

    SIGN_FLAGS=(
        --force
        --options runtime
        --timestamp
        --sign "$DEVELOPER_ID"
    )

    # エンタイトルメントファイルを生成
    ENTITLEMENTS="$BUILD_DIR/entitlements.plist"
    cat > "$ENTITLEMENTS" << 'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <!-- ネットワークアクセス（Claude API, R2 アップロード） -->
    <key>com.apple.security.network.client</key>
    <true/>
    <!-- ファイル読み書き（プロジェクトデータ, digiKam DB） -->
    <key>com.apple.security.files.user-selected.read-write</key>
    <true/>
    <!-- ハードンドランタイムで JIT を許可（Python に必要） -->
    <key>com.apple.security.cs.allow-jit</key>
    <true/>
    <!-- 署名なしの実行可能メモリを許可（Python の ctypes に必要） -->
    <key>com.apple.security.cs.allow-unsigned-executable-memory</key>
    <true/>
    <!-- DYLD 環境変数を許可（Python パスに必要） -->
    <key>com.apple.security.cs.allow-dyld-environment-variables</key>
    <true/>
    <!-- 埋め込み Python ライブラリの読み込みを許可 -->
    <key>com.apple.security.cs.disable-library-validation</key>
    <true/>
</dict>
</plist>
PLIST

    echo "  フレームワークとライブラリに署名中..."
    # Frameworks 内の dylib と .so を署名
    find "$APP_BUNDLE/Contents/Frameworks" \
        -type f \( -name "*.dylib" -o -name "*.so" -o -name "*.framework" \) \
        2>/dev/null | while read -r lib; do
        codesign "${SIGN_FLAGS[@]}" "$lib" 2>/dev/null || true
    done

    # Frameworks 内のバンドルを署名
    find "$APP_BUNDLE/Contents/Frameworks" \
        -name "*.framework" -type d \
        2>/dev/null | while read -r fw; do
        codesign "${SIGN_FLAGS[@]}" "$fw" 2>/dev/null || true
    done

    # Python の .so モジュールを署名
    find "$APP_BUNDLE" -name "*.so" -type f 2>/dev/null | while read -r so; do
        codesign "${SIGN_FLAGS[@]}" "$so" 2>/dev/null || true
    done

    echo "  .app バンドル全体に署名中..."
    codesign "${SIGN_FLAGS[@]}" --entitlements "$ENTITLEMENTS" --deep "$APP_BUNDLE"

    # 署名の検証
    echo "  署名を検証中..."
    if codesign --verify --deep --strict "$APP_BUNDLE" 2>&1; then
        echo "  署名検証 OK"
    else
        echo "ERROR: 署名の検証に失敗しました"
        codesign --verify --deep --strict --verbose=4 "$APP_BUNDLE" 2>&1 || true
        exit 1
    fi

    # Gatekeeper チェック
    if spctl --assess --type execute --verbose "$APP_BUNDLE" 2>&1; then
        echo "  Gatekeeper チェック OK"
    else
        echo "WARNING: Gatekeeper チェック失敗（公証前は正常）"
    fi
fi

# ── Step 6: 公証（Notarization） ──
if [[ "$SKIP_SIGN" == "1" ]]; then
    echo "[6/7] 公証をスキップ（SKIP_SIGN=1）"
else
    echo "[6/7] Apple に公証を提出..."

    # 公証用に zip を作成（ditto を使用 — zip コマンドは不可）
    NOTARIZE_ZIP="$BUILD_DIR/notarize-submit.zip"
    ditto -c -k --keepParent "$APP_BUNDLE" "$NOTARIZE_ZIP"

    echo "  公証を送信中（数分かかる場合があります）..."
    NOTARIZE_OUTPUT=$(xcrun notarytool submit "$NOTARIZE_ZIP" \
        --apple-id "$APPLE_ID" \
        --team-id "$APPLE_TEAM_ID" \
        --password "$APPLE_APP_PASSWORD" \
        --wait \
        2>&1) || true

    echo "$NOTARIZE_OUTPUT"

    # 結果を確認
    if echo "$NOTARIZE_OUTPUT" | grep -q "status: Accepted"; then
        echo "  公証成功!"

        # Staple（公証チケットを .app に埋め込み）
        echo "  公証チケットをステープル中..."
        xcrun stapler staple "$APP_BUNDLE"
        echo "  ステープル完了"
    elif echo "$NOTARIZE_OUTPUT" | grep -q "status: Invalid"; then
        echo "ERROR: 公証が拒否されました"
        # 詳細ログを取得
        SUBMISSION_ID=$(echo "$NOTARIZE_OUTPUT" | grep "id:" | head -1 | awk '{print $2}')
        if [[ -n "$SUBMISSION_ID" ]]; then
            echo "  詳細ログ:"
            xcrun notarytool log "$SUBMISSION_ID" \
                --apple-id "$APPLE_ID" \
                --team-id "$APPLE_TEAM_ID" \
                --password "$APPLE_APP_PASSWORD" 2>&1 || true
        fi
        exit 1
    else
        echo "WARNING: 公証の結果が不明です。手動で確認してください"
        echo "  xcrun notarytool history --apple-id $APPLE_ID --team-id $APPLE_TEAM_ID"
    fi

    # 最終的な Gatekeeper チェック
    echo "  最終 Gatekeeper チェック..."
    if spctl --assess --type execute --verbose "$APP_BUNDLE" 2>&1; then
        echo "  Gatekeeper チェック OK — 配布準備完了!"
    else
        echo "WARNING: Gatekeeper チェック失敗"
        spctl --assess --type execute --verbose=4 "$APP_BUNDLE" 2>&1 || true
    fi
fi

# ── Step 7: DMG 作成 ──
if [[ "$SKIP_DMG" == "1" ]]; then
    echo "[7/7] DMG 作成をスキップ（SKIP_DMG=1）"
    echo ""
    echo "  出力: $APP_BUNDLE"
else
    echo "[7/7] DMG を作成..."

    ARCH_SUFFIX="${ARCH:-universal}"
    DMG_NAME="aiseed-web-creator-${VERSION}-macos-${ARCH_SUFFIX}.dmg"
    DMG_PATH="$DIST_DIR/$DMG_NAME"
    DMG_TEMP="$BUILD_DIR/dmg-staging"

    # DMG のステージングディレクトリ
    mkdir -p "$DMG_TEMP"
    cp -R "$APP_BUNDLE" "$DMG_TEMP/"

    # Applications へのシンボリックリンク
    ln -s /Applications "$DMG_TEMP/Applications"

    # README を同梱
    cat > "$DMG_TEMP/はじめにお読みください.txt" << README
aiseed web creator v${VERSION}

【インストール方法】
  「aiseed web creator.app」を「Applications」フォルダにドラッグしてください。

【前提ソフトウェア】
  - digiKam（写真管理）: https://www.digikam.org/download/
  - Claude CLI: npm install -g @anthropic-ai/claude-code

【初回起動】
  1. Applications フォルダから aiseed web creator を起動
  2. ターミナルで claude login を実行して認証

【詳しい使い方】
  https://github.com/aiseed-lab/aiseed-web-creator
README

    # DMG を生成
    rm -f "$DMG_PATH"
    hdiutil create \
        -volname "aiseed web creator" \
        -srcfolder "$DMG_TEMP" \
        -ov \
        -format UDZO \
        -imagekey zlib-level=9 \
        "$DMG_PATH"

    # DMG 自体も署名・公証（署名済みの場合）
    if [[ "$SKIP_SIGN" != "1" ]]; then
        echo "  DMG に署名中..."
        codesign --force --sign "$DEVELOPER_ID" "$DMG_PATH"

        echo "  DMG を公証に提出中..."
        DMG_NOTARIZE_OUTPUT=$(xcrun notarytool submit "$DMG_PATH" \
            --apple-id "$APPLE_ID" \
            --team-id "$APPLE_TEAM_ID" \
            --password "$APPLE_APP_PASSWORD" \
            --wait \
            2>&1) || true

        echo "$DMG_NOTARIZE_OUTPUT"

        if echo "$DMG_NOTARIZE_OUTPUT" | grep -q "status: Accepted"; then
            xcrun stapler staple "$DMG_PATH"
            echo "  DMG 署名・公証完了"
        else
            echo "WARNING: DMG の公証に問題があります"
        fi
    fi

    echo ""
    echo "  出力: $DMG_PATH"
    echo "  サイズ: $(du -h "$DMG_PATH" | cut -f1)"
fi

# ── 完了 ──
echo ""
echo "=== ビルド完了! ==="
echo ""
echo "  バージョン:    $VERSION"
echo "  署名:          $([ "$SKIP_SIGN" == "1" ] && echo "なし" || echo "$DEVELOPER_ID")"
echo "  公証:          $([ "$SKIP_SIGN" == "1" ] && echo "なし" || echo "済み")"
echo ""
if [[ "$SKIP_DMG" != "1" ]]; then
    echo "  配布方法:"
    echo "    1. GitHub Releases に DMG をアップロード"
    echo "    2. ユーザーは DMG を開いて Applications にドラッグ"
    echo "    3. ダブルクリックで起動（Gatekeeper 警告なし）"
fi

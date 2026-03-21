#!/usr/bin/env python3
"""
aiseed web creator — ホームページ生成ツール

依存: Python のみ（Flet + claude-agent-sdk + requests）
認証: Claude Pro/Max（claude login）
Node.js 不要。ANTHROPIC_API_KEY 不要。

Usage:
    python web_creator.py
"""

import asyncio, json, os, shutil, threading, webbrowser, xml.etree.ElementTree as ET, re, html as html_mod
from pathlib import Path
from datetime import datetime
from typing import Any
import flet as ft
import requests

import digikam_bridge as dkb

# ── 画像最適化 ──
def optimize_image(src_path: Path, dest_dir: Path, max_width=1600, quality=82):
    """画像をWebP変換+リサイズ。Pillow未インストール時はそのままコピー。
    Returns: 保存先の相対パス (images/xxx.webp or images/xxx.jpg)"""
    dest_dir.mkdir(parents=True, exist_ok=True)
    try:
        from PIL import Image
        img = Image.open(src_path)
        if src_path.suffix.lower() == ".svg":
            dest = dest_dir / src_path.name
            shutil.copy2(src_path, dest)
            return f"images/{src_path.name}"
        if img.mode in ("RGBA", "P"):
            img = img.convert("RGBA")
            fmt, ext = "WEBP", ".webp"
        else:
            img = img.convert("RGB")
            fmt, ext = "WEBP", ".webp"
        if img.width > max_width:
            ratio = max_width / img.width
            img = img.resize((max_width, int(img.height * ratio)), Image.LANCZOS)
        stem = src_path.stem
        dest = dest_dir / f"{stem}{ext}"
        n = 1
        while dest.exists():
            dest = dest_dir / f"{stem}_{n}{ext}"
            n += 1
        img.save(dest, fmt, quality=quality)
        # サムネイル生成
        thumb = img.copy()
        thumb.thumbnail((400, 400), Image.LANCZOS)
        thumb_dir = dest_dir / "thumbs"
        thumb_dir.mkdir(exist_ok=True)
        thumb.save(thumb_dir / dest.name, fmt, quality=70)
        return f"images/{dest.name}"
    except ImportError:
        dest = dest_dir / src_path.name
        shutil.copy2(src_path, dest)
        return f"images/{src_path.name}"

# ── digiKam ブラウザダイアログ ──

def open_digikam_browser(page: ft.Page, theme: dict, output_dir: Path,
                         multiple: bool, on_select):
    """digiKam の画像をアルバム・タグで閲覧して選択するダイアログを開く。
    on_select(selected_paths: list[Path]) — 選択完了時コールバック。
    """
    config = {}
    if CONFIG_FILE.exists():
        try: config = json.loads(CONFIG_FILE.read_text("utf-8"))
        except Exception: pass
    db_path_str = config.get("digikam_db_path", "") or os.environ.get("DIGIKAM_DB_HINT", "")
    db_path = dkb.find_digikam_db(db_path_str)

    if not db_path or not dkb.is_valid_db(db_path):
        # DB 未設定 / 見つからない → 設定案内ダイアログ
        path_input = ft.TextField(
            label="digiKam データベースのパス",
            hint_text="例: /home/user/Pictures/digikam4.db",
            border_color=theme["border"], focused_border_color=theme["accent"],
            bgcolor=theme["surface"], text_style=ft.TextStyle(color=theme["text"], size=13),
            label_style=ft.TextStyle(color=theme["text2"], size=12), border_radius=8,
            content_padding=ft.Padding.symmetric(horizontal=12, vertical=10), expand=True)
        status_text = ft.Text("", size=12, color=theme["text2"])

        def _save_path(e):
            p = path_input.value.strip()
            found = dkb.find_digikam_db(p)
            if found and dkb.is_valid_db(found):
                config["digikam_db_path"] = str(found)
                CONFIG_FILE.write_text(json.dumps(config, ensure_ascii=False, indent=2), "utf-8")
                page.close(setup_dlg)
                # 再度開く
                open_digikam_browser(page, theme, output_dir, multiple, on_select)
            else:
                status_text.value = "有効な digiKam データベースが見つかりません"
                status_text.color = "#e57373"
                page.update()

        # 自動検出を試みる
        auto = dkb.find_digikam_db()
        if auto:
            path_input.value = str(auto)

        setup_dlg = ft.AlertDialog(
            title=ft.Text("digiKam データベースの設定", size=16, weight=ft.FontWeight.W_600,
                          color=theme["text"]),
            content=ft.Column([
                ft.Text("digiKam のデータベースファイル（digikam4.db）の場所を指定してください。\n"
                         "通常は ~/Pictures や ~/.local/share/digikam にあります。",
                         size=12, color=theme["text2"]),
                ft.Container(height=8),
                path_input,
                status_text,
            ], tight=True, width=500),
            actions=[
                ft.TextButton("キャンセル", on_click=lambda e: page.close(setup_dlg)),
                ft.Button(content=ft.Text("保存して開く"), bgcolor=theme["accent"],
                          color="white", on_click=_save_path),
            ],
            bgcolor=theme["dark"],
        )
        page.open(setup_dlg)
        return

    # ── DB が有効 → ブラウザ本体 ──
    stats = dkb.get_db_stats(db_path)
    albums = dkb.count_images_by_album(db_path)
    tag_counts = dkb.count_images_by_tag(db_path)
    selected: list[dict] = []

    # 画像グリッド
    image_grid = ft.GridView(runs_count=4, max_extent=160, spacing=8,
                             run_spacing=8, expand=True)
    selection_label = ft.Text("0枚選択中", size=12, color=theme["text2"])

    def _render_images(images: list[dict]):
        image_grid.controls.clear()
        for img in images:
            fp = img["full_path"]
            is_sel = any(s["id"] == img["id"] for s in selected)
            border_color = theme["accent"] if is_sel else theme["border"]
            border_width = 3 if is_sel else 1
            # キャプション + レーティング
            subtitle_parts = []
            if img["rating"] > 0:
                subtitle_parts.append("★" * img["rating"])
            if img["caption"]:
                subtitle_parts.append(img["caption"][:20])
            subtitle = " ".join(subtitle_parts) if subtitle_parts else img["name"]

            def _toggle(e, im=img):
                exists = [i for i, s in enumerate(selected) if s["id"] == im["id"]]
                if exists:
                    selected.pop(exists[0])
                else:
                    if not multiple:
                        selected.clear()
                    selected.append(im)
                selection_label.value = f"{len(selected)}枚選択中"
                _render_images(images)
                page.update()

            card = ft.Container(
                content=ft.Column([
                    ft.Image(src=fp, width=140, height=105,
                             fit=ft.ImageFit.COVER, border_radius=6),
                    ft.Text(subtitle, size=10, color=theme["text2"],
                            max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
                ], spacing=2, horizontal_alignment=ft.CrossAxisAlignment.CENTER),
                border=ft.Border.all(border_width, border_color),
                border_radius=8, padding=ft.Padding.all(4),
                on_click=_toggle, ink=True,
                bgcolor=theme["surface"] if not is_sel else theme["mid"],
            )
            image_grid.controls.append(card)
        page.update()

    def _load_album(e, album_id: int):
        images = dkb.get_images(db_path, album_id=album_id, limit=200)
        _render_images(images)

    def _load_tag(e, tag_id: int):
        images = dkb.get_images(db_path, tag_id=tag_id, limit=200)
        _render_images(images)

    def _load_rated(e):
        images = dkb.get_images(db_path, rating_min=3, limit=200)
        _render_images(images)

    # サイドバー: アルバム一覧
    album_list = ft.Column(spacing=2, scroll=ft.ScrollMode.AUTO)
    for a in albums:
        display = a["path"] if a["path"] != "/" else "(ルート)"
        album_list.controls.append(
            ft.Container(
                content=ft.Row([
                    ft.Icon(ft.Icons.FOLDER_OUTLINED, size=16, color=theme["accent"]),
                    ft.Text(f"{display}", size=11, color=theme["text"],
                            expand=True, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
                    ft.Text(f"{a['count']}", size=10, color=theme["text2"]),
                ], spacing=4),
                padding=ft.Padding.symmetric(horizontal=8, vertical=4),
                border_radius=4, ink=True,
                on_click=lambda e, aid=a["album_id"]: _load_album(e, aid),
            )
        )

    # サイドバー: タグ一覧
    tag_list = ft.Column(spacing=2, scroll=ft.ScrollMode.AUTO)
    for t in tag_counts[:50]:  # 上位50タグ
        tag_list.controls.append(
            ft.Container(
                content=ft.Row([
                    ft.Icon(ft.Icons.LABEL_OUTLINED, size=16, color=theme["accent"]),
                    ft.Text(t["tag_name"], size=11, color=theme["text"],
                            expand=True, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
                    ft.Text(f"{t['count']}", size=10, color=theme["text2"]),
                ], spacing=4),
                padding=ft.Padding.symmetric(horizontal=8, vertical=4),
                border_radius=4, ink=True,
                on_click=lambda e, tid=t["tag_id"]: _load_tag(e, tid),
            )
        )

    # 高評価ボタン
    rated_btn = ft.Container(
        content=ft.Row([
            ft.Icon(ft.Icons.STAR, size=16, color="#ffc107"),
            ft.Text("★3以上", size=11, color=theme["text"]),
        ], spacing=4),
        padding=ft.Padding.symmetric(horizontal=8, vertical=6),
        border_radius=4, ink=True, on_click=lambda e: _load_rated(e),
    )

    sidebar = ft.Container(
        content=ft.Column([
            ft.Text(f"digiKam ({stats['images']}枚)", size=13,
                    weight=ft.FontWeight.W_600, color=theme["text"]),
            ft.Container(height=4),
            rated_btn,
            ft.Divider(color=theme["border"]),
            ft.Text("アルバム", size=11, weight=ft.FontWeight.W_600, color=theme["text2"]),
            ft.Container(content=album_list, height=200),
            ft.Divider(color=theme["border"]),
            ft.Text("タグ", size=11, weight=ft.FontWeight.W_600, color=theme["text2"]),
            ft.Container(content=tag_list, expand=True),
        ], spacing=4, scroll=ft.ScrollMode.AUTO),
        width=220, bgcolor=theme["dark"], border_radius=8,
        padding=ft.Padding.all(10),
        border=ft.Border.all(1, theme["border"]),
    )

    def _confirm(e):
        if not selected:
            return
        # 選択した画像をプロジェクトにコピー＆最適化
        images_dir = output_dir / "images"
        result_paths = []
        for img in selected:
            src = Path(img["full_path"])
            if src.exists():
                rel = optimize_image(src, images_dir)
                result_paths.append(rel)
        page.close(browser_dlg)
        if result_paths:
            on_select(result_paths, selected)

    # メインダイアログ
    browser_dlg = ft.AlertDialog(
        title=ft.Row([
            ft.Text("digiKam から画像を選択", size=16, weight=ft.FontWeight.W_600,
                    color=theme["text"], expand=True),
            selection_label,
        ]),
        content=ft.Container(
            content=ft.Row([sidebar, ft.Container(content=image_grid, expand=True)],
                           spacing=10, expand=True),
            width=900, height=550,
        ),
        actions=[
            ft.TextButton("キャンセル", on_click=lambda e: page.close(browser_dlg)),
            ft.Button(content=ft.Text("選択した画像を使う"), bgcolor=theme["accent"],
                      color="white", on_click=_confirm),
        ],
        bgcolor=theme["dark"],
    )
    page.open(browser_dlg)

    # 初期表示: 最初のアルバムの画像
    if albums:
        init_images = dkb.get_images(db_path, album_id=albums[0]["album_id"], limit=200)
        _render_images(init_images)


# ── サイトマップ生成 ──
def generate_sitemap(output_dir: Path, site_url: str, pages: list, blog_posts: list):
    """sitemap.xml と robots.txt を output_dir に生成"""
    if not site_url:
        return
    site_url = site_url.rstrip("/")
    now = datetime.now().strftime("%Y-%m-%d")
    urls = []
    for p in pages:
        fn = p.get("filename", "index.html")
        loc = f"{site_url}/{fn}" if fn != "index.html" else site_url + "/"
        urls.append(f'  <url><loc>{loc}</loc><lastmod>{now}</lastmod><priority>{"1.0" if fn=="index.html" else "0.8"}</priority></url>')
    for post in blog_posts:
        if post.get("status") != "publish":
            continue
        slug = post.get("slug", "")
        if slug:
            urls.append(f'  <url><loc>{site_url}/blog/{slug}.html</loc><lastmod>{post.get("date", now)}</lastmod><priority>0.6</priority></url>')
    sitemap = '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + "\n".join(urls) + "\n</urlset>\n"
    (output_dir / "sitemap.xml").write_text(sitemap, "utf-8")
    robots = f"User-agent: *\nAllow: /\nSitemap: {site_url}/sitemap.xml\n"
    (output_dir / "robots.txt").write_text(robots, "utf-8")

# ── 構造化フィード生成 ──
def generate_feed(output_dir: Path, site_url: str, data: dict):
    """サイトの構造化データを feed.json として出力。
    aiseed ハブAPIへの同期やサードパーティ連携に使用。
    Returns: feed dict"""
    if not site_url:
        return {}
    site_url = site_url.rstrip("/")
    now = datetime.now().strftime("%Y-%m-%dT%H:%M:%S+09:00")

    site = data.get("site", {})
    feed = {
        "_aiseed": {
            "version": "1.0",
            "generated": now,
            "generator": "aiseed-web-creator",
        },
        "site": {
            "url": site_url,
            "name": site.get("name", ""),
            "description": site.get("description", ""),
            "language": "ja",
        },
        "pages": [],
        "events": [],
        "blog": [],
        "business": {},
    }

    # ── ページ一覧 ──
    for p in data.get("pages", []):
        fn = p.get("filename", "index.html")
        feed["pages"].append({
            "url": f"{site_url}/{fn}" if fn != "index.html" else f"{site_url}/",
            "title": p.get("title", ""),
            "description": p.get("description", ""),
        })

    # ── イベント（event-calendar プラグイン） ──
    for ev in data.get("events", []):
        if ev.get("status") not in ("公開", "満員"):
            continue
        feed["events"].append({
            "title": ev.get("title", ""),
            "slug": ev.get("slug", ""),
            "url": f"{site_url}/events/{ev.get('slug', '')}.html",
            "date": ev.get("date", ""),
            "date_end": ev.get("date_end", ""),
            "time_start": ev.get("time_start", ""),
            "time_end": ev.get("time_end", ""),
            "category": ev.get("category", ""),
            "location": ev.get("location", ""),
            "location_url": ev.get("location_url", ""),
            "description": ev.get("description", "")[:500],
            "capacity": ev.get("capacity", ""),
            "price": ev.get("price", ""),
            "booking_url": ev.get("booking_url", ""),
            "status": ev.get("status", ""),
            "thumbnail": f"{site_url}/{ev['thumbnail']}" if ev.get("thumbnail") else "",
        })

    # ── ブログ記事（blog プラグイン） ──
    for post in data.get("blog", []):
        if post.get("status") != "publish":
            continue
        feed["blog"].append({
            "title": post.get("title", ""),
            "slug": post.get("slug", ""),
            "url": f"{site_url}/blog/{post.get('slug', '')}.html",
            "date": post.get("date", ""),
            "category": post.get("category", ""),
            "tags": post.get("tags", ""),
            "excerpt": post.get("excerpt", "")[:300],
            "thumbnail": f"{site_url}/{post['thumbnail']}" if post.get("thumbnail") else "",
        })

    # ── ビジネス情報（テンプレートの data_sections から） ──
    for key in ("business", "shop", "farm", "company", "profile"):
        if key in data and isinstance(data[key], dict):
            feed["business"].update(data[key])
            break

    # 空セクションを除去
    feed = {k: v for k, v in feed.items() if v}
    feed["_aiseed"] = {
        "version": "1.0",
        "generated": now,
        "generator": "aiseed-web-creator",
    }

    (output_dir / "feed.json").write_text(
        json.dumps(feed, ensure_ascii=False, indent=2), "utf-8")
    return feed


def sync_to_hub(feed: dict, hub_url: str, site_token: str, log_fn=None):
    """feed.json の内容を aiseed ハブAPIに同期。
    Returns: (success: bool, message: str)"""
    if not hub_url or not site_token:
        return False, "ハブURLまたはサイトトークンが未設定です"
    try:
        headers = {
            "Authorization": f"Bearer {site_token}",
            "Content-Type": "application/json",
        }
        r = requests.post(
            f"{hub_url.rstrip('/')}/api/v1/sites/sync",
            headers=headers,
            json=feed,
            timeout=30,
        )
        if r.ok:
            msg = f"ハブに同期しました（{len(feed.get('events', []))}イベント, {len(feed.get('blog', []))}記事）"
            if log_fn:
                log_fn(msg)
            return True, msg
        else:
            msg = f"ハブ同期エラー: {r.status_code} {r.text[:200]}"
            if log_fn:
                log_fn(msg)
            return False, msg
    except Exception as ex:
        msg = f"ハブ接続エラー: {ex}"
        if log_fn:
            log_fn(msg)
        return False, msg


# ── QRコード生成 ──
def generate_qr_codes(output_dir: Path, site_url: str, site_name: str = ""):
    """商品・値札・チラシ用のQRコードを生成。
    output_dir/qr/ にサイズ別のPNG + 印刷用SVGを保存。
    Returns: 生成されたファイルのリスト [(path, label), ...]"""
    if not site_url:
        return []
    site_url = site_url.rstrip("/")
    qr_dir = output_dir / "qr"
    qr_dir.mkdir(parents=True, exist_ok=True)
    results = []

    try:
        import qrcode
        import qrcode.image.svg
    except ImportError:
        return []

    # QRコード基本設定
    # error_correction: H（高耐性30%）= 汚れやすい商品ラベルに最適
    sizes = [
        ("product",  "商品ラベル用（小）",   6, 2),   # box_size=6, border=2 → 約2cm
        ("price",    "値札用（中）",         10, 3),   # box_size=10, border=3 → 約3.5cm
        ("flyer",    "チラシ用（大）",       16, 4),   # box_size=16, border=4 → 約5.5cm
        ("poster",   "ポスター用（特大）",   24, 4),   # box_size=24, border=4 → 約8cm
    ]

    for name, label, box_size, border in sizes:
        qr = qrcode.QRCode(
            version=None,  # 自動判定
            error_correction=qrcode.constants.ERROR_CORRECT_H,
            box_size=box_size,
            border=border,
        )
        qr.add_data(site_url)
        qr.make(fit=True)

        # PNG 生成
        try:
            from PIL import Image
            img = qr.make_image(fill_color="black", back_color="white").convert("RGB")
            png_path = qr_dir / f"qr-{name}.png"
            img.save(png_path, "PNG")
            results.append((png_path, label))
        except ImportError:
            pass

    # SVG 生成（印刷用 — 解像度無制限）
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_H,
        box_size=10,
        border=4,
    )
    qr.add_data(site_url)
    qr.make(fit=True)
    svg_img = qr.make_image(image_factory=qrcode.image.svg.SvgPathImage)
    svg_path = qr_dir / "qr-print.svg"
    svg_img.save(str(svg_path))
    results.append((svg_path, "印刷用SVG（任意サイズに拡大可）"))

    return results


# ── Cloudflare R2 画像アップロード ──
def upload_images_to_r2(output_dir: Path, account_id: str, token: str, bucket: str, log_fn=None):
    """output_dir/images/ 内の画像を R2 バケットにアップロード。
    Returns: (成功数, 公開URL prefix)"""
    images_dir = output_dir / "images"
    if not images_dir.exists():
        return 0, ""
    base = f"https://api.cloudflare.com/client/v4/accounts/{account_id}/r2/buckets"
    headers = {"Authorization": f"Bearer {token}"}
    # バケット作成（なければ）
    r = requests.get(f"{base}/{bucket}", headers=headers, timeout=30)
    if r.status_code == 404:
        requests.put(base, headers={**headers, "Content-Type": "application/json"},
            json={"name": bucket}, timeout=30)
    # S3互換APIでアップロード
    import hashlib, hmac
    from datetime import datetime, timezone
    from urllib.parse import quote
    s3_host = f"{account_id}.r2.cloudflarestorage.com"
    count = 0
    for fp in images_dir.rglob("*"):
        if not fp.is_file():
            continue
        rel = fp.relative_to(images_dir).as_posix()
        # Content-Type 推定
        ext = fp.suffix.lower()
        ct_map = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png",
                  ".webp": "image/webp", ".gif": "image/gif", ".svg": "image/svg+xml", ".ico": "image/x-icon"}
        ct = ct_map.get(ext, "application/octet-stream")
        body = fp.read_bytes()
        # Cloudflare R2 REST API (non-S3) upload
        upload_url = f"https://api.cloudflare.com/client/v4/accounts/{account_id}/r2/buckets/{bucket}/objects/{quote(rel, safe='')}"
        rr = requests.put(upload_url, headers={**headers, "Content-Type": ct}, data=body, timeout=60)
        if rr.ok:
            count += 1
        if log_fn and count % 5 == 0:
            log_fn(f"  R2: {count}枚アップロード中...")
    pub_url = f"https://pub-{account_id[:8]}.r2.dev/{bucket}"
    return count, pub_url

BASE_DIR = Path(__file__).parent
TEMPLATES_DIR = BASE_DIR / "templates"
CONFIG_FILE = BASE_DIR / "config.json"

def _resolve_projects_dir():
    cfg = {}
    if CONFIG_FILE.exists():
        try: cfg = json.loads(CONFIG_FILE.read_text("utf-8"))
        except Exception: pass
    custom = cfg.get("projects_dir", "")
    if custom:
        p = Path(custom).expanduser().resolve()
        p.mkdir(parents=True, exist_ok=True)
        return p
    return BASE_DIR / "projects"

PROJECTS_DIR = _resolve_projects_dir()

def load_json(path, default=None):
    if path.exists(): return json.loads(path.read_text("utf-8"))
    return default if default is not None else {}

def save_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), "utf-8")

def list_templates():
    tpls = []
    if TEMPLATES_DIR.exists():
        for f in sorted(TEMPLATES_DIR.glob("*.json")):
            try:
                t = json.loads(f.read_text("utf-8"))
                tpls.append({"path": f, "id": t.get("template_id",""), "name": t.get("template_name",""),
                             "icon": t.get("icon","📄")})
            except: pass
    return tpls


def import_wordpress_xml(xml_path):
    """WordPress WXR (eXtended RSS) をパースしてブログ記事リストを返す"""
    tree = ET.parse(xml_path)
    root = tree.getroot()
    ns = {
        "content": "http://purl.org/rss/1.0/modules/content/",
        "wp": "http://wordpress.org/export/1.2/",
        "dc": "http://purl.org/dc/elements/1.1/",
        "excerpt": "http://wordpress.org/export/1.2/excerpt/",
    }
    # WXRバージョンが異なる場合のフォールバック
    for ver in ["1.0", "1.1", "1.2"]:
        ns_wp = f"http://wordpress.org/export/{ver}/"
        if root.find(f".//{{{ns_wp}}}wxr_version") is not None:
            ns["wp"] = ns_wp
            ns["excerpt"] = f"http://wordpress.org/export/{ver}/excerpt/"
            break

    posts = []
    for item in root.findall(".//item"):
        post_type = item.findtext(f"{{{ns['wp']}}}post_type", "post")
        if post_type != "post":
            continue
        status = item.findtext(f"{{{ns['wp']}}}status", "publish")
        title = item.findtext("title", "")
        slug = item.findtext(f"{{{ns['wp']}}}post_name", "")
        date_str = item.findtext(f"{{{ns['wp']}}}post_date", "")
        date = date_str[:10] if date_str else ""

        # 本文（HTML → そのまま保持、Claudeが変換）
        content_encoded = item.findtext(f"{{{ns['content']}}}encoded", "")
        # WordPressの改行変換
        content = content_encoded.replace("\r\n", "\n")

        excerpt = item.findtext(f"{{{ns['excerpt']}}}encoded", "")

        # カテゴリ・タグ
        categories = []
        tags = []
        for cat in item.findall("category"):
            domain = cat.get("domain", "")
            if domain == "category":
                categories.append(cat.text or "")
            elif domain == "post_tag":
                tags.append(cat.text or "")

        if not slug:
            slug = re.sub(r'[^a-z0-9]+', '-', title.lower()).strip('-')

        posts.append({
            "title": title,
            "slug": slug,
            "date": date,
            "category": ", ".join(categories) if categories else "",
            "tags": ", ".join(tags) if tags else "",
            "excerpt": excerpt or "",
            "content": content,
            "status": status,
        })

    # 日付降順
    posts.sort(key=lambda p: p.get("date", ""), reverse=True)
    return posts

# ── MCP Tools ──
def create_tools(project_dir):
    from claude_agent_sdk import tool, create_sdk_mcp_server
    data_file = project_dir / "site_data.json"
    config_file = project_dir / "config.json"
    history_file = project_dir / "history.json"

    @tool("get_site_data", "サイトの全データ（テンプレート情報含む）をJSON形式で取得", {})
    async def get_site_data(args):
        return {"content": [{"type": "text", "text": json.dumps(load_json(data_file, {}), ensure_ascii=False, indent=2)}]}
    @tool("get_deploy_config", "デプロイ設定を取得", {})
    async def get_deploy_config(args):
        return {"content": [{"type": "text", "text": json.dumps(load_json(config_file, {}), ensure_ascii=False)}]}
    @tool("save_deploy_config", "デプロイ設定を保存", {"project_name": str})
    async def save_deploy_config(args):
        c = load_json(config_file, {}); c["cf_project_name"] = args["project_name"]; save_json(config_file, c)
        return {"content": [{"type": "text", "text": f"保存: {args['project_name']}.pages.dev"}]}
    @tool("log_action", "操作を記録", {"action": str, "detail": str})
    async def log_action(args):
        h = load_json(history_file, [])
        h.append({"timestamp": datetime.now().isoformat(), "action": args["action"], "detail": args["detail"]})
        save_json(history_file, h)
        return {"content": [{"type": "text", "text": f"記録: {args['action']}"}]}
    return create_sdk_mcp_server(name="aiseed", version="1.0.0",
                                  tools=[get_site_data, get_deploy_config, save_deploy_config, log_action])

def build_system_prompt(output_dir, pages, context, wp_theme_ref=None, blog_posts=None, site_url="", seo_data=None):
    if not pages:
        pages = [{"filename": "index.html", "title": "トップページ", "description": "メインページ"}]
    page_list = "".join(f"  - {p.get('filename','index.html'):20s} … {p.get('title','無題')}（{p.get('description','')}）\n" for p in pages)

    # ── SEO / GA section ──
    seo = seo_data or {}
    has_user_seo = any(seo.get(k) for k in ["ga_id","gtm_id","meta_description","meta_keywords","og_image","favicon","structured_data_type","noindex_pages"])
    seo_parts = ["## SEO・アクセス解析"]
    if has_user_seo:
        seo_parts.append("以下はユーザーが設定した SEO 情報です。")
        if seo.get("ga_id"):
            seo_parts.append(f"- Google Analytics: 全ページの <head> 内に gtag.js を埋め込み。測定ID: {seo['ga_id']}")
        if seo.get("gtm_id"):
            seo_parts.append(f"- Google Tag Manager: 全ページの <head> と <body> 直後に GTM スニペット。ID: {seo['gtm_id']}")
        if seo.get("meta_description"):
            seo_parts.append(f"- サイト共通 meta description: \"{seo['meta_description']}\"（各ページでより具体的に上書き可）")
        if seo.get("meta_keywords"):
            seo_parts.append(f"- meta keywords: \"{seo['meta_keywords']}\"")
        if seo.get("og_image"):
            seo_parts.append(f"- OGP デフォルト画像: {seo['og_image']}（og:image に設定）")
        if seo.get("favicon"):
            seo_parts.append(f"- ファビコン: <link rel=\"icon\" href=\"{seo['favicon']}\"> を全ページに追加")
        sd_type = seo.get("structured_data_type","")
        if sd_type and sd_type != "なし":
            seo_parts.append(f"- 構造化データ: JSON-LD で schema.org/{sd_type} をトップページに埋め込み（site_dataの情報を使用）")
        if seo.get("noindex_pages"):
            seo_parts.append(f"- noindex 対象ページ: {seo['noindex_pages']}（該当ページに <meta name=\"robots\" content=\"noindex,nofollow\"> を追加）")
    # ユーザー入力の有無に関わらず、自動SEOベストプラクティスを常に適用
    seo_parts.append("")
    seo_parts.append("### 自動SEO最適化（常に適用）")
    seo_parts.append("ユーザーが SEO 設定を入力していなくても、以下を自動で適用してください：")
    seo_parts.append("- 各ページに固有の <title> タグ（「ページ名 | サイト名」形式）")
    seo_parts.append("- 各ページに固有の meta description（site_data の内容から自動生成。120文字程度）")
    seo_parts.append("- 全ページに <html lang=\"ja\"> を設定")
    seo_parts.append("- 全ページに <meta charset=\"UTF-8\"> と viewport メタタグ")
    seo_parts.append("- 見出しタグの適切な階層構造（h1 は各ページ1つ、h2→h3 の順序）")
    seo_parts.append("- 全 img タグに意味のある alt 属性（装飾画像は alt=\"\"）")
    seo_parts.append("- 全 a タグに適切なリンクテキスト（「こちら」ではなく具体的な文言）")
    seo_parts.append("- canonical タグ（サイトURLが設定されている場合）")
    if not seo.get("structured_data_type") or seo.get("structured_data_type") == "":
        seo_parts.append("- JSON-LD 構造化データを site_data の内容から自動推測して埋め込み（Organization / LocalBusiness 等）")
    if not seo.get("ga_id"):
        seo_parts.append("- GA 測定ID 未設定のため gtag.js は埋め込まない。ただし <!-- Google Analytics --> コメントを <head> 内に残し、後から追加しやすくする")
    seo_section = "\n".join(seo_parts)

    wp_ref_section = ""
    if wp_theme_ref and wp_theme_ref.get("name"):
        tags = ", ".join(wp_theme_ref.get("tags",[])) if wp_theme_ref.get("tags") else ""
        wp_ref_section = f"""
## デザイン参照: WordPress テーマ「{wp_theme_ref['name']}」
ユーザーがこのWordPressテーマのデザインを参考にしたいと選択しました。
WordPressは使いません。pure HTML/CSS/JS で、このテーマの雰囲気・レイアウト・配色を参考にしてください。
- テーマ名: {wp_theme_ref['name']}
- スクリーンショット: {wp_theme_ref.get('screenshot_url','')}
- 説明: {wp_theme_ref.get('description','')}
- タグ: {tags}
- プレビュー: {wp_theme_ref.get('preview_url','')}
このテーマのデザイン要素（レイアウト構成、カラースキーム、タイポグラフィの雰囲気、セクションの配置）を参考に、
pure HTML/CSS/JS でオリジナルのサイトを生成してください。テーマのコードをコピーするのではなく、
デザインの方向性を参考にする形です。"""

    return f"""{context}

## ツール
- get_site_data: サイトの全データ取得（pages配列にページ構成も含む）
- get_deploy_config / save_deploy_config: デプロイ設定
- log_action: 操作記録
- Write / Edit / Read / Bash: ファイル操作

## 出力先（複数ページ構成）
{output_dir}/ 以下に以下のファイルを生成:
  - css/style.css   … 共通スタイルシート
{page_list}
ユーザーが定義したページ構成に従ってください。
{wp_ref_section}
{seo_section}
## データ不足時の対応
- データが空欄・未入力の項目がある場合は、テンプレートに合った自然なプレースホルダーテキストを使用してサイトを生成してください。
- データが不足していてもビルドを中断せず、必ずファイルを出力してください。

## 画像の取り扱い
- 画像は digiKam で管理されており、images/ ディレクトリに最適化済みの WebP で配置されています
- site_dataの各フィールドで "images/xxx.webp" のようなパスが指定されている場合、その画像を使用してください
- 複数画像は "images/a.webp,images/b.webp" のカンマ区切り形式です
- 画像が未選択の項目にはプレースホルダーを使わず、そのセクションをテキストのみで構成してください
- img タグには必ず alt 属性を設定してください（digiKam のキャプション情報が site_data に含まれる場合はそれを使用）

## 複数ページ共通ルール
1. 全ページで共通のヘッダー（ナビゲーション）とフッターを持つ
2. ナビは相対パスリンク（./about.html 等）
3. 共通CSSは css/style.css に分離。ページ固有は <style> タグ
4. 全ページに OGPタグ、meta description{f' (og:url は {site_url} をベースに設定)' if site_url else ''}
5. レスポンシブ・モバイルファースト
6. セマンティックHTML5、日本語
7. sitemap.xml と robots.txt はシステムが自動生成するのでClaudeは生成しない

日本語で応答してください。"""

# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
#  メインアプリ
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

def main(page: ft.Page):
    page.title = "aiseed web creator"
    page.theme_mode = ft.ThemeMode.DARK
    page.bgcolor = "#141418"
    page.padding = 0
    page.window.width = 1100
    page.window.height = 800

    # ── State ──
    current_template = {"ref": None}  # mutable container
    current_project_dir = {"ref": None}
    data = {}
    config = load_json(CONFIG_FILE, {})
    is_building = False
    log_list = ft.ListView(expand=True, spacing=2, auto_scroll=True)
    content_area = ft.Column(expand=True)

    # デフォルトテンプレート構造（テンプレートなしプロジェクト用）
    DEFAULT_TPL = {
        "template_id": "_default", "template_name": "カスタム",
        "icon": "🌐",
        "theme": {"dark":"#141418","mid":"#1e1e2a","accent":"#6c8ee0","green":"#4a9",
                  "text":"#e0e0e0","text2":"#888","surface":"#1e1e2a","border":"#333"},
        "data_sections": [], "default_data": {},
        "default_pages": [{"filename": "index.html", "title": "トップ", "description": "メインページ"}],
        "site_styles": [], "color_themes": [], "system_prompt_context": "",
    }

    def C(key):
        t = current_template["ref"]
        if t and "theme" in t: return t["theme"].get(key, "#888")
        return DEFAULT_TPL["theme"].get(key, "#888")

    def add_log(text, color=None):
        log_list.controls.append(ft.Text(f"[{datetime.now():%H:%M:%S}] {text}", size=12,
            color=color or C("text2"), selectable=True))
        page.update()

    # ━━━ Start screen ━━━
    def show_start_screen():
        content_area.controls.clear()

        # 新規プロジェクト作成フォーム
        proj_name = ft.TextField(label="プロジェクト名", hint_text="例: my-cafe-site",
            border_color=C("border"), focused_border_color=C("accent"),
            bgcolor=C("surface"), text_style=ft.TextStyle(color=C("text"), size=14),
            label_style=ft.TextStyle(color=C("text2"), size=12), border_radius=8, expand=True)

        def _create(e):
            name = proj_name.value.strip().replace(" ", "-").lower()
            if not name: return
            proj_dir = PROJECTS_DIR / name
            proj_dir.mkdir(parents=True, exist_ok=True)
            (proj_dir / "output").mkdir(exist_ok=True)
            d = {"pages": list(DEFAULT_TPL["default_pages"]),
                 "site": {"style": "", "color_theme": "", "extra_request": ""}}
            save_json(proj_dir / "site_data.json", d)
            load_project(proj_dir)

        # 既存プロジェクト
        existing = []
        if PROJECTS_DIR.exists():
            for d in sorted(PROJECTS_DIR.iterdir()):
                if not d.is_dir(): continue
                df = d / "site_data.json"
                if df.exists():
                    def _open(e, path=d):
                        load_project(path)
                    existing.append(ft.Container(
                        content=ft.Row([
                            ft.Icon(ft.Icons.FOLDER_OUTLINED, color=C("accent"), size=20),
                            ft.Text(d.name, size=14, weight=ft.FontWeight.W_600, color=C("text"), expand=True),
                        ], spacing=10),
                        bgcolor=C("surface"), border_radius=8, padding=ft.Padding.all(14),
                        border=ft.Border.all(1, C("border")), on_click=_open, ink=True,
                    ))

        content_area.controls.append(ft.Container(
            content=ft.Column([
                ft.Container(height=40),
                ft.Text("aiseed web creator", size=28, weight=ft.FontWeight.W_700, color=C("text"),
                         text_align=ft.TextAlign.CENTER),
                ft.Container(height=32),
                # 新規作成
                ft.Text("新規プロジェクト", size=14, weight=ft.FontWeight.W_600, color=C("text")),
                ft.Container(height=8),
                ft.Row([
                    proj_name,
                    ft.Button(content=ft.Text("作成"), bgcolor=C("accent"),
                        color="white", height=44, on_click=_create),
                ], spacing=8),
                ft.Container(height=32),
                # 既存プロジェクト
                *([ ft.Text("既存プロジェクト", size=14, weight=ft.FontWeight.W_600, color=C("text")),
                    ft.Container(height=8),
                    *existing ] if existing else []),
            ], horizontal_alignment=ft.CrossAxisAlignment.CENTER,
               scroll=ft.ScrollMode.AUTO, width=500),
            expand=True, padding=ft.Padding.all(40),
            alignment=ft.Alignment.TOP_CENTER,
        ))
        page.update()

    def load_project(proj_dir):
        nonlocal data, is_building
        current_project_dir["ref"] = proj_dir
        data_file = proj_dir / "site_data.json"
        data.clear()
        data.update(load_json(data_file, {}))

        # テンプレートがあれば読む、なければデフォルト
        tpl = None
        local_tpl = proj_dir / "template.json"
        if local_tpl.exists():
            tpl = load_json(local_tpl)
        else:
            tpl_id = data.get("_template_id", "")
            if tpl_id:
                for f in TEMPLATES_DIR.glob("*.json"):
                    t = json.loads(f.read_text("utf-8"))
                    if t.get("template_id") == tpl_id:
                        tpl = t; break
                if tpl:
                    save_json(local_tpl, tpl)
        if not tpl:
            tpl = dict(DEFAULT_TPL)
        current_template["ref"] = tpl
        is_building = False
        show_editor(proj_dir, tpl, initial_tab=1)

    # ━━━ Editor UI (dynamic from template) ━━━
    def show_editor(proj_dir, tpl, initial_tab=0):
        content_area.controls.clear()
        output_dir = proj_dir / "output"
        site_file = output_dir / "index.html"
        theme = tpl["theme"]

        def _field(lbl, val="", hint="", multiline=False, expand=False):
            return ft.TextField(label=lbl, value=val, hint_text=hint, multiline=multiline,
                min_lines=3 if multiline else 1, max_lines=6 if multiline else 1,
                border_color=theme["border"], focused_border_color=theme["accent"],
                label_style=ft.TextStyle(color=theme["text2"], size=12),
                text_style=ft.TextStyle(color=theme["text"], size=13),
                bgcolor=theme["surface"], border_radius=8,
                content_padding=ft.Padding.symmetric(horizontal=12, vertical=10), expand=expand)

        def _sec(title, controls):
            return ft.Container(content=ft.Column([
                ft.Text(title, size=13, weight=ft.FontWeight.W_700, color=theme["accent"]),
                ft.Divider(height=1, color=theme["border"]), *controls
            ], spacing=10), padding=ft.Padding.only(bottom=16))

        # ── Dynamic form generation ──
        field_refs = {}  # section_id -> {key: widget}
        list_containers = {}  # section_id -> ft.Column

        def _make_widget(f, val, theme, expand=False):
            """フィールド定義からウィジェットを生成（date/datetime/markdown対応）"""
            ftype = f.get("type", "")
            if ftype == "checkbox":
                return ft.Checkbox(label=f["label"], value=bool(val),
                    check_color=theme["accent"], active_color=theme["accent"])
            elif ftype == "date":
                # 日付フィールド: TextField + DatePicker
                tf = _field(f["label"], str(val) if val else "", f.get("hint","今日の日付"), expand=expand)
                def _pick_date(e, tf=tf):
                    def _on_pick(e2):
                        if e2.control.value:
                            tf.value = e2.control.value.strftime("%Y-%m-%d")
                            page.update()
                    dp = ft.DatePicker(on_change=_on_pick)
                    page.overlay.append(dp)
                    dp.open = True
                    page.update()
                return ft.Row([tf, ft.IconButton(icon=ft.Icons.CALENDAR_MONTH,
                    icon_color=theme["accent"], icon_size=20, on_click=_pick_date)], spacing=4, expand=expand)
            elif ftype == "datetime":
                tf = _field(f["label"], str(val) if val else "", f.get("hint","2026-04-01 10:00"), expand=expand)
                def _pick_dt(e, tf=tf):
                    def _on_pick(e2):
                        if e2.control.value:
                            tf.value = e2.control.value.strftime("%Y-%m-%d") + " " + (tf.value.split(" ")[-1] if " " in tf.value else "10:00")
                            page.update()
                    dp = ft.DatePicker(on_change=_on_pick)
                    page.overlay.append(dp)
                    dp.open = True
                    page.update()
                return ft.Row([tf, ft.IconButton(icon=ft.Icons.CALENDAR_MONTH,
                    icon_color=theme["accent"], icon_size=20, on_click=_pick_dt)], spacing=4, expand=expand)
            elif ftype == "image":
                # 画像フィールド: digiKam から選択 + プレビュー
                img_path_field = ft.TextField(value=str(val) if val else "", visible=False)
                img_preview = ft.Image(src=str(val) if val else "", width=160, height=120,
                    fit=ft.ImageFit.COVER, border_radius=8, visible=bool(val))
                img_label = ft.Text(
                    os.path.basename(str(val)) if val else "digiKam から選択",
                    size=11, color=theme["text2"], max_lines=1, overflow=ft.TextOverflow.ELLIPSIS)
                multiple = f.get("multiple", False)

                def _open_dk(e, ipf=img_path_field, ip=img_preview, il=img_label, mult=multiple):
                    def _on_dk_select(paths, dk_images):
                        if mult:
                            ipf.value = ",".join(paths)
                            ip.src = str(output_dir / paths[0])
                            ip.visible = True
                            il.value = f"{len(paths)}枚選択済み"
                            # 全画像のキャプションを保存
                            captions = [im.get("caption", "") for im in dk_images if im.get("caption")]
                            if captions:
                                ipf.data = captions
                        else:
                            ipf.value = paths[0]
                            ip.src = str(output_dir / paths[0])
                            ip.visible = True
                            il.value = os.path.basename(paths[0])
                            if dk_images and dk_images[0].get("caption"):
                                ipf.data = dk_images[0]["caption"]
                        page.update()
                    open_digikam_browser(page, theme, output_dir, mult, _on_dk_select)
                dk_btn = ft.IconButton(icon=ft.Icons.PHOTO_LIBRARY,
                    icon_color=theme["accent"], icon_size=24, tooltip="digiKam から選択",
                    on_click=_open_dk)
                def _clear_img(e, ipf=img_path_field, ip=img_preview, il=img_label):
                    ipf.value = ""; ip.visible = False; il.value = "digiKam から選択"; page.update()
                clear_btn = ft.IconButton(icon=ft.Icons.CLEAR, icon_color=theme["text2"],
                    icon_size=16, tooltip="クリア", on_click=_clear_img)
                return ft.Column([
                    ft.Text(f["label"], size=12, color=theme["text2"]),
                    img_preview,
                    ft.Row([dk_btn, il, clear_btn], spacing=4),
                    img_path_field,
                ], spacing=4, expand=expand)
            elif ftype == "markdown":
                # マークダウンエディタ: 大きめテキストエリア + プレビュートグル
                tf = ft.TextField(label=f["label"], value=str(val) if val else "",
                    hint_text=f.get("hint","マークダウン記法で記述できます"),
                    multiline=True, min_lines=8, max_lines=20,
                    border_color=theme["border"], focused_border_color=theme["accent"],
                    label_style=ft.TextStyle(color=theme["text2"], size=12),
                    text_style=ft.TextStyle(color=theme["text"], size=13, font_family="monospace"),
                    bgcolor=theme["surface"], border_radius=8,
                    content_padding=ft.Padding.symmetric(horizontal=12, vertical=10), expand=expand)
                md_preview = ft.Markdown(value="", selectable=True,
                    extension_set=ft.MarkdownExtensionSet.GITHUB_WEB, expand=expand)
                md_container = ft.Container(content=md_preview, bgcolor=theme["surface"],
                    border_radius=8, padding=ft.Padding.all(12), border=ft.Border.all(1, theme["border"]),
                    visible=False, expand=expand)
                def _toggle_preview(e, tf=tf, md_preview=md_preview, mc=md_container):
                    mc.visible = not mc.visible
                    if mc.visible:
                        md_preview.value = tf.value or "*プレビューする内容がありません*"
                    page.update()
                preview_btn = ft.TextButton(content=ft.Text("👁 プレビュー", size=11, color=theme["text2"]),
                    on_click=_toggle_preview)
                return ft.Column([ft.Row([ft.Text(f["label"], size=12, color=theme["text2"]), preview_btn],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN), tf, md_container], spacing=4, expand=expand)
            elif "choices" in f:
                return ft.Dropdown(label=f["label"], value=str(val) if val else f["choices"][0],
                    options=[ft.dropdown.Option(c) for c in f["choices"]],
                    border_color=theme["border"], bgcolor=theme["surface"],
                    text_style=ft.TextStyle(color=theme["text"], size=13),
                    label_style=ft.TextStyle(color=theme["text2"], size=12),
                    width=250, border_radius=8)
            else:
                return _field(f["label"], str(val) if val else "", f.get("hint",""), f.get("multiline",False), expand=expand)

        def _get_widget_value(w):
            """ウィジェットから値を取得（Rowラップ等を考慮）"""
            if isinstance(w, ft.Row) and w.controls:
                # date/datetime: Row[TextField, IconButton]
                return w.controls[0].value if hasattr(w.controls[0], 'value') else ""
            elif isinstance(w, ft.Column) and len(w.controls) >= 2:
                # image: Column[Text, Image, Row, TextField(hidden)] — last control is hidden TextField
                last = w.controls[-1]
                if isinstance(last, ft.TextField) and not last.visible:
                    return last.value or ""
                # markdown: Column[Row, TextField, Container]
                return w.controls[1].value if hasattr(w.controls[1], 'value') else ""
            elif hasattr(w, 'value'):
                return w.value
            return ""

        # ── プラグインの data_sections をマージ ──
        all_sections = list(tpl.get("data_sections", []))
        plugins_dir = proj_dir / "plugins"
        _loaded_plugins = []
        if plugins_dir.exists():
            for pd in sorted(plugins_dir.iterdir()):
                pj = pd / "plugin.json"
                if pj.exists():
                    try:
                        pdata = json.loads(pj.read_text("utf-8"))
                        _loaded_plugins.append(pdata)
                        for ps in pdata.get("data_sections", []):
                            # 重複チェック
                            if not any(s["id"] == ps["id"] for s in all_sections):
                                all_sections.append(ps)
                    except Exception:
                        pass
        # グローバル plugins/ もチェック
        global_plugins_dir = BASE_DIR / "plugins"
        if global_plugins_dir.exists() and global_plugins_dir != plugins_dir:
            for pd in sorted(global_plugins_dir.iterdir()):
                pj = pd / "plugin.json"
                if pj.exists():
                    try:
                        pdata = json.loads(pj.read_text("utf-8"))
                        if not any(lp.get("plugin_id") == pdata.get("plugin_id") for lp in _loaded_plugins):
                            _loaded_plugins.append(pdata)
                            for ps in pdata.get("data_sections", []):
                                if not any(s["id"] == ps["id"] for s in all_sections):
                                    all_sections.append(ps)
                    except Exception:
                        pass

        sections_ui = []
        for sec in all_sections:
            sid = sec["id"]
            if sec["type"] == "fields":
                refs = {}
                controls = []
                for f in sec["fields"]:
                    k = f["key"]
                    val = data.get(sid, {}).get(k, f.get("default", ""))
                    w = _make_widget(f, val, theme)
                    refs[k] = w
                    controls.append(w)
                field_refs[sid] = refs
                sections_ui.append(_sec(sec["title"], controls))

            elif sec["type"] == "list":
                lc = ft.Column(spacing=6)
                list_containers[sid] = lc

                def _rebuild_list(sid=sid, lc=lc, sec=sec):
                    lc.controls.clear()
                    items = data.get(sid, [])
                    for i, item in enumerate(items):
                        idx = i
                        def _del(e, sid=sid, idx=idx):
                            data[sid].pop(idx)
                            save_json(proj_dir / "site_data.json", data)
                            _rebuild_list(sid, list_containers[sid], sec)
                            page.update()
                        def _edit(e, sid=sid, idx=idx, sec=sec):
                            _open_edit_dlg(sid, idx, sec)
                        title = item.get(sec.get("item_label_key","name"), "?")
                        sub_tpl = sec.get("item_subtitle_template","")
                        try: sub = sub_tpl.format(**{k: item.get(k,"") for k in [f["key"] for f in sec["fields"]]})
                        except: sub = ""
                        # 日付があれば表示
                        date_val = ""
                        for f in sec["fields"]:
                            if f.get("type") in ("date","datetime") and item.get(f["key"]):
                                date_val = f"📅 {item[f['key']]}  "
                                break
                        lc.controls.append(ft.Container(
                            content=ft.Row([ft.Column([
                                ft.Text(f"{date_val}{title}", size=13, weight=ft.FontWeight.W_600, color=theme["text"]),
                                ft.Text(sub, size=11, color=theme["text2"]),
                            ], expand=True, spacing=2),
                            ft.Row([
                                ft.IconButton(icon=ft.Icons.EDIT_OUTLINED, icon_color=theme["text2"], icon_size=16, on_click=_edit),
                                ft.IconButton(icon=ft.Icons.DELETE_OUTLINE, icon_color=theme["text2"], icon_size=16, on_click=_del),
                            ], spacing=0)]),
                            bgcolor=theme["surface"], border_radius=8, padding=ft.Padding.all(10),
                            border=ft.Border.all(1, theme["border"])))

                _rebuild_list()

                # 追加/編集ダイアログ生成
                def _make_item_dlg(sid, sec, lc, edit_idx=None):
                    """追加 or 編集ダイアログを生成"""
                    existing = data.get(sid, [])[edit_idx] if edit_idx is not None else {}
                    is_edit = edit_idx is not None
                    dlg_fields = {}
                    dlg_controls = []
                    for f in sec["fields"]:
                        val = existing.get(f["key"], f.get("default","")) if is_edit else ""
                        w = _make_widget(f, val, theme, expand=True)
                        dlg_fields[f["key"]] = w
                        dlg_controls.append(w)

                    def _save(e):
                        item = {}
                        for f in sec["fields"]:
                            item[f["key"]] = _get_widget_value(dlg_fields[f["key"]])
                        label_key = sec.get("item_label_key","name")
                        if not item.get(label_key,""): return
                        if is_edit:
                            data[sid][edit_idx] = item
                        else:
                            data.setdefault(sid, []).append(item)
                        save_json(proj_dir / "site_data.json", data)
                        _rebuild_list(sid, list_containers[sid], sec)
                        action = "更新" if is_edit else "追加"
                        add_log(f"✅ {action}: {item.get(label_key,'')}", theme["green"])
                        dlg.open = False; page.update()

                    title_text = f"{sec['title']}を{'編集' if is_edit else '追加'}"
                    h = min(len(sec["fields"])*65, 500)
                    # markdown フィールドがあればダイアログを大きく
                    if any(f.get("type")=="markdown" for f in sec["fields"]): h = min(h + 200, 600)

                    dlg = ft.AlertDialog(
                        title=ft.Text(title_text, size=16, weight=ft.FontWeight.W_600),
                        content=ft.Container(width=520, content=ft.Column(dlg_controls, spacing=10,
                            scroll=ft.ScrollMode.AUTO, height=h)),
                        actions=[
                            ft.TextButton(content=ft.Text("キャンセル"),
                                on_click=lambda e: (setattr(dlg,'open',False), page.update())),
                            ft.Button(content=ft.Text("保存" if is_edit else "追加"),
                                bgcolor=theme["accent"], color="white", on_click=_save)])
                    return dlg

                def _open_add_dlg(e, sid=sid, sec=sec, lc=lc):
                    dlg = _make_item_dlg(sid, sec, lc)
                    page.overlay.append(dlg); dlg.open = True; page.update()

                def _open_edit_dlg(sid, idx, sec):
                    dlg = _make_item_dlg(sid, sec, list_containers[sid], edit_idx=idx)
                    page.overlay.append(dlg); dlg.open = True; page.update()

                # digiKam 一括インポートボタン（画像フィールドを持つリストのみ）
                has_photo_field = any(f.get("type") == "image" and not f.get("multiple") for f in sec["fields"])
                list_btns = [ft.Button(content=ft.Text(f"＋ {sec['title']}を追加"),
                    bgcolor=theme["surface"], color=theme["text"], on_click=_open_add_dlg)]

                if has_photo_field:
                    def _dk_bulk_import(e, sid=sid, sec=sec, lc=lc):
                        """digiKam から複数写真を選択し、各画像をリストアイテムとして一括追加"""
                        def _on_bulk_select(paths, dk_images):
                            # digiKam メタデータからギャラリーアイテムを自動生成
                            db_path_str = load_json(CONFIG_FILE, {}).get("digikam_db_path", "") or os.environ.get("DIGIKAM_DB_HINT", "")
                            db_path = dkb.find_digikam_db(db_path_str)
                            if db_path:
                                gallery_items = dkb.export_for_gallery(db_path, [im["id"] for im in dk_images])
                            else:
                                gallery_items = [{"caption": im.get("caption", im["name"]), "tags": ", ".join(im.get("tags", []))} for im in dk_images]
                            # パスを対応付けてデータに追加
                            photo_key = next((f["key"] for f in sec["fields"] if f.get("type") == "image" and not f.get("multiple")), "photo")
                            for i, path in enumerate(paths):
                                if i < len(gallery_items):
                                    item = gallery_items[i]
                                    item[photo_key] = path
                                    # _source_path と _image_id は内部用なので削除
                                    item.pop("_source_path", None)
                                    item.pop("_image_id", None)
                                else:
                                    item = {photo_key: path}
                                # sec のフィールドにないキーは除去
                                valid_keys = {f["key"] for f in sec["fields"]}
                                item = {k: v for k, v in item.items() if k in valid_keys}
                                data.setdefault(sid, []).append(item)
                            save_json(proj_dir / "site_data.json", data)
                            _rebuild_list(sid, list_containers[sid], sec)
                            add_log(f"📸 digiKam から {len(paths)}枚を一括インポート", theme["green"])
                            page.update()
                        open_digikam_browser(page, theme, output_dir, True, _on_bulk_select)

                    list_btns.append(ft.Button(
                        content=ft.Row([ft.Icon(ft.Icons.PHOTO_LIBRARY, size=16), ft.Text("digiKam 一括インポート")], spacing=4),
                        bgcolor=theme["accent"], color="white", on_click=_dk_bulk_import))

                # WordPress XML インポートボタン（blog セクションのみ）
                if sid == "blog":
                    wp_picker = ft.FilePicker()
                    page.overlay.append(wp_picker)
                    def _wp_import(e, sid=sid, sec=sec, lc=lc, picker=wp_picker):
                        async def _do():
                            files = await picker.pick_files(
                                dialog_title="WordPress XMLファイルを選択",
                                allowed_extensions=["xml"])
                            if not files: return
                            try:
                                posts = import_wordpress_xml(files[0].path)
                                if not posts:
                                    add_log("⚠ 記事が見つかりません", "#eab308"); return
                                existing = data.get(sid, [])
                                existing_slugs = {p.get("slug") for p in existing}
                                added = 0
                                for p in posts:
                                    if p["slug"] not in existing_slugs:
                                        existing.append(p)
                                        added += 1
                                data[sid] = existing
                                save_json(proj_dir / "site_data.json", data)
                                _rebuild_list(sid, list_containers[sid], sec)
                                add_log(f"✅ WordPress インポート: {added}件追加（{len(posts)}件中）", theme["green"])
                            except Exception as ex:
                                add_log(f"❌ インポートエラー: {ex}", "#ef4444")
                            page.update()
                        page.run_task(_do)
                    list_btns.append(ft.Button(
                        content=ft.Row([ft.Icon(ft.Icons.UPLOAD_FILE, size=16), ft.Text("WordPress インポート")], spacing=4),
                        bgcolor=theme["surface"], color=theme["text"], on_click=_wp_import))

                sections_ui.append(_sec(sec["title"], [lc, ft.Row(list_btns, spacing=8, wrap=True)]))

        # ── Pages UI ──
        page_cards = ft.Column(spacing=6)
        def _rebuild_pages():
            page_cards.controls.clear()
            for i, pg in enumerate(data.get("pages",[])):
                idx=i
                def _del_pg(e, idx=idx):
                    data["pages"].pop(idx); save_json(proj_dir/"site_data.json",data); _rebuild_pages(); page.update()
                page_cards.controls.append(ft.Container(
                    content=ft.Row([
                        ft.Container(content=ft.Text(f"{i+1}",size=11,color=theme["text2"]),
                            width=24,height=24,border_radius=12,bgcolor=theme["border"],alignment=ft.Alignment.CENTER),
                        ft.Column([
                            ft.Text(f"{pg['title']}  ({pg['filename']})",size=13,weight=ft.FontWeight.W_600,color=theme["text"]),
                            ft.Text(pg.get("description",""),size=11,color=theme["text2"]),
                        ],expand=True,spacing=2),
                        ft.IconButton(icon=ft.Icons.DELETE_OUTLINE,icon_color=theme["text2"],icon_size=16,on_click=_del_pg),
                    ],spacing=8),bgcolor=theme["surface"],border_radius=8,
                    padding=ft.Padding.symmetric(horizontal=12,vertical=8),border=ft.Border.all(1,theme["border"])))
        _rebuild_pages()

        pg_fn=_field("ファイル名",hint="例: gallery.html"); pg_title=_field("タイトル"); pg_desc=_field("内容の説明")
        pg_dlg=ft.AlertDialog(title=ft.Text("ページ追加"),
            content=ft.Container(width=400,content=ft.Column([pg_fn,pg_title,pg_desc],spacing=10,height=200)),
            actions=[ft.TextButton(content=ft.Text("キャンセル"),on_click=lambda e:(setattr(pg_dlg,'open',False),page.update())),
                     ft.Button(content=ft.Text("追加"),bgcolor=theme["accent"],color="white",
                        on_click=lambda e:_add_page())])
        def _add_page():
            fn=pg_fn.value.strip(); t=pg_title.value.strip()
            if not fn or not t: return
            if not fn.endswith(".html"): fn+=".html"
            data.setdefault("pages",[]).append({"filename":fn,"title":t,"description":pg_desc.value})
            save_json(proj_dir/"site_data.json",data); _rebuild_pages()
            pg_fn.value="";pg_title.value="";pg_desc.value=""; pg_dlg.open=False; page.update()

        # ── Site settings ──
        st = data.get("site",{})
        s_url=_field("サイトURL",st.get("url",""),"例: https://example.com（サイトマップ・OGP生成に使用）",expand=True)
        s_style=ft.Dropdown(label="デザイン",value=st.get("style",""),
            options=[ft.dropdown.Option(s) for s in tpl.get("site_styles",["デフォルト"])],
            border_color=theme["border"],bgcolor=theme["surface"],text_style=ft.TextStyle(color=theme["text"],size=13),
            label_style=ft.TextStyle(color=theme["text2"],size=12),width=220,border_radius=8)
        s_color=ft.Dropdown(label="カラーテーマ",value=st.get("color_theme",""),
            options=[ft.dropdown.Option(c) for c in tpl.get("color_themes",["デフォルト"])],
            border_color=theme["border"],bgcolor=theme["surface"],text_style=ft.TextStyle(color=theme["text"],size=13),
            label_style=ft.TextStyle(color=theme["text2"],size=12),width=220,border_radius=8)
        s_extra=_field("追加リクエスト",st.get("extra_request",""),"自由にリクエスト",multiline=True)

        # ── WordPress Theme Browser ──
        wp_search=ft.TextField(label="WPテーマ検索",hint_text="例: farm, restaurant, business",
            border_color=theme["border"],focused_border_color=theme["accent"],
            bgcolor=theme["surface"],text_style=ft.TextStyle(color=theme["text"],size=13),
            label_style=ft.TextStyle(color=theme["text2"],size=12),border_radius=8,expand=True,
            on_submit=lambda e:_search_wp_themes(e))
        wp_results=ft.Column(spacing=8)
        wp_selected_info=ft.Text(
            f"選択中: {data.get('wp_theme_ref',{}).get('name','なし')}" if data.get('wp_theme_ref') else "テーマ未選択（検索してデザイン参考を選べます）",
            size=12,color=theme["text2"])

        def _search_wp_themes(e):
            q=wp_search.value.strip()
            if not q: return
            wp_results.controls.clear()
            wp_results.controls.append(ft.Text("検索中...",size=12,color=theme["text2"]))
            page.update()
            def _fetch():
                try:
                    url=f"https://api.wordpress.org/themes/info/1.2/?action=query_themes&request[search]={q}&request[per_page]=12"
                    r=requests.get(url,timeout=15)
                    themes=r.json().get("themes",[]) if r.ok else []
                    wp_results.controls.clear()
                    if not themes:
                        wp_results.controls.append(ft.Text("テーマが見つかりませんでした",size=12,color=theme["text2"]))
                        page.update(); return
                    # グリッド表示
                    row_items=[]
                    for t in themes[:12]:
                        screenshot=t.get("screenshot_url","")
                        name=t.get("name","")
                        slug=t.get("slug","")
                        desc=t.get("description","")[:100]
                        tags=", ".join(list(t.get("tags",{}).values())[:5]) if isinstance(t.get("tags"),dict) else ""
                        def _select_theme(e, t=t):
                            ref={"name":t.get("name",""),"slug":t.get("slug",""),
                                 "screenshot_url":t.get("screenshot_url",""),
                                 "description":t.get("description","")[:300],
                                 "tags":list(t.get("tags",{}).values())[:10] if isinstance(t.get("tags"),dict) else [],
                                 "homepage":t.get("homepage",""),
                                 "preview_url":t.get("preview_url","")}
                            data["wp_theme_ref"]=ref
                            save_json(proj_dir/"site_data.json",data)
                            wp_selected_info.value=f"✅ 選択: {ref['name']}（Claudeがこのデザインを参考にします）"
                            wp_selected_info.color=theme["green"]
                            add_log(f"🎨 WPテーマ参照: {ref['name']}",theme["green"])
                            page.update()
                        card=ft.Container(
                            content=ft.Column([
                                ft.Image(src=screenshot,width=200,height=150,fit=ft.ImageFit.COVER,
                                    border_radius=ft.border_radius.only(top_left=8,top_right=8)) if screenshot else ft.Container(height=150,bgcolor=theme["border"]),
                                ft.Container(content=ft.Column([
                                    ft.Text(name,size=12,weight=ft.FontWeight.W_600,color=theme["text"],
                                        max_lines=1,overflow=ft.TextOverflow.ELLIPSIS),
                                    ft.Text(tags[:40] if tags else desc[:40],size=10,color=theme["text2"],
                                        max_lines=1,overflow=ft.TextOverflow.ELLIPSIS),
                                ],spacing=2),padding=ft.Padding.symmetric(horizontal=8,vertical=6)),
                            ],spacing=0),
                            width=210,border_radius=8,bgcolor=theme["surface"],
                            border=ft.Border.all(1,theme["border"]),
                            on_click=_select_theme,ink=True)
                        row_items.append(card)
                    wp_results.controls.append(ft.Row(row_items,wrap=True,spacing=10,run_spacing=10))
                except Exception as ex:
                    wp_results.controls.clear()
                    wp_results.controls.append(ft.Text(f"エラー: {ex}",size=12,color="#ef4444"))
                page.update()
            threading.Thread(target=_fetch,daemon=True).start()

        def _clear_wp_theme(e):
            data.pop("wp_theme_ref",None)
            save_json(proj_dir/"site_data.json",data)
            wp_selected_info.value="テーマ未選択"
            wp_selected_info.color=theme["text2"]
            page.update()

        # ── Save ──
        def save_data(e=None):
            for sid, refs in field_refs.items():
                sec_data = {}
                for k, w in refs.items():
                    sec_data[k] = _get_widget_value(w)
                data[sid] = sec_data
            data["site"] = {"url":s_url.value.strip(),"style":s_style.value,"color_theme":s_color.value,"extra_request":s_extra.value}
            save_json(proj_dir / "site_data.json", data)
            add_log("✅ 保存しました", theme["green"])
            sb = ft.SnackBar(content=ft.Text("保存しました"), bgcolor=theme["green"])
            page.overlay.append(sb); sb.open=True; page.update()

        # ── Data Tab ──
        tab_data = ft.Container(content=ft.Column([
            *sections_ui,
            _sec("ページ構成",[
                ft.Text("生成するHTMLページを自由に追加・削除",size=11,color=theme["text2"]),
                page_cards,
                ft.Button(content=ft.Text("＋ ページ追加"),bgcolor=theme["surface"],color=theme["text"],
                    on_click=lambda e:(page.overlay.append(pg_dlg),setattr(pg_dlg,'open',True),page.update()))]),
            _sec("デザイン参照（WordPressテーマ）",[
                ft.Text("世界中のデザイナーが作ったWPテーマからデザインの参考を選べます（WordPress自体は不要）",
                    size=11,color=theme["text2"]),
                wp_selected_info,
                ft.Row([wp_search,
                    ft.IconButton(icon=ft.Icons.SEARCH,icon_color=theme["accent"],on_click=_search_wp_themes),
                    ft.TextButton(content=ft.Text("クリア",size=11),on_click=_clear_wp_theme),
                ],spacing=4),
                wp_results]),
            _sec("サイト設定",[s_url,ft.Row([s_style,s_color],spacing=12),s_extra]),
            ft.Container(content=ft.Button(content=ft.Text("💾 保存"),
                bgcolor=theme["accent"],color="white",width=200,height=44,on_click=save_data),
                alignment=ft.Alignment.CENTER,padding=ft.Padding.symmetric(vertical=16)),
        ],spacing=6,scroll=ft.ScrollMode.AUTO),expand=True,padding=ft.Padding.all(20))

        # ── Build Tab ──
        chat_input=ft.TextField(hint_text="修正指示を入力...",border_color=theme["border"],
            focused_border_color=theme["accent"],bgcolor=theme["surface"],
            text_style=ft.TextStyle(color=theme["text"],size=13),border_radius=8,expand=True,
            on_submit=lambda e:send_msg(e))
        build_prog=ft.ProgressBar(visible=False,color=theme["accent"],bgcolor=theme["border"])

        def _agent(prompt,initial=False):
            nonlocal is_building
            async def _run():
                nonlocal is_building
                try:
                    from claude_agent_sdk import ClaudeSDKClient,ClaudeAgentOptions,AssistantMessage,ResultMessage,TextBlock,ToolUseBlock
                    srv=create_tools(proj_dir)
                    # プラグイン指示を system_prompt_context に追加
                    _ctx = tpl.get("system_prompt_context","")
                    for _plg in _loaded_plugins:
                        instr = _plg.get("instructions","")
                        if instr:
                            _ctx += f"\n\n## プラグイン: {_plg.get('plugin_name','')}\n{instr}"
                    sys_prompt=build_system_prompt(str(output_dir.resolve()),data.get("pages",[]),
                        _ctx, data.get("wp_theme_ref"),
                        site_url=data.get("site",{}).get("url",""),
                        seo_data=data.get("seo",{}))
                    opts=ClaudeAgentOptions(system_prompt=sys_prompt,
                        allowed_tools=["Read","Write","Edit","Bash",
                            "mcp__aiseed__get_site_data","mcp__aiseed__get_deploy_config",
                            "mcp__aiseed__save_deploy_config","mcp__aiseed__log_action"],
                        permission_mode="acceptEdits",mcp_servers={"aiseed":srv},
                        cwd=str(proj_dir),max_turns=40)
                    async with ClaudeSDKClient(options=opts) as client:
                        await client.query(prompt)
                        async for msg in client.receive_response():
                            if isinstance(msg,AssistantMessage):
                                for b in msg.content:
                                    if isinstance(b,TextBlock): add_log(f"Claude: {b.text}",theme["text"])
                                    elif isinstance(b,ToolUseBlock):
                                        l=b.name
                                        if b.name=="Write": l=f"Write → {b.input.get('file_path','')}"
                                        elif b.name=="Edit": l=f"Edit → {b.input.get('file_path','')}"
                                        elif b.name.startswith("mcp__aiseed__"): l="🔧 "+b.name.replace("mcp__aiseed__","")
                                        add_log(f"  ⚙ {l}",theme["text2"])
                            elif isinstance(msg,ResultMessage):
                                p=[]
                                if msg.total_cost_usd is not None: p.append(f"${msg.total_cost_usd:.4f}")
                                if msg.num_turns: p.append(f"{msg.num_turns}ターン")
                                if p: add_log(f"📊 {' / '.join(p)}",theme["text2"])
                    add_log("✅ 完了",theme["green"])
                    # サイトマップ・フィード自動生成
                    site_url=data.get("site",{}).get("url","")
                    if site_url:
                        generate_sitemap(output_dir,site_url,data.get("pages",[]),data.get("blog",[]))
                        add_log("📋 sitemap.xml / robots.txt 生成",theme["text2"])
                        generate_feed(output_dir,site_url,data)
                        add_log("📡 feed.json 生成",theme["text2"])
                except ImportError: add_log("❌ claude-agent-sdk未インストール","#ef4444")
                except Exception as ex: add_log(f"❌ {ex}","#ef4444")
                finally: is_building=False; build_prog.visible=False; page.update()
            asyncio.run(_run())

        def _build_prompt():
            pages=data.get("pages",[])
            if not pages:
                pages=[{"filename":"index.html","title":"トップページ","description":"メインページ"}]
            pl=", ".join(f"{p.get('filename','index.html')}({p.get('title','無題')})" for p in pages)
            return f"サイトを複数ページで作成。\n1.get_site_dataでデータ取得（pages配列あり）\n2.css/style.css→Write\n3.以下をWrite: {pl}\n4.全ページ共通ナビ\n5.log_action\nデータが空欄の項目はプレースホルダーテキストで補完してください。\n生成後ページ構成を報告。"

        def start_build(e):
            nonlocal is_building
            if is_building: return
            is_building=True;build_prog.visible=True;page.update();save_data()
            add_log("▶ サイト生成開始...",theme["accent"])
            threading.Thread(target=_agent,args=(_build_prompt(),True),daemon=True).start()
        def send_msg(e):
            nonlocal is_building
            msg=chat_input.value.strip()
            if not msg or is_building: return
            chat_input.value="";is_building=True;build_prog.visible=True;page.update()
            add_log(f"あなた: {msg}",theme["accent"])
            threading.Thread(target=_agent,args=(msg,),daemon=True).start()
        def preview(e):
            if not site_file.exists(): add_log("⚠ サイト未生成","#eab308"); return
            import http.server,functools; port=8080
            def _s():
                h=functools.partial(http.server.SimpleHTTPRequestHandler,directory=str(output_dir))
                try: s=http.server.HTTPServer(("",port),h); add_log(f"🌐 http://localhost:{port}",theme["green"]); webbrowser.open(f"http://localhost:{port}"); s.serve_forever()
                except OSError: webbrowser.open(f"http://localhost:{port}"); add_log(f"🌐 http://localhost:{port}",theme["green"])
            threading.Thread(target=_s,daemon=True).start()
        def auto_build(e):
            nonlocal is_building
            if is_building: return
            is_building=True;build_prog.visible=True;page.update();save_data()
            add_log("▶ 自動ビルド開始...",theme["accent"])
            p=_build_prompt()+"\n\nさらに:Readで全ページ品質チェック（リンク整合性、データ反映）。問題あればEdit。"
            threading.Thread(target=_agent,args=(p,True),daemon=True).start()

        tab_build=ft.Container(content=ft.Column([
            ft.Container(content=ft.Row([
                ft.Button(content=ft.Text("⚡ 生成"),bgcolor=theme["accent"],color="white",height=38,on_click=start_build),
                ft.Button(content=ft.Text("🔄 自動ビルド"),bgcolor=theme["green"],color="white",height=38,on_click=auto_build),
                ft.Button(content=ft.Text("👁 プレビュー"),bgcolor=theme["surface"],color=theme["text"],height=38,on_click=preview),
            ],spacing=8),padding=ft.Padding.only(bottom=8)),
            build_prog,
            ft.Container(content=log_list,bgcolor=theme["surface"],border_radius=8,
                border=ft.Border.all(1,theme["border"]),padding=ft.Padding.all(12),expand=True),
            ft.Row([chat_input,ft.IconButton(icon=ft.Icons.SEND,icon_color=theme["accent"],on_click=send_msg)],spacing=8),
        ],spacing=8),expand=True,padding=ft.Padding.all(20))

        # ── Deploy Tab ──
        proj_config=load_json(proj_dir/"config.json",{})
        d_result=ft.Text("",size=13,selectable=True)
        deploy_content=ft.Column(spacing=10)

        # -- Cloudflare fields --
        cf_proj=_field("サイト名（英数字・ハイフン）",proj_config.get("cf_project_name",""),"例: my-farm-site（公開URLになります）")
        cf_acct=_field("Account ID（32文字の英数字）",proj_config.get("cf_account_id",""),"上の手順でコピーした値を貼り付け")
        cf_r2_enable=ft.Checkbox(label="画像を R2 にバックアップする（推奨）",
            value=proj_config.get("cf_r2_enable",True),check_color="white",active_color=theme["accent"],
            label_style=ft.TextStyle(color=theme["text"],size=13))
        cf_r2_bucket=_field("R2 バケット名",proj_config.get("cf_r2_bucket",""),"空欄 = サイト名-images を自動使用")
        cf_token=ft.TextField(label="APIトークン",value=proj_config.get("cf_api_token",""),
            password=True,can_reveal_password=True,border_color=theme["border"],
            focused_border_color=theme["accent"],bgcolor=theme["surface"],
            text_style=ft.TextStyle(color=theme["text"],size=13),
            label_style=ft.TextStyle(color=theme["text2"],size=12),border_radius=8,
            content_padding=ft.Padding.symmetric(horizontal=12,vertical=10))

        # -- SSH fields --
        ssh_host=_field("ホスト",proj_config.get("ssh_host",""),"例: example.com")
        ssh_port=_field("ポート",proj_config.get("ssh_port","22"),"22")
        ssh_user=_field("ユーザー名",proj_config.get("ssh_user",""),"例: webadmin")
        ssh_key=_field("秘密鍵パス",proj_config.get("ssh_key",""),"例: ~/.ssh/id_rsa（空=パスワード認証）")
        ssh_pass=ft.TextField(label="パスワード",value=proj_config.get("ssh_password",""),
            password=True,can_reveal_password=True,border_color=theme["border"],
            focused_border_color=theme["accent"],bgcolor=theme["surface"],
            text_style=ft.TextStyle(color=theme["text"],size=13),
            label_style=ft.TextStyle(color=theme["text2"],size=12),border_radius=8,
            content_padding=ft.Padding.symmetric(horizontal=12,vertical=10))
        ssh_path=_field("リモートパス",proj_config.get("ssh_remote_path",""),"例: /var/www/html")
        # -- 画像バックアップ（SSH/FTP共通） --
        bk_methods=["Cloudflare R2（推奨）","別のSSHサーバー","別のFTPサーバー","バックアップしない"]
        saved_bk=proj_config.get("backup_method","Cloudflare R2（推奨）")
        bk_r2_acct=_field("Account ID",proj_config.get("bk_r2_account_id",""),"Cloudflare の Account ID")
        bk_r2_token=ft.TextField(label="APIトークン",value=proj_config.get("bk_r2_token",""),
            password=True,can_reveal_password=True,border_color=theme["border"],
            focused_border_color=theme["accent"],bgcolor=theme["surface"],
            text_style=ft.TextStyle(color=theme["text"],size=13),
            label_style=ft.TextStyle(color=theme["text2"],size=12),border_radius=8,
            content_padding=ft.Padding.symmetric(horizontal=12,vertical=10))
        bk_r2_bucket=_field("R2 バケット名",proj_config.get("bk_r2_bucket",""),"空欄 = images-backup を自動使用")
        bk_ssh_host=_field("ホスト",proj_config.get("bk_ssh_host",""),"バックアップ先サーバー")
        bk_ssh_port=_field("ポート",proj_config.get("bk_ssh_port","22"),"22")
        bk_ssh_user=_field("ユーザー名",proj_config.get("bk_ssh_user",""),"")
        bk_ssh_key=_field("秘密鍵パス",proj_config.get("bk_ssh_key",""),"空欄=パスワード認証")
        bk_ssh_pass=ft.TextField(label="パスワード",value=proj_config.get("bk_ssh_password",""),
            password=True,can_reveal_password=True,border_color=theme["border"],
            focused_border_color=theme["accent"],bgcolor=theme["surface"],
            text_style=ft.TextStyle(color=theme["text"],size=13),
            label_style=ft.TextStyle(color=theme["text2"],size=12),border_radius=8,
            content_padding=ft.Padding.symmetric(horizontal=12,vertical=10))
        bk_ssh_path=_field("リモートパス",proj_config.get("bk_ssh_path",""),"例: /home/user/image-backup")
        bk_ftp_host=_field("ホスト",proj_config.get("bk_ftp_host",""),"バックアップ先FTPサーバー")
        bk_ftp_port=_field("ポート",proj_config.get("bk_ftp_port","21"),"21")
        bk_ftp_user=_field("ユーザー名",proj_config.get("bk_ftp_user",""),"")
        bk_ftp_pass=ft.TextField(label="パスワード",value=proj_config.get("bk_ftp_password",""),
            password=True,can_reveal_password=True,border_color=theme["border"],
            focused_border_color=theme["accent"],bgcolor=theme["surface"],
            text_style=ft.TextStyle(color=theme["text"],size=13),
            label_style=ft.TextStyle(color=theme["text2"],size=12),border_radius=8,
            content_padding=ft.Padding.symmetric(horizontal=12,vertical=10))
        bk_ftp_path=_field("リモートパス",proj_config.get("bk_ftp_path",""),"例: /backup/images")
        bk_ftp_tls=ft.Checkbox(label="FTPS (TLS)",value=proj_config.get("bk_ftp_tls",True),
            check_color="white",active_color=theme["accent"],
            label_style=ft.TextStyle(color=theme["text"],size=13))
        bk_detail=ft.Column(spacing=8)
        def _switch_bk(e=None):
            bk_detail.controls.clear()
            m=bk_method.value if hasattr(bk_method,'value') else saved_bk
            if "R2" in m:
                bk_detail.controls.extend([bk_r2_acct,bk_r2_token,bk_r2_bucket,
                    ft.Text("同じ Cloudflare アカウントなら Account ID と API トークンは\nデプロイ設定と同じ値を使えます。無料10GB。",size=11,color=theme["text2"])])
            elif "SSH" in m:
                bk_detail.controls.extend([bk_ssh_host,ft.Row([bk_ssh_port,bk_ssh_user],spacing=8),bk_ssh_key,bk_ssh_pass,bk_ssh_path])
            elif "FTP" in m:
                bk_detail.controls.extend([bk_ftp_host,ft.Row([bk_ftp_port,bk_ftp_user],spacing=8),bk_ftp_pass,bk_ftp_path,bk_ftp_tls])
            page.update()
        bk_method=ft.Dropdown(label="画像バックアップ先",value=saved_bk,
            options=[ft.DropdownOption(m) for m in bk_methods],
            border_color=theme["border"],focused_border_color=theme["accent"],
            bgcolor=theme["surface"],text_style=ft.TextStyle(color=theme["text"],size=13),
            label_style=ft.TextStyle(color=theme["text2"],size=12),border_radius=8,
            on_change=_switch_bk)
        _switch_bk()
        bk_section=ft.Column([
            ft.Divider(color=theme["border"]),
            ft.Text("画像バックアップ",size=13,weight=ft.FontWeight.W_600,color=theme["text"]),
            ft.Text("デプロイ時に画像を別の場所に自動バックアップします。\n同じサーバーでは意味がないため、別のサービス／サーバーを指定してください。",
                size=12,color=theme["text2"]),
            bk_method,bk_detail,
        ],spacing=8)

        # -- FTP fields --
        ftp_host=_field("ホスト",proj_config.get("ftp_host",""),"例: ftp.example.com")
        ftp_port=_field("ポート",proj_config.get("ftp_port","21"),"21")
        ftp_user=_field("ユーザー名",proj_config.get("ftp_user",""),"")
        ftp_pass=ft.TextField(label="パスワード",value=proj_config.get("ftp_password",""),
            password=True,can_reveal_password=True,border_color=theme["border"],
            focused_border_color=theme["accent"],bgcolor=theme["surface"],
            text_style=ft.TextStyle(color=theme["text"],size=13),
            label_style=ft.TextStyle(color=theme["text2"],size=12),border_radius=8,
            content_padding=ft.Padding.symmetric(horizontal=12,vertical=10))
        ftp_path=_field("リモートパス",proj_config.get("ftp_remote_path",""),"例: /public_html")
        ftp_tls=ft.Checkbox(label="FTPS (TLS) を使用",value=proj_config.get("ftp_tls",True),
            check_color="white",active_color=theme["accent"],
            label_style=ft.TextStyle(color=theme["text"],size=13))

        def _save_backup_config():
            """バックアップ設定をconfig.jsonに保存"""
            pc=load_json(proj_dir/"config.json",{})
            m=bk_method.value
            pc["backup_method"]=m
            if "R2" in m:
                pc.update({"bk_r2_account_id":bk_r2_acct.value.strip(),"bk_r2_token":bk_r2_token.value,
                            "bk_r2_bucket":bk_r2_bucket.value.strip()})
            elif "SSH" in m:
                pc.update({"bk_ssh_host":bk_ssh_host.value.strip(),"bk_ssh_port":bk_ssh_port.value.strip() or "22",
                            "bk_ssh_user":bk_ssh_user.value.strip(),"bk_ssh_key":bk_ssh_key.value.strip(),
                            "bk_ssh_password":bk_ssh_pass.value,"bk_ssh_path":bk_ssh_path.value.strip()})
            elif "FTP" in m:
                pc.update({"bk_ftp_host":bk_ftp_host.value.strip(),"bk_ftp_port":bk_ftp_port.value.strip() or "21",
                            "bk_ftp_user":bk_ftp_user.value.strip(),"bk_ftp_password":bk_ftp_pass.value,
                            "bk_ftp_path":bk_ftp_path.value.strip(),"bk_ftp_tls":bk_ftp_tls.value})
            save_json(proj_dir/"config.json",pc)

        def _run_backup():
            """画像バックアップを実行。戻り値: メッセージ文字列"""
            m=bk_method.value
            if "バックアップしない" in m: return ""
            if not (output_dir/"images").exists(): return ""
            img_count=len([f for f in (output_dir/"images").rglob("*") if f.is_file()])
            if img_count==0: return ""
            d_result.value="⏳ 画像をバックアップ中...";page.update()
            if "R2" in m:
                acct=bk_r2_acct.value.strip();token=bk_r2_token.value;bkt=bk_r2_bucket.value.strip() or "images-backup"
                if not all([acct,token]):return "\n⚠ R2: Account ID/トークン未設定"
                def _log(msg):d_result.value=msg;page.update()
                cnt,_=upload_images_to_r2(output_dir,acct,token,bkt,_log)
                return f"\nR2 バックアップ: {cnt}枚" if cnt>0 else ""
            elif "SSH" in m:
                import subprocess
                h=bk_ssh_host.value.strip();p=bk_ssh_port.value.strip() or "22"
                u=bk_ssh_user.value.strip();k=bk_ssh_key.value.strip()
                pw=bk_ssh_pass.value;rp=bk_ssh_path.value.strip()
                if not all([h,u,rp]):return "\n⚠ SSH バックアップ: 接続情報未設定"
                base_cmd=["sshpass","-p",pw] if (not k and pw) else []
                key_arg=["-e",f"ssh -p {p} -i {k} -o StrictHostKeyChecking=no"] if k else ["-e",f"ssh -p {p} -o StrictHostKeyChecking=no"]
                mkdir_cmd=base_cmd+["ssh"]
                if k: mkdir_cmd+=["-i",k]
                mkdir_cmd+=["-p",p,"-o","StrictHostKeyChecking=no",f"{u}@{h}",f"mkdir -p {rp}"]
                subprocess.run(mkdir_cmd,capture_output=True,text=True,timeout=30)
                img_src=str(output_dir/"images")+"/"
                bk_cmd=base_cmd+["rsync","-avz"]+key_arg+[img_src,f"{u}@{h}:{rp}/"]
                r=subprocess.run(bk_cmd,capture_output=True,text=True,timeout=120)
                if r.returncode==0:return f"\nSSH バックアップ: {img_count}枚 → {u}@{h}:{rp}"
                return f"\n⚠ SSH バックアップ失敗: {r.stderr.strip()[:80]}"
            elif "FTP" in m:
                import ftplib
                h=bk_ftp_host.value.strip();p=int(bk_ftp_port.value.strip() or "21")
                u=bk_ftp_user.value.strip();pw=bk_ftp_pass.value
                rp=bk_ftp_path.value.strip();tls=bk_ftp_tls.value
                if not all([h,u,rp]):return "\n⚠ FTP バックアップ: 接続情報未設定"
                ftp=ftplib.FTP_TLS() if tls else ftplib.FTP()
                ftp.connect(h,p,timeout=30);ftp.login(u,pw)
                if tls: ftp.prot_p()
                def _mkdirs(path):
                    parts=path.strip("/").split("/");cur=""
                    for pp in parts:
                        cur+=f"/{pp}"
                        try:ftp.mkd(cur)
                        except ftplib.error_perm:pass
                _mkdirs(rp);cnt=0
                for fp in (output_dir/"images").rglob("*"):
                    if not fp.is_file():continue
                    rel=fp.relative_to(output_dir/"images").as_posix()
                    dest=f"{rp}/{rel}";parent="/".join(dest.split("/")[:-1])
                    if parent:_mkdirs(parent)
                    with open(fp,"rb") as f:ftp.storbinary(f"STOR {dest}",f)
                    cnt+=1
                ftp.quit()
                return f"\nFTP バックアップ: {cnt}枚 → {h}:{rp}" if cnt>0 else ""
            return ""

        def _deploy_cf():
            n=cf_proj.value.strip();acct=cf_acct.value.strip();token=cf_token.value.strip()
            if not all([n,acct,token]):
                d_result.value="⚠ 全て入力してください";d_result.color="#eab308";page.update();return
            if not site_file.exists():
                d_result.value="⚠ サイト未生成";d_result.color="#eab308";page.update();return
            r2_on=cf_r2_enable.value;r2_bkt=cf_r2_bucket.value.strip() or f"{n}-images"
            pc=load_json(proj_dir/"config.json",{})
            pc.update({"cf_project_name":n,"cf_account_id":acct,"cf_api_token":token,
                        "cf_r2_enable":r2_on,"cf_r2_bucket":r2_bkt})
            save_json(proj_dir/"config.json",pc)
            d_result.value="⏳ デプロイ中...";d_result.color=theme["text2"];page.update()
            def _r():
                try:
                    base=f"https://api.cloudflare.com/client/v4/accounts/{acct}/pages/projects"
                    headers={"Authorization":f"Bearer {token}"}
                    r=requests.get(f"{base}/{n}",headers=headers,timeout=30)
                    if r.status_code==404:
                        r2_resp=requests.post(base,headers={**headers,"Content-Type":"application/json"},
                            json={"name":n,"production_branch":"main"},timeout=30)
                        if not r2_resp.ok:
                            d_result.value=f"❌ {r2_resp.json().get('errors',[{}])[0].get('message','失敗')}";d_result.color="#ef4444";page.update();return
                    # R2 画像バックアップ
                    r2_msg=""
                    if r2_on and (output_dir/"images").exists():
                        d_result.value="⏳ 画像を R2 にバックアップ中...";page.update()
                        def _log(m): d_result.value=m;page.update()
                        img_count,_=upload_images_to_r2(output_dir,acct,token,r2_bkt,_log)
                        if img_count>0: r2_msg=f"\nR2 バックアップ: {img_count}枚"
                    # Pages デプロイ
                    d_result.value="⏳ サイトをデプロイ中...";page.update()
                    files={}
                    for fp in output_dir.rglob("*"):
                        if fp.is_file():
                            rel="/"+fp.relative_to(output_dir).as_posix()
                            files[rel]=(fp.name,fp.read_bytes(),"application/octet-stream")
                    r3=requests.post(f"{base}/{n}/deployments",headers=headers,files=files,timeout=120)
                    if r3.ok:
                        url=r3.json().get("result",{}).get("url",f"https://{n}.pages.dev")
                        d_result.value=f"✅ デプロイ成功！({len(files)}ファイル)\n{url}{r2_msg}";d_result.color=theme["green"]
                        _switch_cf_view(True)
                    else:
                        d_result.value=f"❌ {r3.json().get('errors',[{}])[0].get('message','失敗')}";d_result.color="#ef4444"
                except Exception as ex: d_result.value=f"❌ {ex}";d_result.color="#ef4444"
                page.update()
            threading.Thread(target=_r,daemon=True).start()

        def _deploy_ssh():
            host=ssh_host.value.strip();port=ssh_port.value.strip() or "22"
            user=ssh_user.value.strip();remote=ssh_path.value.strip()
            key_path=ssh_key.value.strip();password=ssh_pass.value
            if not all([host,user,remote]):
                d_result.value="⚠ ホスト・ユーザー名・リモートパスを入力してください";d_result.color="#eab308";page.update();return
            if not site_file.exists():
                d_result.value="⚠ サイト未生成";d_result.color="#eab308";page.update();return
            pc=load_json(proj_dir/"config.json",{})
            pc.update({"ssh_host":host,"ssh_port":port,"ssh_user":user,
                        "ssh_key":key_path,"ssh_password":password,"ssh_remote_path":remote})
            save_json(proj_dir/"config.json",pc);_save_backup_config()
            d_result.value="⏳ SSH デプロイ中...";d_result.color=theme["text2"];page.update()
            def _r():
                try:
                    import subprocess
                    src=str(output_dir)+"/"
                    key_arg=["-e",f"ssh -p {port} -i {key_path} -o StrictHostKeyChecking=no"] if key_path else ["-e",f"ssh -p {port} -o StrictHostKeyChecking=no"]
                    base_cmd=["sshpass","-p",password] if (not key_path and password) else []
                    cmd=base_cmd+["rsync","-avz","--delete"]+key_arg+[src,f"{user}@{host}:{remote}/"]
                    result=subprocess.run(cmd,capture_output=True,text=True,timeout=120)
                    if result.returncode!=0:
                        d_result.value=f"❌ rsync失敗:\n{result.stderr.strip()}";d_result.color="#ef4444";page.update();return
                    count=len([fp for fp in output_dir.rglob("*") if fp.is_file()])
                    bk_msg=_run_backup()
                    d_result.value=f"✅ SSH デプロイ成功！({count}ファイル)\n{user}@{host}:{remote}{bk_msg}";d_result.color=theme["green"]
                except FileNotFoundError:
                    d_result.value="❌ rsync が見つかりません（sudo apt install rsync）";d_result.color="#ef4444"
                except Exception as ex: d_result.value=f"❌ {ex}";d_result.color="#ef4444"
                page.update()
            threading.Thread(target=_r,daemon=True).start()

        def _deploy_ftp():
            host=ftp_host.value.strip();port=int(ftp_port.value.strip() or "21")
            user=ftp_user.value.strip();password=ftp_pass.value;remote=ftp_path.value.strip()
            use_tls=ftp_tls.value
            if not all([host,user,remote]):
                d_result.value="⚠ ホスト・ユーザー名・リモートパスを入力してください";d_result.color="#eab308";page.update();return
            if not site_file.exists():
                d_result.value="⚠ サイト未生成";d_result.color="#eab308";page.update();return
            pc=load_json(proj_dir/"config.json",{})
            pc.update({"ftp_host":host,"ftp_port":str(port),"ftp_user":user,
                        "ftp_password":password,"ftp_remote_path":remote,"ftp_tls":use_tls})
            save_json(proj_dir/"config.json",pc);_save_backup_config()
            d_result.value="⏳ FTP デプロイ中...";d_result.color=theme["text2"];page.update()
            def _r():
                try:
                    import ftplib
                    ftp=ftplib.FTP_TLS() if use_tls else ftplib.FTP()
                    ftp.connect(host,port,timeout=30)
                    ftp.login(user,password)
                    if use_tls: ftp.prot_p()
                    count=0
                    def _upload(local_dir,remote_base):
                        nonlocal count
                        for item in local_dir.iterdir():
                            rel=item.relative_to(output_dir).as_posix()
                            rpath=f"{remote_base}/{rel}"
                            if item.is_dir():
                                try: ftp.mkd(rpath)
                                except ftplib.error_perm: pass
                                _upload(item,remote_base)
                            else:
                                with open(item,"rb") as f:
                                    ftp.storbinary(f"STOR {rpath}",f)
                                count+=1
                    _upload(output_dir,remote.rstrip("/"))
                    ftp.quit()
                    bk_msg=_run_backup()
                    d_result.value=f"✅ FTP デプロイ成功！({count}ファイル)\n{host}:{remote}{bk_msg}";d_result.color=theme["green"]
                except Exception as ex: d_result.value=f"❌ {ex}";d_result.color="#ef4444"
                page.update()
            threading.Thread(target=_r,daemon=True).start()

        def _sync_hub_if_enabled():
            """デプロイ後、同意がある場合にハブへ同期"""
            pc = load_json(proj_dir / "config.json", {})
            if not pc.get("hub_sync_enabled"):
                return
            hub_url = pc.get("hub_url", "").strip()
            site_token = pc.get("hub_site_token", "").strip()
            if not hub_url or not site_token:
                return
            # feed.json を読み込んで送信
            feed_path = output_dir / "feed.json"
            if not feed_path.exists():
                site_url = data.get("site", {}).get("url", "")
                if site_url:
                    generate_feed(output_dir, site_url, data)
            if feed_path.exists():
                try:
                    feed = json.loads(feed_path.read_text("utf-8"))
                    ok, msg = sync_to_hub(feed, hub_url, site_token)
                    if ok:
                        add_log(f"📡 {msg}", theme["green"])
                    else:
                        add_log(f"📡 {msg}", "#eab308")
                except Exception as ex:
                    add_log(f"📡 ハブ同期エラー: {ex}", "#eab308")

        def deploy(e):
            method=deploy_method.value
            pc=load_json(proj_dir/"config.json",{})
            pc["deploy_method"]=method
            save_json(proj_dir/"config.json",pc)
            if "Cloudflare" in method: _deploy_cf()
            elif method=="SSH (rsync)": _deploy_ssh()
            elif method=="FTP / FTPS": _deploy_ftp()
            # デプロイ後にハブ同期
            threading.Thread(target=_sync_hub_if_enabled, daemon=True).start()

        # -- Method panels --
        # Cloudflare: セットアップガイド付き
        cf_has_config=all([proj_config.get("cf_account_id",""),proj_config.get("cf_api_token","")])
        def _step(num,title,desc,link_text="",link_url=""):
            items=[ft.Text(f"Step {num}",size=11,weight=ft.FontWeight.W_700,color=theme["accent"]),
                ft.Text(title,size=13,weight=ft.FontWeight.W_600,color=theme["text"]),
                ft.Text(desc,size=12,color=theme["text2"])]
            if link_text and link_url:
                items.append(ft.TextButton(content=ft.Row([ft.Icon(ft.Icons.OPEN_IN_NEW,size=14,color=theme["accent"]),
                    ft.Text(link_text,size=12,color=theme["accent"])],spacing=4),
                    url=link_url))
            return ft.Container(content=ft.Column(items,spacing=2),
                bgcolor=theme["dark"],border_radius=8,padding=ft.Padding.all(12),
                border=ft.Border.all(1,theme["border"]))
        cf_guide=ft.Column([
            ft.Text("初回セットアップ（5分で完了・無料）",size=14,weight=ft.FontWeight.W_700,color=theme["text"]),
            _step(1,"Cloudflare の無料アカウントを作成",
                "メールアドレスだけで登録できます。クレジットカード不要。",
                "Cloudflare に登録（無料）","https://dash.cloudflare.com/sign-up"),
            _step(2,"Account ID をコピー",
                "ログイン後、左メニュー「Workers & Pages」をクリック。\n"
                "ページ右側の「Account ID」（32文字の英数字）をコピーして\n"
                "下の欄に貼り付けてください。"),
            _step(3,"API トークンを作成",
                "右上のアイコン →「My Profile」→「API Tokens」→\n"
                "「Create Token」→「Edit Cloudflare Workers」テンプレートを選択\n"
                "→「Continue to summary」→「Create Token」\n"
                "表示されたトークンをコピーして下の欄に貼り付けてください。",
                "API Tokens ページを開く","https://dash.cloudflare.com/profile/api-tokens"),
            ft.Divider(color=theme["border"]),
            cf_proj,cf_acct,cf_token,
            ft.Divider(color=theme["border"]),
            ft.Text("画像バックアップ（R2）",size=13,weight=ft.FontWeight.W_600,color=theme["text"]),
            ft.Text("デプロイ時に画像を Cloudflare R2 に自動バックアップします。\n"
                "パソコンが壊れても画像が失われません。同じアカウントで無料（10GB）。",
                size=12,color=theme["text2"]),
            cf_r2_enable,cf_r2_bucket,
            ft.Divider(color=theme["border"]),
            ft.Text("一度設定すれば、次回からは「デプロイ」ボタンを押すだけです。\n"
                "公開URL: https://（サイト名）.pages.dev",size=11,color=theme["text2"]),
        ],spacing=8)
        cf_configured=ft.Column([
            ft.Row([ft.Icon(ft.Icons.CHECK_CIRCLE,color=theme["green"],size=20),
                ft.Text("設定済み — ボタンを押すだけで公開できます",size=13,weight=ft.FontWeight.W_600,color=theme["green"])],spacing=6),
            cf_proj,cf_acct,cf_token,cf_r2_enable,cf_r2_bucket,
            ft.TextButton(content=ft.Text("セットアップガイドを表示",size=11,color=theme["text2"]),
                on_click=lambda e:(_switch_cf_view(False),)),
        ],spacing=8)
        cf_view=ft.Column(spacing=0)
        def _switch_cf_view(configured):
            cf_view.controls.clear()
            cf_view.controls.append(cf_configured if configured else cf_guide)
            page.update()
        _switch_cf_view(cf_has_config)

        ssh_panel=ft.Column([ssh_host,ft.Row([ssh_port,ssh_user],spacing=8),ssh_key,ssh_pass,ssh_path,
            ft.Text("rsync を使用してファイルを転送します。秘密鍵またはパスワード認証（sshpass必要）に対応。",
                size=11,color=theme["text2"])],spacing=10)
        ftp_panel=ft.Column([ftp_host,ft.Row([ftp_port,ftp_user],spacing=8),ftp_pass,ftp_path,ftp_tls,
            ft.Text("Python標準ライブラリ ftplib を使用。追加インストール不要。",
                size=11,color=theme["text2"])],spacing=10)

        method_panels={"Cloudflare Pages（推奨・無料）":cf_view,"SSH (rsync)":ssh_panel,"FTP / FTPS":ftp_panel}
        saved_method=proj_config.get("deploy_method","Cloudflare Pages（推奨・無料）")

        def _switch_method(e=None):
            deploy_content.controls.clear()
            m=deploy_method.value if hasattr(deploy_method,'value') else saved_method
            deploy_content.controls.append(method_panels.get(m,cf_view))
            # SSH/FTPの場合のみバックアップセクション表示
            if "Cloudflare" not in m:
                deploy_content.controls.append(bk_section)
            page.update()

        deploy_method=ft.Dropdown(label="デプロイ方法",
            value=saved_method,
            options=[ft.DropdownOption(m) for m in ["Cloudflare Pages（推奨・無料）","SSH (rsync)","FTP / FTPS"]],
            border_color=theme["border"],focused_border_color=theme["accent"],
            bgcolor=theme["surface"],text_style=ft.TextStyle(color=theme["text"],size=13),
            label_style=ft.TextStyle(color=theme["text2"],size=12),border_radius=8,
            on_change=_switch_method)
        deploy_content.controls.append(method_panels.get(saved_method,cf_view))
        if "Cloudflare" not in saved_method:
            deploy_content.controls.append(bk_section)

        # ── digiKam 設定セクション ──
        _global_cfg = load_json(CONFIG_FILE, {})
        dk_db_field = _field("digiKam DB パス", _global_cfg.get("digikam_db_path", ""),
                             "例: /home/user/Pictures/digikam4.db")
        dk_status = ft.Text("", size=11, color=theme["text2"])
        # 現在の状態を表示
        _dk_found = dkb.find_digikam_db(_global_cfg.get("digikam_db_path", ""))
        if _dk_found and dkb.is_valid_db(_dk_found):
            _dk_stats = dkb.get_db_stats(_dk_found)
            dk_status.value = f"接続済み: {_dk_stats['images']}枚, {_dk_stats['albums']}アルバム, {_dk_stats['tags']}タグ"
            dk_status.color = theme["accent"]
        elif _global_cfg.get("digikam_db_path"):
            dk_status.value = "DB が見つからないか無効です"
            dk_status.color = "#e57373"
        else:
            # 自動検出を試みる
            _auto_dk = dkb.find_digikam_db()
            if _auto_dk:
                dk_db_field.value = str(_auto_dk)
                dk_status.value = "自動検出されました（保存ボタンで確定）"

        def _save_dk(e):
            gc = load_json(CONFIG_FILE, {})
            p = dk_db_field.value.strip()
            found = dkb.find_digikam_db(p)
            if found and dkb.is_valid_db(found):
                gc["digikam_db_path"] = str(found)
                save_json(CONFIG_FILE, gc)
                st = dkb.get_db_stats(found)
                dk_status.value = f"接続済み: {st['images']}枚, {st['albums']}アルバム, {st['tags']}タグ"
                dk_status.color = theme["accent"]
            elif p:
                dk_status.value = "有効な digiKam DB が見つかりません"
                dk_status.color = "#e57373"
            else:
                gc.pop("digikam_db_path", None)
                save_json(CONFIG_FILE, gc)
                dk_status.value = "未設定"
                dk_status.color = theme["text2"]
            page.update()

        dk_section = ft.Container(content=ft.Column([
            ft.Divider(color=theme["border"]),
            ft.Row([ft.Icon(ft.Icons.PHOTO_LIBRARY, color=theme["accent"], size=20),
                    ft.Text("digiKam 連携", size=13, weight=ft.FontWeight.W_600, color=theme["text"])], spacing=6),
            ft.Text("画像フィールドで digiKam ボタンから写真を選択できます。\n"
                     "digiKam のデータベースファイル（digikam4.db）のパスを指定してください。",
                     size=12, color=theme["text2"]),
            ft.Row([dk_db_field,
                    ft.Button(content=ft.Text("保存"), bgcolor=theme["accent"], color="white",
                              height=36, on_click=_save_dk)], spacing=8),
            dk_status,
        ], spacing=6), padding=ft.Padding.only(top=8))

        # ── QRコード生成セクション ──
        qr_preview = ft.Column(spacing=8)
        qr_status = ft.Text("", size=11, color=theme["text2"])

        def _generate_qr(e):
            site_url = data.get("site", {}).get("url", "").strip()
            if not site_url:
                qr_status.value = "サイトURLが未設定です（データタブで設定してください）"
                qr_status.color = "#e57373"
                page.update()
                return
            qr_status.value = "生成中..."
            qr_status.color = theme["text2"]
            page.update()

            site_name = data.get("site", {}).get("name", "")
            results = generate_qr_codes(output_dir, site_url, site_name)

            qr_preview.controls.clear()
            if not results:
                qr_status.value = "qrcode ライブラリが必要です: pip install qrcode"
                qr_status.color = "#e57373"
                page.update()
                return

            # プレビューカードを作成
            for fpath, label in results:
                is_svg = fpath.suffix == ".svg"
                card_content = [
                    ft.Text(label, size=12, weight=ft.FontWeight.W_600, color=theme["text"]),
                ]
                if not is_svg:
                    card_content.append(
                        ft.Image(src=str(fpath), width=120, height=120,
                                 fit=ft.ImageFit.CONTAIN, border_radius=4))
                else:
                    card_content.append(
                        ft.Container(
                            content=ft.Text("SVG", size=20, weight=ft.FontWeight.W_700,
                                            color=theme["text2"]),
                            width=120, height=120, bgcolor=theme["dark"],
                            border_radius=4, alignment=ft.Alignment.CENTER,
                            border=ft.Border.all(1, theme["border"])))
                card_content.append(
                    ft.Text(fpath.name, size=10, color=theme["text2"]))

                qr_preview.controls.append(ft.Container(
                    content=ft.Column(card_content, spacing=4,
                                      horizontal_alignment=ft.CrossAxisAlignment.CENTER),
                    bgcolor=theme["dark"], border_radius=8, padding=ft.Padding.all(12),
                    border=ft.Border.all(1, theme["border"]), width=160))

            qr_dir = output_dir / "qr"
            qr_status.value = f"{len(results)}個のQRコードを生成しました → {qr_dir}"
            qr_status.color = theme["accent"]
            add_log(f"QRコード生成: {site_url} → {len(results)}ファイル", theme["green"])
            page.update()

        def _open_qr_folder(e):
            qr_dir = output_dir / "qr"
            if qr_dir.exists():
                import subprocess, sys
                if sys.platform == "darwin":
                    subprocess.Popen(["open", str(qr_dir)])
                elif sys.platform == "win32":
                    subprocess.Popen(["explorer", str(qr_dir)])
                else:
                    subprocess.Popen(["xdg-open", str(qr_dir)])
            else:
                qr_status.value = "先にQRコードを生成してください"
                qr_status.color = "#e57373"
                page.update()

        # 既存のQRコードがあればプレビュー表示
        _qr_dir = output_dir / "qr"
        if _qr_dir.exists():
            _existing = sorted(_qr_dir.glob("qr-*"))
            if _existing:
                _labels = {"product": "商品ラベル用（小）", "price": "値札用（中）",
                           "flyer": "チラシ用（大）", "poster": "ポスター用（特大）",
                           "print": "印刷用SVG（任意サイズに拡大可）"}
                for fp in _existing:
                    key = fp.stem.replace("qr-", "")
                    label = _labels.get(key, fp.name)
                    is_svg = fp.suffix == ".svg"
                    card_items = [ft.Text(label, size=12, weight=ft.FontWeight.W_600, color=theme["text"])]
                    if not is_svg:
                        card_items.append(
                            ft.Image(src=str(fp), width=120, height=120,
                                     fit=ft.ImageFit.CONTAIN, border_radius=4))
                    else:
                        card_items.append(
                            ft.Container(
                                content=ft.Text("SVG", size=20, weight=ft.FontWeight.W_700,
                                                color=theme["text2"]),
                                width=120, height=120, bgcolor=theme["dark"],
                                border_radius=4, alignment=ft.Alignment.CENTER,
                                border=ft.Border.all(1, theme["border"])))
                    card_items.append(ft.Text(fp.name, size=10, color=theme["text2"]))
                    qr_preview.controls.append(ft.Container(
                        content=ft.Column(card_items, spacing=4,
                                          horizontal_alignment=ft.CrossAxisAlignment.CENTER),
                        bgcolor=theme["dark"], border_radius=8, padding=ft.Padding.all(12),
                        border=ft.Border.all(1, theme["border"]), width=160))
                qr_status.value = f"生成済み（{len(_existing)}ファイル）"
                qr_status.color = theme["accent"]

        qr_section = ft.Container(content=ft.Column([
            ft.Divider(color=theme["border"]),
            ft.Row([ft.Icon(ft.Icons.QR_CODE, color=theme["accent"], size=20),
                    ft.Text("QRコード生成", size=13, weight=ft.FontWeight.W_600, color=theme["text"])], spacing=6),
            ft.Text("サイトURLのQRコードを生成します。\n"
                     "商品ラベル・値札・チラシ・ポスターなど用途別のサイズで出力します。",
                     size=12, color=theme["text2"]),
            ft.Row([
                ft.Button(content=ft.Text("QRコード生成"), bgcolor=theme["accent"],
                          color="white", height=36, on_click=_generate_qr),
                ft.Button(content=ft.Text("フォルダを開く"), bgcolor=theme["surface"],
                          color=theme["text"], height=36, on_click=_open_qr_folder),
            ], spacing=8),
            qr_status,
            ft.Row(controls=[qr_preview], scroll=ft.ScrollMode.AUTO),
        ], spacing=6), padding=ft.Padding.only(top=8))

        # ── aiseed ハブ連携セクション ──
        hub_enable = ft.Checkbox(
            label="aiseed ネットワークにデータを共有する",
            value=proj_config.get("hub_sync_enabled", False),
            check_color="white", active_color=theme["accent"],
            label_style=ft.TextStyle(color=theme["text"], size=13))
        hub_url_field = _field("ハブURL", proj_config.get("hub_url", "https://hub.aiseed.dev"),
                               "aiseed ハブサーバーのURL")
        hub_token_field = ft.TextField(
            label="サイトトークン", value=proj_config.get("hub_site_token", ""),
            hint_text="ハブ管理画面で発行されたトークンを貼り付け",
            password=True, can_reveal_password=True,
            border_color=theme["border"], focused_border_color=theme["accent"],
            bgcolor=theme["surface"], text_style=ft.TextStyle(color=theme["text"], size=13),
            label_style=ft.TextStyle(color=theme["text2"], size=12), border_radius=8,
            content_padding=ft.Padding.symmetric(horizontal=12, vertical=10))
        hub_status = ft.Text("", size=11, color=theme["text2"])
        hub_detail = ft.Column(spacing=8)

        def _toggle_hub(e):
            hub_detail.controls.clear()
            if hub_enable.value:
                hub_detail.controls.extend([hub_url_field, hub_token_field])
            page.update()

        hub_enable.on_change = _toggle_hub
        if hub_enable.value:
            hub_detail.controls.extend([hub_url_field, hub_token_field])

        def _save_hub(e):
            pc = load_json(proj_dir / "config.json", {})
            pc["hub_sync_enabled"] = hub_enable.value
            pc["hub_url"] = hub_url_field.value.strip()
            pc["hub_site_token"] = hub_token_field.value.strip()
            save_json(proj_dir / "config.json", pc)
            if hub_enable.value:
                hub_status.value = "設定を保存しました。次回デプロイ時にハブへ同期します。"
                hub_status.color = theme["accent"]
            else:
                hub_status.value = "ハブ同期を無効にしました"
                hub_status.color = theme["text2"]
            page.update()

        def _test_hub(e):
            hub_url = hub_url_field.value.strip()
            token = hub_token_field.value.strip()
            if not hub_url or not token:
                hub_status.value = "ハブURLとサイトトークンを入力してください"
                hub_status.color = "#e57373"
                page.update()
                return
            hub_status.value = "接続テスト中..."
            hub_status.color = theme["text2"]
            page.update()
            def _t():
                try:
                    r = requests.get(f"{hub_url.rstrip('/')}/api/v1/ping",
                                     headers={"Authorization": f"Bearer {token}"},
                                     timeout=10)
                    if r.ok:
                        hub_status.value = "接続OK"
                        hub_status.color = theme["green"]
                    else:
                        hub_status.value = f"接続エラー: {r.status_code}"
                        hub_status.color = "#e57373"
                except Exception as ex:
                    hub_status.value = f"接続エラー: {ex}"
                    hub_status.color = "#e57373"
                page.update()
            threading.Thread(target=_t, daemon=True).start()

        hub_section = ft.Container(content=ft.Column([
            ft.Divider(color=theme["border"]),
            ft.Row([ft.Icon(ft.Icons.HUB, color=theme["accent"], size=20),
                    ft.Text("aiseed ネットワーク", size=13, weight=ft.FontWeight.W_600,
                            color=theme["text"])], spacing=6),
            ft.Text("あなたのサイトのイベント・ブログ・ビジネス情報を aiseed ハブに共有できます。\n"
                     "共有されたデータは、自治体ポータル・観光サイト・地域メディアなどの\n"
                     "連携パートナーがAPIを通じて利用できます（あなたのサイトへの集客につながります）。",
                     size=12, color=theme["text2"]),
            ft.Container(content=ft.Column([
                ft.Text("共有されるデータ:", size=11, weight=ft.FontWeight.W_600, color=theme["text"]),
                ft.Text("・イベント情報（タイトル・日時・場所・カテゴリ）\n"
                         "・ブログ記事（タイトル・日付・抜粋）\n"
                         "・ビジネス基本情報（名前・住所・連絡先）\n"
                         "・サイトマップ（ページ一覧）",
                         size=11, color=theme["text2"]),
                ft.Text("※ 個人情報・パスワード・APIトークンなどは一切共有されません。\n"
                         "※ いつでもチェックを外して共有を停止できます。",
                         size=11, color=theme["text2"], italic=True),
            ], spacing=4), bgcolor=theme["dark"], border_radius=8,
                padding=ft.Padding.all(12), border=ft.Border.all(1, theme["border"])),
            hub_enable,
            hub_detail,
            ft.Row([
                ft.Button(content=ft.Text("保存"), bgcolor=theme["accent"], color="white",
                          height=36, on_click=_save_hub),
                ft.Button(content=ft.Text("接続テスト"), bgcolor=theme["surface"],
                          color=theme["text"], height=36, on_click=_test_hub),
            ], spacing=8),
            hub_status,
        ], spacing=6), padding=ft.Padding.only(top=8))

        tab_deploy=ft.Container(content=ft.Column([
            ft.Container(content=ft.Column([
                ft.Row([ft.Icon(icon=ft.Icons.CLOUD_UPLOAD,color=theme["accent"],size=28),
                    ft.Text("サイトを公開する",size=18,weight=ft.FontWeight.W_700,color=theme["text"])],spacing=10),
                ft.Divider(color=theme["border"]),
                deploy_method,
                ft.Container(height=4),
                deploy_content,
                ft.Container(height=8),
                ft.Row([ft.Button(content=ft.Text("デプロイ"),bgcolor=theme["accent"],color="white",height=44,width=160,on_click=deploy),
                    ft.Button(content=ft.Text("HTMLを開く"),bgcolor=theme["surface"],color=theme["text"],height=44,
                        on_click=lambda e:webbrowser.open(f"http://localhost:8080") if site_file.exists() else None)],spacing=12),
                ft.Container(height=8),d_result,
                hub_section,
                qr_section,
                dk_section,
            ],spacing=10),bgcolor=theme["surface"],border_radius=12,padding=ft.Padding.all(24),
                border=ft.Border.all(1,theme["border"]),width=600),
        ],horizontal_alignment=ft.CrossAxisAlignment.CENTER,scroll=ft.ScrollMode.AUTO),expand=True,padding=ft.Padding.all(20))

        # ── Tabs ──
        tab_bar=ft.TabBar(
            tabs=[ft.Tab(label="📋 データ"),ft.Tab(label="⚡ ビルド"),ft.Tab(label="☁️ デプロイ")],
            label_color=theme["accent"],unselected_label_color=theme["text2"],
            indicator_color=theme["accent"],divider_color=theme["border"],
            label_padding=ft.Padding.symmetric(horizontal=16,vertical=8),
            label_text_style=ft.TextStyle(size=13,weight=ft.FontWeight.W_600))
        tab_view=ft.TabBarView(controls=[tab_data,tab_build,tab_deploy],expand=True)
        tabs=ft.Tabs(selected_index=initial_tab,animation_duration=200,
            content=ft.Column([tab_bar,tab_view],expand=True),length=3,expand=True)

        header=ft.Container(content=ft.Row([
            ft.Row([
                ft.Container(content=ft.Text(tpl.get("icon","📄"),size=20),width=40,height=40,
                    border_radius=10,bgcolor=theme["accent"],alignment=ft.Alignment.CENTER),
                ft.Column([ft.Text("aiseed web creator",size=14,weight=ft.FontWeight.W_700,color=theme["text"]),
                           ft.Text(proj_dir.name,size=11,color=theme["text2"])],spacing=0),
            ],spacing=10),
            ft.TextButton(content=ft.Text("← プロジェクト一覧"),on_click=lambda e:show_start_screen()),
        ],alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
        bgcolor=theme["mid"],padding=ft.Padding.symmetric(horizontal=20,vertical=12),
        border=ft.Border.only(bottom=ft.BorderSide(1,theme["border"])))

        content_area.controls.clear()
        content_area.controls.append(ft.Column([header,tabs],expand=True,spacing=0))
        page.update()

    # ━━━ 初回セットアップウィザード ━━━
    def show_setup_wizard():
        default_path = str(Path.home() / "my-websites")
        path_field = ft.TextField(
            label="プロジェクト保存先フォルダ", value=default_path,
            hint_text="例: /home/user/my-websites",
            border_color="#333", focused_border_color="#6c8ee0",
            bgcolor="#1e1e2a", text_style=ft.TextStyle(color="#e0e0e0", size=14),
            label_style=ft.TextStyle(color="#888", size=12), border_radius=8, expand=True)

        picker = ft.FilePicker()
        page.overlay.append(picker)

        async def _pick_folder(e):
            result = await picker.get_directory_path(dialog_title="保存先を選択")
            if result:
                path_field.value = result
                page.update()

        def _finish(e):
            p = path_field.value.strip()
            if not p: return
            resolved = Path(p).expanduser().resolve()
            resolved.mkdir(parents=True, exist_ok=True)
            nonlocal config
            config["projects_dir"] = str(resolved)
            save_json(CONFIG_FILE, config)
            global PROJECTS_DIR
            PROJECTS_DIR = resolved
            show_start_screen()

        content_area.controls.clear()
        content_area.controls.append(ft.Container(
            content=ft.Column([
                ft.Container(height=60),
                ft.Text("aiseed web creator", size=28, weight=ft.FontWeight.W_700,
                         color="#e0e0e0", text_align=ft.TextAlign.CENTER),
                ft.Container(height=8),
                ft.Text("初回セットアップ", size=18, weight=ft.FontWeight.W_600,
                         color="#e0e0e0", text_align=ft.TextAlign.CENTER),
                ft.Container(height=16),
                ft.Text("生成したWebサイトの保存先を選んでください。\n"
                         "このフォルダをGitリポジトリにすれば、GitHubでサイトを管理できます。",
                         size=13, color="#888", text_align=ft.TextAlign.CENTER),
                ft.Container(height=24),
                ft.Row([
                    path_field,
                    ft.IconButton(icon=ft.Icons.FOLDER_OPEN, icon_color="#6c8ee0",
                                  tooltip="フォルダを選択",
                                  on_click=_pick_folder),
                ], spacing=8),
                ft.Container(height=8),
                ft.Text("※ あとから config.json の projects_dir で変更できます",
                         size=11, color="#555"),
                ft.Container(height=24),
                ft.Button("始める", icon=ft.Icons.ARROW_FORWARD,
                    bgcolor="#6c8ee0", color="#fff", height=44,
                    on_click=_finish),
            ], horizontal_alignment=ft.CrossAxisAlignment.CENTER,
               width=500, spacing=0),
            expand=True, padding=ft.Padding.all(40),
            alignment=ft.Alignment.TOP_CENTER,
        ))
        page.update()

    # ── Start ──
    page.add(content_area)
    if config.get("projects_dir"):
        show_start_screen()
    else:
        show_setup_wizard()

if __name__ == "__main__":
    ft.run(main)

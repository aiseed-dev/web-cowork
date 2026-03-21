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

# ── Blog core ──
BLOG_POST_FIELDS = [
    {"key": "title", "label": "タイトル"},
    {"key": "slug", "label": "スラッグ", "hint": "例: my-first-post（URLに使用）"},
    {"key": "date", "label": "公開日", "type": "date"},
    {"key": "category", "label": "カテゴリ"},
    {"key": "tags", "label": "タグ", "hint": "カンマ区切り"},
    {"key": "excerpt", "label": "抜粋", "multiline": True},
    {"key": "content", "label": "本文", "type": "markdown"},
    {"key": "status", "label": "ステータス", "choices": ["publish", "draft"]},
]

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

def _build_blog_prompt(blog_posts):
    if not blog_posts:
        return ""
    published = [p for p in blog_posts if p.get("status") == "publish"]
    if not published:
        return ""
    post_list = "\n".join(
        f"  - blog/{p['slug']}.html — 「{p['title']}」({p.get('date','')}) [{p.get('category','')}]"
        for p in published
    )
    return f"""
## ブログ機能
site_dataの「blog」配列に{len(published)}件のブログ記事があります。

### 生成するファイル
- blog.html — 記事一覧ページ（タイトル・日付・抜粋・カテゴリ付き、新しい順）
- 各記事の個別ページ:
{post_list}

### ブログ生成ルール
1. blog.html は記事カード一覧。各カードから blog/{{slug}}.html にリンク
2. 個別記事ページは共通ヘッダー・フッター付き。前後記事へのリンクも含む
3. 記事本文のHTMLはそのまま使用（WordPressからインポートされたHTML含む）
4. カテゴリがある場合はフィルタリング機能を追加
5. blog/ ディレクトリ内に個別記事HTMLを配置
6. ナビゲーションに「ブログ」リンクを含める
"""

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
{_build_blog_prompt(blog_posts)}
## データ不足時の対応
- データが空欄・未入力の項目がある場合は、テンプレートに合った自然なプレースホルダーテキストを使用してサイトを生成してください。
- データが不足していてもビルドを中断せず、必ずファイルを出力してください。

## 画像の取り扱い
- ユーザーがアップロードした画像は images/ ディレクトリにあります
- site_dataの各フィールドで "images/xxx.jpg" のようなパスが指定されている場合、その画像を使用してください
- 複数画像は "images/a.jpg,images/b.jpg" のカンマ区切り形式です
- ユーザー画像がない項目は、system_prompt_contextの指示に従いUnsplash等のフリー画像を使用してください
- img タグには必ず alt 属性を適切に設定してください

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
        show_editor(proj_dir, tpl, initial_tab=2)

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
                # 画像フィールド: サムネイルプレビュー + ファイル選択ボタン
                img_path_field = ft.TextField(value=str(val) if val else "", visible=False)
                img_preview = ft.Image(src=str(val) if val else "", width=160, height=120,
                    fit=ft.ImageFit.COVER, border_radius=8, visible=bool(val))
                img_label = ft.Text(
                    os.path.basename(str(val)) if val else "画像を選択",
                    size=11, color=theme["text2"], max_lines=1, overflow=ft.TextOverflow.ELLIPSIS)
                multiple = f.get("multiple", False)

                def _handle_img_pick(files, ipf=img_path_field, ip=img_preview, il=img_label, mult=multiple):
                    if not files: return
                    images_dir = output_dir / "images"
                    if mult:
                        paths = []
                        for fi in files:
                            rel = optimize_image(Path(fi.path), images_dir)
                            paths.append(rel)
                        ipf.value = ",".join(paths)
                        ip.src = str(output_dir / paths[0])
                        ip.visible = True
                        il.value = f"{len(paths)}枚選択済み"
                    else:
                        fi = files[0]
                        rel = optimize_image(Path(fi.path), images_dir)
                        ipf.value = rel
                        ip.src = str(output_dir / rel)
                        ip.visible = True
                        il.value = os.path.basename(rel)
                    page.update()

                picker = ft.FilePicker()
                page.overlay.append(picker)
                exts = ["png", "jpg", "jpeg", "gif", "webp", "svg"]
                async def _do_pick_img(e, p=picker, m=multiple):
                    files = await p.pick_files(
                        dialog_title="画像を選択", allowed_extensions=exts,
                        allow_multiple=m)
                    _handle_img_pick(files, mult=m)
                pick_btn = ft.IconButton(icon=ft.Icons.ADD_PHOTO_ALTERNATE,
                    icon_color=theme["accent"], icon_size=24, tooltip="画像を選択",
                    on_click=_do_pick_img)
                def _clear_img(e, ipf=img_path_field, ip=img_preview, il=img_label):
                    ipf.value = ""; ip.visible = False; il.value = "画像を選択"; page.update()
                clear_btn = ft.IconButton(icon=ft.Icons.CLEAR, icon_color=theme["text2"],
                    icon_size=16, tooltip="クリア", on_click=_clear_img)
                return ft.Column([
                    ft.Text(f["label"], size=12, color=theme["text2"]),
                    img_preview,
                    ft.Row([pick_btn, il, clear_btn], spacing=4),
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

        sections_ui = []
        for sec in tpl.get("data_sections", []):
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

                sections_ui.append(_sec(sec["title"], [lc,
                    ft.Button(content=ft.Text(f"＋ {sec['title']}を追加"),
                        bgcolor=theme["surface"], color=theme["text"], on_click=_open_add_dlg)]))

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
                    sys_prompt=build_system_prompt(str(output_dir.resolve()),data.get("pages",[]),
                        tpl.get("system_prompt_context",""), data.get("wp_theme_ref"),
                        data.get("blog",[]), data.get("site",{}).get("url",""),
                        data.get("seo",{}))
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
                    # サイトマップ自動生成
                    site_url=data.get("site",{}).get("url","")
                    if site_url:
                        generate_sitemap(output_dir,site_url,data.get("pages",[]),data.get("blog",[]))
                        add_log("📋 sitemap.xml / robots.txt 生成",theme["text2"])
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

        def deploy(e):
            method=deploy_method.value
            pc=load_json(proj_dir/"config.json",{})
            pc["deploy_method"]=method
            save_json(proj_dir/"config.json",pc)
            if "Cloudflare" in method: _deploy_cf()
            elif method=="SSH (rsync)": _deploy_ssh()
            elif method=="FTP / FTPS": _deploy_ftp()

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
            ],spacing=10),bgcolor=theme["surface"],border_radius=12,padding=ft.Padding.all(24),
                border=ft.Border.all(1,theme["border"]),width=600),
        ],horizontal_alignment=ft.CrossAxisAlignment.CENTER,scroll=ft.ScrollMode.AUTO),expand=True,padding=ft.Padding.all(20))

        # ── Blog Tab ──
        blog_list_ui = ft.Column(spacing=6)
        blog_count_text = ft.Text("", size=12, color=theme["text2"])

        def _rebuild_blog_list():
            blog_list_ui.controls.clear()
            posts = data.get("blog", [])
            pub = [p for p in posts if p.get("status") == "publish"]
            blog_count_text.value = f"{len(posts)}件の記事（公開: {len(pub)}件）"
            for i, post in enumerate(posts):
                idx = i
                status_icon = "🟢" if post.get("status") == "publish" else "📝"
                def _del_post(e, idx=idx):
                    data["blog"].pop(idx)
                    save_json(proj_dir / "site_data.json", data)
                    _rebuild_blog_list(); page.update()
                def _edit_post(e, idx=idx):
                    _open_blog_edit_dlg(idx)
                blog_list_ui.controls.append(ft.Container(
                    content=ft.Row([
                        ft.Column([
                            ft.Text(f"{status_icon} {post.get('title','無題')}", size=13,
                                weight=ft.FontWeight.W_600, color=theme["text"]),
                            ft.Text(f"{post.get('date','')}  {post.get('category','')}", size=11, color=theme["text2"]),
                        ], expand=True, spacing=2),
                        ft.Row([
                            ft.IconButton(icon=ft.Icons.EDIT_OUTLINED, icon_color=theme["text2"], icon_size=16, on_click=_edit_post),
                            ft.IconButton(icon=ft.Icons.DELETE_OUTLINE, icon_color=theme["text2"], icon_size=16, on_click=_del_post),
                        ], spacing=0),
                    ]),
                    bgcolor=theme["surface"], border_radius=8, padding=ft.Padding.all(10),
                    border=ft.Border.all(1, theme["border"])))
        _rebuild_blog_list()

        def _make_blog_dlg(edit_idx=None):
            existing = data.get("blog", [])[edit_idx] if edit_idx is not None else {}
            is_edit = edit_idx is not None
            dlg_fields = {}
            dlg_controls = []
            for f in BLOG_POST_FIELDS:
                val = existing.get(f["key"], f.get("default", "")) if is_edit else ""
                w = _make_widget(f, val, theme, expand=True)
                dlg_fields[f["key"]] = w
                dlg_controls.append(w)
            def _save_post(e):
                post = {}
                for f in BLOG_POST_FIELDS:
                    post[f["key"]] = _get_widget_value(dlg_fields[f["key"]])
                if not post.get("title"): return
                if not post.get("slug"):
                    post["slug"] = re.sub(r'[^a-z0-9]+', '-', post["title"].lower()).strip('-') or "post"
                if not post.get("status"): post["status"] = "draft"
                if is_edit:
                    data["blog"][edit_idx] = post
                else:
                    data.setdefault("blog", []).append(post)
                save_json(proj_dir / "site_data.json", data)
                _rebuild_blog_list()
                add_log(f"✅ {'更新' if is_edit else '追加'}: {post['title']}", theme["green"])
                dlg.open = False; page.update()
            dlg = ft.AlertDialog(
                title=ft.Text(f"記事を{'編集' if is_edit else '追加'}", size=16, weight=ft.FontWeight.W_600),
                content=ft.Container(width=560, content=ft.Column(dlg_controls, spacing=10,
                    scroll=ft.ScrollMode.AUTO, height=500)),
                actions=[
                    ft.TextButton(content=ft.Text("キャンセル"),
                        on_click=lambda e: (setattr(dlg, 'open', False), page.update())),
                    ft.Button(content=ft.Text("保存" if is_edit else "追加"),
                        bgcolor=theme["accent"], color="white", on_click=_save_post)])
            return dlg

        def _open_blog_add_dlg(e):
            dlg = _make_blog_dlg()
            page.overlay.append(dlg); dlg.open = True; page.update()
        def _open_blog_edit_dlg(idx):
            dlg = _make_blog_dlg(edit_idx=idx)
            page.overlay.append(dlg); dlg.open = True; page.update()

        # WordPress XMLインポート
        def _handle_wp_import(files):
            if not files: return
            fpath = files[0].path
            try:
                posts = import_wordpress_xml(fpath)
                if not posts:
                    add_log("⚠ 記事が見つかりませんでした", "#eab308"); return
                existing = data.get("blog", [])
                existing_slugs = {p.get("slug") for p in existing}
                added = 0
                for p in posts:
                    if p["slug"] not in existing_slugs:
                        existing.append(p)
                        added += 1
                data["blog"] = existing
                save_json(proj_dir / "site_data.json", data)
                _rebuild_blog_list()
                add_log(f"✅ WordPress インポート完了: {added}件追加（{len(posts)}件中）", theme["green"])
            except Exception as ex:
                add_log(f"❌ インポートエラー: {ex}", "#ef4444")
            page.update()

        wp_import_picker = ft.FilePicker()
        page.overlay.append(wp_import_picker)

        async def _do_wp_import():
            files = await wp_import_picker.pick_files(
                dialog_title="WordPress XMLファイルを選択",
                allowed_extensions=["xml"])
            _handle_wp_import(files)

        tab_blog = ft.Container(content=ft.Column([
            ft.Row([
                ft.Text("ブログ記事", size=16, weight=ft.FontWeight.W_700, color=theme["text"]),
                blog_count_text,
            ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
            ft.Divider(color=theme["border"]),
            ft.Row([
                ft.Button(content=ft.Text("＋ 記事を追加"), bgcolor=theme["accent"], color="white",
                    height=36, on_click=_open_blog_add_dlg),
                ft.Button(content=ft.Text("📥 WordPress インポート"), bgcolor=theme["surface"],
                    color=theme["text"], height=36,
                    on_click=lambda e: page.run_task(lambda: _do_wp_import())),
            ], spacing=8),
            blog_list_ui,
        ], spacing=10, scroll=ft.ScrollMode.AUTO), expand=True, padding=ft.Padding.all(20))

        # ── Tabs ──
        tab_bar=ft.TabBar(
            tabs=[ft.Tab(label="📋 データ"),ft.Tab(label="📝 ブログ"),ft.Tab(label="⚡ ビルド"),ft.Tab(label="☁️ デプロイ")],
            label_color=theme["accent"],unselected_label_color=theme["text2"],
            indicator_color=theme["accent"],divider_color=theme["border"],
            label_padding=ft.Padding.symmetric(horizontal=16,vertical=8),
            label_text_style=ft.TextStyle(size=13,weight=ft.FontWeight.W_600))
        tab_view=ft.TabBarView(controls=[tab_data,tab_blog,tab_build,tab_deploy],expand=True)
        tabs=ft.Tabs(selected_index=initial_tab,animation_duration=200,
            content=ft.Column([tab_bar,tab_view],expand=True),length=4,expand=True)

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

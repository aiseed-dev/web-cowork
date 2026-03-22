"""aiseed web creator — MCP サーバー＆システムプロンプト構築"""

import json
from datetime import datetime
from pathlib import Path

from image_utils import load_json, save_json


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


def build_system_prompt(output_dir, pages, context, wp_theme_ref=None, blog_posts=None, site_url="", seo_data=None, mode="direct"):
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

    # ── 共通パート ──
    common = f"""{context}

## ツール
- get_site_data: サイトの全データ取得（pages配列にページ構成も含む）
- get_deploy_config / save_deploy_config: デプロイ設定
- log_action: 操作記録
- Write / Edit / Read / Bash: ファイル操作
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

    proj_dir = str(Path(output_dir).parent)
    if mode == "jinja2":
        # ── 静的ジェネレータモード: Jinja2 テンプレートを生成 ──
        return common + f"""

## 出力モード: 静的ジェネレータ（Jinja2 テンプレート）
HTMLファイルではなく、Jinja2テンプレート (.j2) を生成してください。
生成後、システムが site_data.json + content/*.md で描画して HTML を出力します。

### テンプレート出力先
{output_dir}/_templates/ 以下にテンプレートを配置:
  - _templates/base.j2            … 共通レイアウト（header/nav/footer）
  - _templates/css/style.css.j2   … スタイルシート（動的データを含む場合）
{("".join(f"  - _templates/{p.get('filename','index.html')}.j2\n" for p in pages))}
CSS が site_data に依存しない場合は {output_dir}/css/style.css に直接出力してください。

### コンテンツディレクトリ（content/）
{proj_dir}/content/ にサンプルの Markdown ファイルも生成してください。
Markdown は front matter + 本文の形式:
```
---
title: ページタイトル
template: index.html.j2
---
本文（Markdown）
```

コレクション用:
```
---
title: 記事タイトル
slug: my-post
date: 2024-01-01
---
記事本文
```

ディレクトリ構成:
  - content/index.md, content/about.md …（各ページ）
  - content/blog/2024-01-hello.md …（コレクション）

### テンプレート変数
  - `site` — site_data.site（url, style, color_theme 等）
  - `data` — site_data 全体（data.basic, data.contact, data.items 等）
  - `pages` — ページ構成リスト
  - `content` — Markdown 本文の HTML 変換結果（該当ページの .md があれば）
  - `page` — 該当 .md の front matter（title 等）
  - `item` — コレクション個別テンプレートでの現在の項目

### コレクションテンプレート
ブログ記事・イベント等、1テンプレートから複数ページを生成する場合:
  - ファイル名: _templates/blog/_post.html.j2
  - `item` 変数に各記事データ + `content` に Markdown 本文 HTML

### テンプレートでの Markdown 本文の使い方
```jinja2
{{% block content %}}
  {{% if content %}}
    {{{{ content | safe }}}}
  {{% else %}}
    {{{{ data.basic.description }}}}
  {{% endif %}}
{{% endblock %}}
```
content が空なら site_data からフォールバックする設計にしてください。

### ルール
1. base.j2 に {{% block content %}}{{% endblock %}} を定義し、各ページは {{% extends "base.j2" %}} を使う
2. site_data から来る動的データは {{{{ }}}} で参照。静的な装飾テキストはハードコード
3. get_site_data でデータ構造を確認してからテンプレートを設計する
4. content/ のサンプル .md は site_data の内容を反映した実用的なもので生成する
"""
    else:
        # ── Claude 直接生成モード: HTML を直接書く（従来通り） ──
        return common + f"""

## 出力先（複数ページ構成）
{output_dir}/ 以下に以下のファイルを生成:
  - css/style.css   … 共通スタイルシート
{page_list}
ユーザーが定義したページ構成に従ってください。
"""

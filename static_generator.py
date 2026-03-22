"""aiseed web creator — Jinja2 静的サイトジェネレーター

Claude が生成した .j2 テンプレートと site_data.json から
HTML を再生成する。Claude API 不要で即座にビルドできる。
"""

import json
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from image_utils import load_json


def render_site(project_dir: Path, log_fn=None) -> list[str]:
    """_templates/ 内の .j2 を site_data.json で描画する。
    Returns: 生成したファイルの相対パス一覧。
    """
    output_dir = project_dir / "output"
    templates_dir = output_dir / "_templates"
    data_file = project_dir / "site_data.json"

    if not templates_dir.exists() or not list(templates_dir.rglob("*.j2")):
        raise FileNotFoundError(
            "テンプレートが見つかりません。先に「生成」でサイトを作成してください。")

    data = load_json(data_file, {})
    env = Environment(
        loader=FileSystemLoader(str(templates_dir)),
        autoescape=select_autoescape(["html"]),
        keep_trailing_newline=True,
    )

    generated = []

    for j2_path in sorted(templates_dir.rglob("*.j2")):
        rel = j2_path.relative_to(templates_dir)
        template_name = str(rel)
        out_rel = rel.with_suffix("")  # index.html.j2 → index.html

        # _post.html.j2 等のコレクションテンプレート
        if "_post.html" in rel.name:
            generated.extend(
                _render_collection(env, template_name, out_rel, data,
                                   output_dir, log_fn))
            continue

        tpl = env.get_template(template_name)
        html = tpl.render(site=data.get("site", {}), data=data,
                          pages=data.get("pages", []))
        dest = output_dir / out_rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(html, "utf-8")
        generated.append(str(out_rel))
        if log_fn:
            log_fn(f"  {out_rel}")

    return generated


def _render_collection(env, template_name, out_rel, data, output_dir, log_fn):
    """ブログ記事・イベント等、1テンプレートから複数ページを生成する。"""
    generated = []
    tpl = env.get_template(template_name)
    parent = out_rel.parent  # blog, events 等

    collection_key = str(parent)
    items = data.get(collection_key, [])

    for item in items:
        if item.get("status") == "draft":
            continue
        slug = item.get("slug", "")
        if not slug:
            continue
        dest_rel = parent / f"{slug}.html"
        html = tpl.render(site=data.get("site", {}), data=data,
                          item=item, pages=data.get("pages", []))
        dest = output_dir / dest_rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(html, "utf-8")
        generated.append(str(dest_rel))
        if log_fn:
            log_fn(f"  {dest_rel}")

    return generated

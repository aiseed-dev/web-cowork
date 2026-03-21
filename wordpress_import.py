"""aiseed web creator — WordPress WXR インポート"""

import re
import xml.etree.ElementTree as ET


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

        content_encoded = item.findtext(f"{{{ns['content']}}}encoded", "")
        content = content_encoded.replace("\r\n", "\n")

        excerpt = item.findtext(f"{{{ns['excerpt']}}}encoded", "")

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

    posts.sort(key=lambda p: p.get("date", ""), reverse=True)
    return posts

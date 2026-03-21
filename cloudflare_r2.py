"""aiseed web creator — Cloudflare R2 画像アップロード"""

from pathlib import Path
from urllib.parse import quote

import requests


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
    # Cloudflare R2 REST API upload
    ct_map = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png",
              ".webp": "image/webp", ".gif": "image/gif", ".svg": "image/svg+xml", ".ico": "image/x-icon"}
    count = 0
    for fp in images_dir.rglob("*"):
        if not fp.is_file():
            continue
        rel = fp.relative_to(images_dir).as_posix()
        ct = ct_map.get(fp.suffix.lower(), "application/octet-stream")
        body = fp.read_bytes()
        upload_url = f"https://api.cloudflare.com/client/v4/accounts/{account_id}/r2/buckets/{bucket}/objects/{quote(rel, safe='')}"
        rr = requests.put(upload_url, headers={**headers, "Content-Type": ct}, data=body, timeout=60)
        if rr.ok:
            count += 1
        if log_fn and count % 5 == 0:
            log_fn(f"  R2: {count}枚アップロード中...")
    pub_url = f"https://pub-{account_id[:8]}.r2.dev/{bucket}"
    return count, pub_url

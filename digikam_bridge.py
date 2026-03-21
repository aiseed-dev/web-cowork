"""
digiKam Bridge — digiKam の SQLite データベースから画像・アルバム・タグ情報を読み取る

digiKam はデフォルトで SQLite にメタデータを格納する。
このモジュールは直接 SQLite を読み取り、Digikam-DB ライブラリには依存しない。
（digiKam 実行中はDBがロックされる可能性があるため注意）
"""

import sqlite3
from pathlib import Path
from typing import Optional


# ── digiKam DB 自動検出 ──

_DEFAULT_DB_LOCATIONS = [
    # Linux
    Path.home() / ".local" / "share" / "digikam",
    Path.home() / "Pictures",
    # macOS
    Path.home() / "Library" / "Application Support" / "digikam",
    # Windows (WSL path)
    Path.home() / "AppData" / "Local" / "digikam",
]

CORE_DB_NAME = "digikam4.db"
THUMBS_DB_NAME = "thumbnails-digikam.db"


def find_digikam_db(custom_path: str = "") -> Optional[Path]:
    """digiKam のコアDBファイルを探す。custom_path があればそちらを優先。"""
    if custom_path:
        p = Path(custom_path).expanduser()
        if p.is_file() and p.name.endswith(".db"):
            return p
        if p.is_dir():
            candidate = p / CORE_DB_NAME
            if candidate.exists():
                return candidate
            # フォルダ内に digikam*.db があれば使う
            for f in sorted(p.glob("digikam*.db")):
                return f
        return None
    # 自動検出
    for loc in _DEFAULT_DB_LOCATIONS:
        candidate = loc / CORE_DB_NAME
        if candidate.exists():
            return candidate
    return None


# ── DB 接続ヘルパー ──

def _connect(db_path: Path) -> sqlite3.Connection:
    """読み取り専用で接続"""
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


# ── アルバムルート（コレクション基底パス）取得 ──

def get_album_roots(db_path: Path) -> list[dict]:
    """AlbumRoots テーブルからコレクションの基底ディレクトリ一覧を取得。
    Returns: [{"id": int, "label": str, "path": str, "type": int}, ...]
    """
    conn = _connect(db_path)
    try:
        rows = conn.execute(
            "SELECT id, label, specificPath, type FROM AlbumRoots ORDER BY id"
        ).fetchall()
        results = []
        for r in rows:
            path = r["specificPath"] or ""
            # digiKam は volumeId + specificPath でフルパスを構成するが、
            # ローカルの場合 specificPath がフルパスになっていることが多い
            results.append({
                "id": r["id"],
                "label": r["label"] or path,
                "path": path.rstrip("/"),
                "type": r["type"],
            })
        return results
    finally:
        conn.close()


# ── アルバム一覧 ──

def get_albums(db_path: Path, root_id: int = 0) -> list[dict]:
    """アルバム（ディレクトリ）一覧を取得。
    Returns: [{"id": int, "root_id": int, "path": str, "caption": str, "date": str, "icon": int}, ...]
    """
    conn = _connect(db_path)
    try:
        q = "SELECT id, albumRoot, relativePath, caption, date, icon FROM Albums"
        params: list = []
        if root_id:
            q += " WHERE albumRoot = ?"
            params.append(root_id)
        q += " ORDER BY relativePath"
        rows = conn.execute(q, params).fetchall()
        return [
            {
                "id": r["id"],
                "root_id": r["albumRoot"],
                "path": r["relativePath"] or "/",
                "caption": r["caption"] or "",
                "date": r["date"] or "",
                "icon": r["icon"] or 0,
            }
            for r in rows
        ]
    finally:
        conn.close()


# ── タグ一覧（階層構造） ──

def get_tags(db_path: Path) -> list[dict]:
    """タグ一覧を取得（階層付き）。
    Returns: [{"id": int, "pid": int, "name": str, "icon": str}, ...]
    """
    conn = _connect(db_path)
    try:
        rows = conn.execute(
            "SELECT id, pid, name, icon FROM Tags ORDER BY pid, name"
        ).fetchall()
        return [
            {"id": r["id"], "pid": r["pid"], "name": r["name"] or "", "icon": r["icon"] or ""}
            for r in rows
        ]
    finally:
        conn.close()


def build_tag_tree(tags: list[dict]) -> list[dict]:
    """フラットなタグリストを階層ツリーに変換。
    Returns: [{"id", "name", "icon", "children": [...]}, ...]
    """
    by_id = {t["id"]: {**t, "children": []} for t in tags}
    roots = []
    for t in tags:
        node = by_id[t["id"]]
        parent = by_id.get(t["pid"])
        if parent and t["pid"] != 0:
            parent["children"].append(node)
        else:
            roots.append(node)
    return roots


# ── 画像一覧 ──

def get_images(
    db_path: Path,
    album_id: int = 0,
    tag_id: int = 0,
    rating_min: int = 0,
    limit: int = 200,
    offset: int = 0,
) -> list[dict]:
    """条件に合う画像一覧を取得。
    Returns: [{"id": int, "name": str, "album_id": int, "album_path": str,
               "root_path": str, "rating": int, "caption": str, "tags": [str, ...]}, ...]
    """
    conn = _connect(db_path)
    try:
        # ベースクエリ: Images + Albums + AlbumRoots を JOIN
        q = """
            SELECT i.id, i.name, i.album AS album_id,
                   a.relativePath AS album_path,
                   ar.specificPath AS root_path,
                   COALESCE(ii.rating, 0) AS rating,
                   COALESCE(ic.comment, '') AS caption
            FROM Images i
            JOIN Albums a ON i.album = a.id
            JOIN AlbumRoots ar ON a.albumRoot = ar.id
            LEFT JOIN ImageInformation ii ON i.id = ii.imageid
            LEFT JOIN ImageComments ic ON i.id = ic.imageid AND ic.type = 1
            WHERE i.category = 1
        """
        params: list = []

        if album_id:
            q += " AND i.album = ?"
            params.append(album_id)
        if tag_id:
            q += " AND i.id IN (SELECT imageid FROM ImageTags WHERE tagid = ?)"
            params.append(tag_id)
        if rating_min > 0:
            q += " AND COALESCE(ii.rating, 0) >= ?"
            params.append(rating_min)

        q += " ORDER BY i.name LIMIT ? OFFSET ?"
        params.extend([limit, offset])

        rows = conn.execute(q, params).fetchall()

        # 画像IDリストからタグを一括取得
        image_ids = [r["id"] for r in rows]
        tag_map: dict[int, list[str]] = {}
        if image_ids:
            placeholders = ",".join("?" * len(image_ids))
            tag_rows = conn.execute(
                f"""SELECT it.imageid, t.name
                    FROM ImageTags it JOIN Tags t ON it.tagid = t.id
                    WHERE it.imageid IN ({placeholders})""",
                image_ids,
            ).fetchall()
            for tr in tag_rows:
                tag_map.setdefault(tr["imageid"], []).append(tr["name"])

        results = []
        for r in rows:
            root = (r["root_path"] or "").rstrip("/")
            album = r["album_path"] or ""
            full_path = f"{root}{album}/{r['name']}"
            results.append({
                "id": r["id"],
                "name": r["name"],
                "album_id": r["album_id"],
                "album_path": album,
                "root_path": root,
                "full_path": full_path,
                "rating": r["rating"],
                "caption": r["caption"],
                "tags": tag_map.get(r["id"], []),
            })
        return results
    finally:
        conn.close()


# ── 画像のフルパスを取得 ──

def get_image_full_path(db_path: Path, image_id: int) -> Optional[str]:
    """画像IDからフルファイルパスを返す"""
    conn = _connect(db_path)
    try:
        row = conn.execute(
            """SELECT ar.specificPath, a.relativePath, i.name
               FROM Images i
               JOIN Albums a ON i.album = a.id
               JOIN AlbumRoots ar ON a.albumRoot = ar.id
               WHERE i.id = ?""",
            (image_id,),
        ).fetchone()
        if not row:
            return None
        root = (row["specificPath"] or "").rstrip("/")
        album = row["relativePath"] or ""
        return f"{root}{album}/{row['name']}"
    finally:
        conn.close()


# ── 画像メタデータ（EXIF等）取得 ──

def get_image_metadata(db_path: Path, image_id: int) -> dict:
    """ImageMetadata テーブルから EXIF 情報を取得"""
    conn = _connect(db_path)
    try:
        row = conn.execute(
            "SELECT * FROM ImageMetadata WHERE imageid = ?", (image_id,)
        ).fetchone()
        if not row:
            return {}
        return dict(row)
    finally:
        conn.close()


# ── タグで画像数をカウント ──

def count_images_by_tag(db_path: Path) -> list[dict]:
    """各タグに紐づく画像数を返す。
    Returns: [{"tag_id": int, "tag_name": str, "count": int}, ...]
    """
    conn = _connect(db_path)
    try:
        rows = conn.execute(
            """SELECT t.id AS tag_id, t.name AS tag_name, COUNT(it.imageid) AS cnt
               FROM Tags t
               LEFT JOIN ImageTags it ON t.id = it.tagid
               GROUP BY t.id
               HAVING cnt > 0
               ORDER BY cnt DESC"""
        ).fetchall()
        return [{"tag_id": r["tag_id"], "tag_name": r["tag_name"], "count": r["cnt"]} for r in rows]
    finally:
        conn.close()


# ── アルバムごとの画像数 ──

def count_images_by_album(db_path: Path) -> list[dict]:
    """各アルバムの画像数を返す。"""
    conn = _connect(db_path)
    try:
        rows = conn.execute(
            """SELECT a.id, a.relativePath AS path, ar.specificPath AS root_path,
                      COUNT(i.id) AS cnt
               FROM Albums a
               JOIN AlbumRoots ar ON a.albumRoot = ar.id
               LEFT JOIN Images i ON i.album = a.id AND i.category = 1
               GROUP BY a.id
               HAVING cnt > 0
               ORDER BY a.relativePath"""
        ).fetchall()
        return [
            {"album_id": r["id"], "path": r["path"], "root_path": (r["root_path"] or "").rstrip("/"),
             "count": r["cnt"]}
            for r in rows
        ]
    finally:
        conn.close()


# ── ユーティリティ ──

def is_valid_db(db_path: Path) -> bool:
    """指定パスが有効な digiKam DB かどうかチェック"""
    if not db_path or not db_path.exists():
        return False
    try:
        conn = _connect(db_path)
        # AlbumRoots テーブルの存在確認
        conn.execute("SELECT COUNT(*) FROM AlbumRoots").fetchone()
        conn.close()
        return True
    except Exception:
        return False


def get_db_stats(db_path: Path) -> dict:
    """DB の基本統計を返す"""
    conn = _connect(db_path)
    try:
        img_count = conn.execute("SELECT COUNT(*) AS c FROM Images WHERE category = 1").fetchone()["c"]
        album_count = conn.execute("SELECT COUNT(*) AS c FROM Albums").fetchone()["c"]
        tag_count = conn.execute("SELECT COUNT(*) AS c FROM Tags").fetchone()["c"]
        return {"images": img_count, "albums": album_count, "tags": tag_count}
    finally:
        conn.close()


# ── ギャラリー向け一括エクスポート ──

def export_for_gallery(db_path: Path, image_ids: list[int]) -> list[dict]:
    """選択した画像をギャラリーテンプレート用のデータに変換。
    Returns: [{"photo": "", "caption": str, "tags": str, "date": str, "rating": str}, ...]
    """
    rating_map = {5: "★★★★★", 4: "★★★★", 3: "★★★", 2: "★★", 1: "★", 0: "なし"}
    conn = _connect(db_path)
    try:
        results = []
        for img_id in image_ids:
            # 基本情報
            row = conn.execute(
                """SELECT i.name, ar.specificPath, a.relativePath,
                          COALESCE(ii.rating, 0) AS rating,
                          COALESCE(ic.comment, '') AS caption,
                          COALESCE(ii.creationDate, '') AS creation_date
                   FROM Images i
                   JOIN Albums a ON i.album = a.id
                   JOIN AlbumRoots ar ON a.albumRoot = ar.id
                   LEFT JOIN ImageInformation ii ON i.id = ii.imageid
                   LEFT JOIN ImageComments ic ON i.id = ic.imageid AND ic.type = 1
                   WHERE i.id = ?""",
                (img_id,),
            ).fetchone()
            if not row:
                continue
            # タグ
            tag_rows = conn.execute(
                "SELECT t.name FROM ImageTags it JOIN Tags t ON it.tagid = t.id WHERE it.imageid = ?",
                (img_id,),
            ).fetchall()
            tags = [t["name"] for t in tag_rows if t["name"] and t["name"] != "_Digikam_Internal_Tags_"]

            # 日付をフォーマット
            date_str = ""
            if row["creation_date"]:
                try:
                    date_str = row["creation_date"][:10]  # YYYY-MM-DD
                except (IndexError, TypeError):
                    pass

            results.append({
                "photo": "",  # optimize_image 後にパスが入る
                "caption": row["caption"],
                "tags": ", ".join(tags),
                "date": date_str,
                "rating": rating_map.get(row["rating"], "なし"),
                "_source_path": f"{(row['specificPath'] or '').rstrip('/')}{row['relativePath'] or ''}/{row['name']}",
                "_image_id": img_id,
            })
        return results
    finally:
        conn.close()

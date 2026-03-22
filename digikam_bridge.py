"""
digiKam Bridge — digiKam の SQLite / MySQL データベースから画像・アルバム・タグ情報を読み取る

digiKam はデフォルトで SQLite にメタデータを格納するが、MySQL/MariaDB にも対応する。
テーブルスキーマは SQLite / MySQL で同一。
このモジュールは直接 DB を読み取り、Digikam-DB ライブラリには依存しない。
（digiKam 実行中はDBがロックされる可能性があるため注意）
"""

import sqlite3
from pathlib import Path
from typing import Optional, Union


# ── 接続設定の型 ──

class SQLiteConfig:
    """SQLite 接続設定"""
    __slots__ = ("path",)

    def __init__(self, path: Path):
        self.path = path

    def __repr__(self):
        return f"SQLiteConfig({self.path})"


class MySQLConfig:
    """MySQL/MariaDB 接続設定"""
    __slots__ = ("host", "port", "user", "password", "database")

    def __init__(self, host: str = "127.0.0.1", port: int = 3306,
                 user: str = "digikam", password: str = "",
                 database: str = "digikam"):
        self.host = host
        self.port = port
        self.user = user
        self.password = password
        self.database = database

    def __repr__(self):
        return f"MySQLConfig({self.user}@{self.host}:{self.port}/{self.database})"


DBConfig = Union[SQLiteConfig, MySQLConfig]


# ── digiKam DB 自動検出 (SQLite) ──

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
            for f in sorted(p.glob("digikam*.db")):
                return f
        return None
    for loc in _DEFAULT_DB_LOCATIONS:
        candidate = loc / CORE_DB_NAME
        if candidate.exists():
            return candidate
    return None


# ── DB 接続の抽象化 ──

class _DBConnection:
    """SQLite / MySQL を統一的に扱うラッパー。
    - placeholder: SQLite='?', MySQL='%s'
    - row は dict としてアクセス可能
    """

    def __init__(self, config: DBConfig):
        self._config = config
        self._is_mysql = isinstance(config, MySQLConfig)
        if self._is_mysql:
            import MySQLdb
            self._conn = MySQLdb.connect(
                host=config.host, port=config.port,
                user=config.user, passwd=config.password,
                db=config.database, charset="utf8mb4",
                use_unicode=True,
            )
            import MySQLdb.cursors
            self._cursor_class = MySQLdb.cursors.DictCursor
        else:
            self._conn = sqlite3.connect(
                f"file:{config.path}?mode=ro", uri=True
            )
            self._conn.row_factory = sqlite3.Row
            self._cursor_class = None

    @property
    def placeholder(self) -> str:
        return "%s" if self._is_mysql else "?"

    def execute(self, sql: str, params=None) -> list[dict]:
        """SQL を実行して結果を list[dict] で返す"""
        if self._is_mysql:
            cur = self._conn.cursor(self._cursor_class)
        else:
            cur = self._conn.cursor()
        if params:
            cur.execute(sql, params)
        else:
            cur.execute(sql)
        rows = cur.fetchall()
        if self._is_mysql:
            return [dict(r) for r in rows]
        else:
            return [dict(r) for r in rows]

    def execute_one(self, sql: str, params=None) -> Optional[dict]:
        """SQL を実行して最初の1行を返す（なければ None）"""
        rows = self.execute(sql, params)
        return rows[0] if rows else None

    def close(self):
        self._conn.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def _connect(config: DBConfig) -> _DBConnection:
    return _DBConnection(config)


# ── 後方互換: Path を受け取った場合は SQLiteConfig に変換 ──

def _ensure_config(config_or_path) -> DBConfig:
    if isinstance(config_or_path, (SQLiteConfig, MySQLConfig)):
        return config_or_path
    return SQLiteConfig(Path(config_or_path))


# ── アルバムルート（コレクション基底パス）取得 ──

def get_album_roots(db_config) -> list[dict]:
    """AlbumRoots テーブルからコレクションの基底ディレクトリ一覧を取得。"""
    cfg = _ensure_config(db_config)
    with _connect(cfg) as conn:
        rows = conn.execute(
            "SELECT id, label, specificPath, type FROM AlbumRoots ORDER BY id"
        )
        results = []
        for r in rows:
            path = r["specificPath"] or ""
            results.append({
                "id": r["id"],
                "label": r["label"] or path,
                "path": path.rstrip("/"),
                "type": r["type"],
            })
        return results


# ── アルバム一覧 ──

def get_albums(db_config, root_id: int = 0) -> list[dict]:
    """アルバム（ディレクトリ）一覧を取得。"""
    cfg = _ensure_config(db_config)
    with _connect(cfg) as conn:
        ph = conn.placeholder
        q = "SELECT id, albumRoot, relativePath, caption, date, icon FROM Albums"
        params: list = []
        if root_id:
            q += f" WHERE albumRoot = {ph}"
            params.append(root_id)
        q += " ORDER BY relativePath"
        rows = conn.execute(q, params or None)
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


# ── タグ一覧（階層構造） ──

def get_tags(db_config) -> list[dict]:
    """タグ一覧を取得（階層付き）。"""
    cfg = _ensure_config(db_config)
    with _connect(cfg) as conn:
        rows = conn.execute(
            "SELECT id, pid, name, icon FROM Tags ORDER BY pid, name"
        )
        return [
            {"id": r["id"], "pid": r["pid"], "name": r["name"] or "", "icon": r["icon"] or ""}
            for r in rows
        ]


def build_tag_tree(tags: list[dict]) -> list[dict]:
    """フラットなタグリストを階層ツリーに変換。"""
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
    db_config,
    album_id: int = 0,
    tag_id: int = 0,
    rating_min: int = 0,
    limit: int = 200,
    offset: int = 0,
) -> list[dict]:
    """条件に合う画像一覧を取得。"""
    cfg = _ensure_config(db_config)
    with _connect(cfg) as conn:
        ph = conn.placeholder
        q = f"""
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
            q += f" AND i.album = {ph}"
            params.append(album_id)
        if tag_id:
            q += f" AND i.id IN (SELECT imageid FROM ImageTags WHERE tagid = {ph})"
            params.append(tag_id)
        if rating_min > 0:
            q += f" AND COALESCE(ii.rating, 0) >= {ph}"
            params.append(rating_min)

        q += f" ORDER BY i.name LIMIT {ph} OFFSET {ph}"
        params.extend([limit, offset])

        rows = conn.execute(q, params)

        image_ids = [r["id"] for r in rows]
        tag_map: dict[int, list[str]] = {}
        if image_ids:
            placeholders = ",".join(ph for _ in image_ids)
            tag_rows = conn.execute(
                f"""SELECT it.imageid, t.name
                    FROM ImageTags it JOIN Tags t ON it.tagid = t.id
                    WHERE it.imageid IN ({placeholders})""",
                image_ids,
            )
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


# ── 画像のフルパスを取得 ──

def get_image_full_path(db_config, image_id: int) -> Optional[str]:
    """画像IDからフルファイルパスを返す"""
    cfg = _ensure_config(db_config)
    with _connect(cfg) as conn:
        ph = conn.placeholder
        row = conn.execute_one(
            f"""SELECT ar.specificPath, a.relativePath, i.name
               FROM Images i
               JOIN Albums a ON i.album = a.id
               JOIN AlbumRoots ar ON a.albumRoot = ar.id
               WHERE i.id = {ph}""",
            (image_id,),
        )
        if not row:
            return None
        root = (row["specificPath"] or "").rstrip("/")
        album = row["relativePath"] or ""
        return f"{root}{album}/{row['name']}"


# ── 画像メタデータ（EXIF等）取得 ──

def get_image_metadata(db_config, image_id: int) -> dict:
    """ImageMetadata テーブルから EXIF 情報を取得"""
    cfg = _ensure_config(db_config)
    with _connect(cfg) as conn:
        ph = conn.placeholder
        row = conn.execute_one(
            f"SELECT * FROM ImageMetadata WHERE imageid = {ph}", (image_id,)
        )
        return row or {}


# ── タグで画像数をカウント ──

def count_images_by_tag(db_config) -> list[dict]:
    """各タグに紐づく画像数を返す。"""
    cfg = _ensure_config(db_config)
    with _connect(cfg) as conn:
        rows = conn.execute(
            """SELECT t.id AS tag_id, t.name AS tag_name, COUNT(it.imageid) AS cnt
               FROM Tags t
               LEFT JOIN ImageTags it ON t.id = it.tagid
               GROUP BY t.id
               HAVING cnt > 0
               ORDER BY cnt DESC"""
        )
        return [{"tag_id": r["tag_id"], "tag_name": r["tag_name"], "count": r["cnt"]} for r in rows]


# ── アルバムごとの画像数 ──

def count_images_by_album(db_config) -> list[dict]:
    """各アルバムの画像数を返す。"""
    cfg = _ensure_config(db_config)
    with _connect(cfg) as conn:
        rows = conn.execute(
            """SELECT a.id, a.relativePath AS path, ar.specificPath AS root_path,
                      COUNT(i.id) AS cnt
               FROM Albums a
               JOIN AlbumRoots ar ON a.albumRoot = ar.id
               LEFT JOIN Images i ON i.album = a.id AND i.category = 1
               GROUP BY a.id
               HAVING cnt > 0
               ORDER BY a.relativePath"""
        )
        return [
            {"album_id": r["id"], "path": r["path"], "root_path": (r["root_path"] or "").rstrip("/"),
             "count": r["cnt"]}
            for r in rows
        ]


# ── ユーティリティ ──

def is_valid_db(db_config) -> bool:
    """指定設定が有効な digiKam DB かどうかチェック"""
    cfg = _ensure_config(db_config)
    if isinstance(cfg, SQLiteConfig):
        if not cfg.path or not cfg.path.exists():
            return False
    try:
        with _connect(cfg) as conn:
            conn.execute("SELECT COUNT(*) FROM AlbumRoots")
        return True
    except Exception:
        return False


def is_mysql_available() -> bool:
    """MySQLdb (mysqlclient) がインストールされているか"""
    try:
        import MySQLdb  # noqa: F401
        return True
    except ImportError:
        return False


def get_db_stats(db_config) -> dict:
    """DB の基本統計を返す"""
    cfg = _ensure_config(db_config)
    with _connect(cfg) as conn:
        img = conn.execute_one("SELECT COUNT(*) AS c FROM Images WHERE category = 1")
        alb = conn.execute_one("SELECT COUNT(*) AS c FROM Albums")
        tag = conn.execute_one("SELECT COUNT(*) AS c FROM Tags")
        return {
            "images": img["c"] if img else 0,
            "albums": alb["c"] if alb else 0,
            "tags": tag["c"] if tag else 0,
        }


# ── ギャラリー向け一括エクスポート ──

def export_for_gallery(db_config, image_ids: list[int]) -> list[dict]:
    """選択した画像をギャラリーテンプレート用のデータに変換。"""
    rating_map = {5: "★★★★★", 4: "★★★★", 3: "★★★", 2: "★★", 1: "★", 0: "なし"}
    cfg = _ensure_config(db_config)
    with _connect(cfg) as conn:
        ph = conn.placeholder
        results = []
        for img_id in image_ids:
            row = conn.execute_one(
                f"""SELECT i.name, ar.specificPath, a.relativePath,
                          COALESCE(ii.rating, 0) AS rating,
                          COALESCE(ic.comment, '') AS caption,
                          COALESCE(ii.creationDate, '') AS creation_date
                   FROM Images i
                   JOIN Albums a ON i.album = a.id
                   JOIN AlbumRoots ar ON a.albumRoot = ar.id
                   LEFT JOIN ImageInformation ii ON i.id = ii.imageid
                   LEFT JOIN ImageComments ic ON i.id = ic.imageid AND ic.type = 1
                   WHERE i.id = {ph}""",
                (img_id,),
            )
            if not row:
                continue
            tag_rows = conn.execute(
                f"SELECT t.name FROM ImageTags it JOIN Tags t ON it.tagid = t.id WHERE it.imageid = {ph}",
                (img_id,),
            )
            tags = [t["name"] for t in tag_rows if t["name"] and t["name"] != "_Digikam_Internal_Tags_"]

            date_str = ""
            if row["creation_date"]:
                try:
                    date_str = row["creation_date"][:10]
                except (IndexError, TypeError):
                    pass

            results.append({
                "photo": "",
                "caption": row["caption"],
                "tags": ", ".join(tags),
                "date": date_str,
                "rating": rating_map.get(row["rating"], "なし"),
                "_source_path": f"{(row['specificPath'] or '').rstrip('/')}{row['relativePath'] or ''}/{row['name']}",
                "_image_id": img_id,
            })
        return results

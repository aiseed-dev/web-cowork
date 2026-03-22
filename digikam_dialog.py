"""aiseed web creator — digiKam ブラウザダイアログ"""

import json, os
from pathlib import Path

import flet as ft

import digikam_bridge as dkb
from image_utils import CONFIG_FILE, optimize_image


# ── 設定から DB 接続情報を復元 ──

def _load_db_config(config: dict) -> dkb.DBConfig | None:
    """config dict から DBConfig を復元する。"""
    backend = config.get("digikam_backend", "sqlite")
    if backend == "mysql":
        mysql_cfg = config.get("digikam_mysql", {})
        if mysql_cfg.get("host"):
            return dkb.MySQLConfig(
                host=mysql_cfg.get("host", "127.0.0.1"),
                port=int(mysql_cfg.get("port", 3306)),
                user=mysql_cfg.get("user", "digikam"),
                password=mysql_cfg.get("password", ""),
                database=mysql_cfg.get("database", "digikam"),
            )
        return None
    else:
        db_path_str = config.get("digikam_db_path", "") or os.environ.get("DIGIKAM_DB_HINT", "")
        db_path = dkb.find_digikam_db(db_path_str)
        if db_path:
            return dkb.SQLiteConfig(db_path)
        return None


def _save_db_config(config: dict, db_cfg: dkb.DBConfig):
    """DBConfig を config dict に保存する。"""
    if isinstance(db_cfg, dkb.MySQLConfig):
        config["digikam_backend"] = "mysql"
        config["digikam_mysql"] = {
            "host": db_cfg.host,
            "port": db_cfg.port,
            "user": db_cfg.user,
            "password": db_cfg.password,
            "database": db_cfg.database,
        }
    else:
        config["digikam_backend"] = "sqlite"
        config["digikam_db_path"] = str(db_cfg.path)


def open_digikam_browser(page: ft.Page, theme: dict, output_dir: Path,
                         multiple: bool, on_select):
    """digiKam の画像をアルバム・タグで閲覧して選択するダイアログを開く。
    on_select(selected_paths: list[Path]) — 選択完了時コールバック。
    """
    config = {}
    if CONFIG_FILE.exists():
        try: config = json.loads(CONFIG_FILE.read_text("utf-8"))
        except Exception: pass

    db_cfg = _load_db_config(config)

    if not db_cfg or not dkb.is_valid_db(db_cfg):
        _show_setup_dialog(page, theme, config, output_dir, multiple, on_select)
        return

    _show_browser(page, theme, db_cfg, output_dir, multiple, on_select)


# ── 設定ダイアログ ──

def _show_setup_dialog(page: ft.Page, theme: dict, config: dict,
                       output_dir: Path, multiple: bool, on_select):
    """SQLite / MySQL 切り替え付きの設定ダイアログ"""
    has_mysql = dkb.is_mysql_available()
    status_text = ft.Text("", size=12, color=theme["text2"])

    # --- SQLite 用フィールド ---
    path_input = ft.TextField(
        label="digiKam データベースのパス",
        hint_text="例: /home/user/Pictures/digikam4.db",
        border_color=theme["border"], focused_border_color=theme["accent"],
        bgcolor=theme["surface"], text_style=ft.TextStyle(color=theme["text"], size=13),
        label_style=ft.TextStyle(color=theme["text2"], size=12), border_radius=8,
        content_padding=ft.Padding.symmetric(horizontal=12, vertical=10), expand=True)
    auto = dkb.find_digikam_db()
    if auto:
        path_input.value = str(auto)

    sqlite_fields = ft.Column([
        ft.Text("digiKam のデータベースファイル（digikam4.db）の場所を指定してください。\n"
                 "通常は ~/Pictures や ~/.local/share/digikam にあります。",
                 size=12, color=theme["text2"]),
        ft.Container(height=4),
        path_input,
    ], tight=True, visible=True)

    # --- MySQL 用フィールド ---
    _ts = ft.TextStyle(color=theme["text"], size=13)
    _ls = ft.TextStyle(color=theme["text2"], size=12)
    _kw = dict(border_color=theme["border"], focused_border_color=theme["accent"],
               bgcolor=theme["surface"], text_style=_ts, label_style=_ls,
               border_radius=8,
               content_padding=ft.Padding.symmetric(horizontal=12, vertical=10))

    mysql_cfg = config.get("digikam_mysql", {})
    host_input = ft.TextField(label="ホスト", value=mysql_cfg.get("host", "127.0.0.1"), expand=True, **_kw)
    port_input = ft.TextField(label="ポート", value=str(mysql_cfg.get("port", 3306)), width=100, **_kw)
    user_input = ft.TextField(label="ユーザー名", value=mysql_cfg.get("user", "digikam"), expand=True, **_kw)
    pass_input = ft.TextField(label="パスワード", value=mysql_cfg.get("password", ""),
                              password=True, can_reveal_password=True, expand=True, **_kw)
    dbname_input = ft.TextField(label="データベース名", value=mysql_cfg.get("database", "digikam"), expand=True, **_kw)

    mysql_note = ""
    if not has_mysql:
        mysql_note = "mysqlclient が未インストールです。\npip install mysqlclient を実行してください。"

    mysql_fields = ft.Column([
        ft.Text("digiKam が使用する MySQL/MariaDB サーバーの接続情報を入力してください。\n"
                 "WordPress と同じ MySQL サーバーを共有できます。",
                 size=12, color=theme["text2"]),
        ft.Container(height=4),
        ft.Row([host_input, port_input], spacing=8),
        ft.Row([user_input, pass_input], spacing=8),
        dbname_input,
        ft.Text(mysql_note, size=11, color="#e57373") if mysql_note else ft.Container(),
    ], tight=True, visible=False)

    # --- バックエンド切り替え ---
    current_backend = config.get("digikam_backend", "sqlite")

    def _on_backend_change(e):
        is_mysql = e.control.value == "mysql"
        sqlite_fields.visible = not is_mysql
        mysql_fields.visible = is_mysql
        page.update()

    backend_toggle = ft.RadioGroup(
        value=current_backend,
        on_change=_on_backend_change,
        content=ft.Row([
            ft.Radio(value="sqlite", label="SQLite（ファイル）"),
            ft.Radio(value="mysql", label="MySQL / MariaDB"),
        ], spacing=16),
    )

    if current_backend == "mysql":
        sqlite_fields.visible = False
        mysql_fields.visible = True

    # --- 保存 ---
    def _save(e):
        if backend_toggle.value == "mysql":
            if not has_mysql:
                status_text.value = "mysqlclient をインストールしてください"
                status_text.color = "#e57373"
                page.update()
                return
            cfg = dkb.MySQLConfig(
                host=host_input.value.strip() or "127.0.0.1",
                port=int(port_input.value.strip() or "3306"),
                user=user_input.value.strip() or "digikam",
                password=pass_input.value or "",
                database=dbname_input.value.strip() or "digikam",
            )
        else:
            p = path_input.value.strip()
            found = dkb.find_digikam_db(p)
            if not found:
                status_text.value = "有効な digiKam データベースが見つかりません"
                status_text.color = "#e57373"
                page.update()
                return
            cfg = dkb.SQLiteConfig(found)

        if not dkb.is_valid_db(cfg):
            status_text.value = "データベースに接続できません。設定を確認してください。"
            status_text.color = "#e57373"
            page.update()
            return

        _save_db_config(config, cfg)
        CONFIG_FILE.write_text(json.dumps(config, ensure_ascii=False, indent=2), "utf-8")
        page.pop_dialog()
        open_digikam_browser(page, theme, output_dir, multiple, on_select)

    setup_dlg = ft.AlertDialog(
        title=ft.Text("digiKam データベースの設定", size=16, weight=ft.FontWeight.W_600,
                      color=theme["text"]),
        content=ft.Column([
            backend_toggle,
            ft.Container(height=4),
            sqlite_fields,
            mysql_fields,
            status_text,
        ], tight=True, width=520),
        actions=[
            ft.TextButton("キャンセル", on_click=lambda e: page.pop_dialog()),
            ft.Button(content=ft.Text("保存して開く"), bgcolor=theme["accent"],
                      color="white", on_click=_save),
        ],
        bgcolor=theme["dark"],
    )
    page.show_dialog(setup_dlg)


# ── ブラウザ本体 ──

def _show_browser(page: ft.Page, theme: dict, db_cfg: dkb.DBConfig,
                  output_dir: Path, multiple: bool, on_select):
    """digiKam ブラウザ本体"""
    stats = dkb.get_db_stats(db_cfg)
    albums = dkb.count_images_by_album(db_cfg)
    tag_counts = dkb.count_images_by_tag(db_cfg)
    selected: list[dict] = []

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
                             fit=ft.BoxFit.COVER, border_radius=6),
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
        images = dkb.get_images(db_cfg, album_id=album_id, limit=200)
        _render_images(images)

    def _load_tag(e, tag_id: int):
        images = dkb.get_images(db_cfg, tag_id=tag_id, limit=200)
        _render_images(images)

    def _load_rated(e):
        images = dkb.get_images(db_cfg, rating_min=3, limit=200)
        _render_images(images)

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

    tag_list = ft.Column(spacing=2, scroll=ft.ScrollMode.AUTO)
    for t in tag_counts[:50]:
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

    rated_btn = ft.Container(
        content=ft.Row([
            ft.Icon(ft.Icons.STAR, size=16, color="#ffc107"),
            ft.Text("★3以上", size=11, color=theme["text"]),
        ], spacing=4),
        padding=ft.Padding.symmetric(horizontal=8, vertical=6),
        border_radius=4, ink=True, on_click=lambda e: _load_rated(e),
    )

    # DB種別ラベル
    if isinstance(db_cfg, dkb.MySQLConfig):
        db_label = f"digiKam MySQL ({stats['images']}枚)"
    else:
        db_label = f"digiKam ({stats['images']}枚)"

    sidebar = ft.Container(
        content=ft.Column([
            ft.Text(db_label, size=13,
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
        images_dir = output_dir / "images"
        result_paths = []
        for img in selected:
            src = Path(img["full_path"])
            if src.exists():
                rel = optimize_image(src, images_dir)
                result_paths.append(rel)
        page.pop_dialog()
        if result_paths:
            on_select(result_paths, selected)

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
            ft.TextButton("キャンセル", on_click=lambda e: page.pop_dialog()),
            ft.Button(content=ft.Text("選択した画像を使う"), bgcolor=theme["accent"],
                      color="white", on_click=_confirm),
        ],
        bgcolor=theme["dark"],
    )
    page.show_dialog(browser_dlg)

    if albums:
        init_images = dkb.get_images(db_cfg, album_id=albums[0]["album_id"], limit=200)
        _render_images(init_images)

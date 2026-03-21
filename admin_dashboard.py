"""aiseed web creator — 管理ダッシュボード（Flet タブ）

問い合わせ管理、アクセス解析、イベント状況を
aiseed アプリ内で表示。サーバー不要、Cloudflare API + GA API をローカルから直接叩く。
"""

import json, threading
from pathlib import Path
from datetime import datetime, timedelta

import flet as ft
import requests

from image_utils import load_json, save_json


# ── R2 問い合わせ取得 ──

def _fetch_r2_inbox(account_id: str, token: str, bucket: str):
    """R2 バケットから問い合わせ JSON 一覧を取得。
    Returns: list[dict] (各問い合わせ) or error string"""
    if not account_id or not token:
        return "Account ID または API トークンが未設定です"
    base = f"https://api.cloudflare.com/client/v4/accounts/{account_id}/r2/buckets/{bucket}/objects"
    headers = {"Authorization": f"Bearer {token}"}
    try:
        r = requests.get(base, headers=headers, timeout=15)
        if not r.ok:
            return f"R2 エラー: {r.status_code}"
        objects = r.json().get("result", {}).get("objects", [])
        items = []
        for obj in objects:
            key = obj.get("key", "")
            if not key.endswith(".json"):
                continue
            # 個別ファイル取得
            obj_url = f"https://api.cloudflare.com/client/v4/accounts/{account_id}/r2/buckets/{bucket}/objects/{key}"
            rr = requests.get(obj_url, headers=headers, timeout=10)
            if rr.ok:
                try:
                    data = rr.json()
                    data["_key"] = key
                    items.append(data)
                except Exception:
                    pass
        items.sort(key=lambda x: x.get("timestamp", ""), reverse=True)
        return items
    except Exception as ex:
        return f"接続エラー: {ex}"


def _mark_r2_read(account_id: str, token: str, bucket: str, key: str, record: dict):
    """R2 の問い合わせを既読にする"""
    record["status"] = "read"
    url = f"https://api.cloudflare.com/client/v4/accounts/{account_id}/r2/buckets/{bucket}/objects/{key}"
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    requests.put(url, headers=headers, data=json.dumps(record, ensure_ascii=False), timeout=10)


# ── GA4 Data API ──

def _fetch_ga_data(property_id: str, credentials_path: str):
    """GA4 Data API からアクセスデータを取得。
    google-analytics-data ライブラリが必要。なければ簡易表示。
    Returns: dict or error string"""
    if not property_id:
        return "GA4 プロパティID が未設定です"
    try:
        from google.analytics.data_v1beta import BetaAnalyticsDataClient
        from google.analytics.data_v1beta.types import (
            RunReportRequest, DateRange, Dimension, Metric)
        import os
        if credentials_path:
            os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = credentials_path
        client = BetaAnalyticsDataClient()
        # 直近30日のPV・ユーザー数
        req = RunReportRequest(
            property=f"properties/{property_id}",
            date_ranges=[DateRange(start_date="30daysAgo", end_date="today")],
            metrics=[Metric(name="screenPageViews"), Metric(name="activeUsers"),
                     Metric(name="sessions")],
        )
        resp = client.run_report(req)
        summary = {}
        if resp.rows:
            row = resp.rows[0]
            summary["pv"] = int(row.metric_values[0].value)
            summary["users"] = int(row.metric_values[1].value)
            summary["sessions"] = int(row.metric_values[2].value)

        # 人気ページ
        req2 = RunReportRequest(
            property=f"properties/{property_id}",
            date_ranges=[DateRange(start_date="30daysAgo", end_date="today")],
            dimensions=[Dimension(name="pagePath")],
            metrics=[Metric(name="screenPageViews")],
            limit=10,
        )
        resp2 = client.run_report(req2)
        pages = []
        for row in resp2.rows:
            pages.append({"path": row.dimension_values[0].value,
                          "pv": int(row.metric_values[0].value)})
        summary["top_pages"] = pages

        # 日別PV（直近14日）
        req3 = RunReportRequest(
            property=f"properties/{property_id}",
            date_ranges=[DateRange(start_date="14daysAgo", end_date="today")],
            dimensions=[Dimension(name="date")],
            metrics=[Metric(name="screenPageViews")],
        )
        resp3 = client.run_report(req3)
        daily = []
        for row in resp3.rows:
            d = row.dimension_values[0].value
            daily.append({"date": f"{d[:4]}-{d[4:6]}-{d[6:8]}",
                          "pv": int(row.metric_values[0].value)})
        daily.sort(key=lambda x: x["date"])
        summary["daily"] = daily

        return summary
    except ImportError:
        return "GA連携には google-analytics-data パッケージが必要です:\n  pip install google-analytics-data"
    except Exception as ex:
        return f"GA エラー: {ex}"


# ── Flet UI ──

def build_admin_tab(page: ft.Page, theme: dict, proj_dir: Path, data: dict, add_log):
    """管理ダッシュボードの Flet タブコンテンツを構築して返す"""
    output_dir = proj_dir / "output"
    proj_config = load_json(proj_dir / "config.json", {})

    # Cloudflare 認証情報（デプロイ設定から再利用）
    cf_account = proj_config.get("cf_account_id", "")
    cf_token = proj_config.get("cf_api_token", "")
    inbox_bucket = proj_config.get("contact_inbox_bucket", "contact-inbox")

    # GA 設定
    ga_property = proj_config.get("ga_property_id", "")
    ga_creds = proj_config.get("ga_credentials_path", "")

    # ── 問い合わせセクション ──
    inbox_list = ft.Column(spacing=8)
    inbox_status = ft.Text("", size=11, color=theme["text2"])
    inbox_badge = ft.Container(
        content=ft.Text("0", size=11, color="#fff", weight=ft.FontWeight.W_700),
        bgcolor="#e53935", border_radius=10, width=22, height=22,
        alignment=ft.Alignment.CENTER, visible=False)

    def _refresh_inbox(e=None):
        inbox_list.controls.clear()
        inbox_status.value = "読み込み中..."
        inbox_status.color = theme["text2"]
        page.update()

        def _fetch():
            result = _fetch_r2_inbox(cf_account, cf_token, inbox_bucket)
            inbox_list.controls.clear()

            if isinstance(result, str):
                inbox_status.value = result
                inbox_status.color = "#e57373"
                inbox_badge.visible = False
                page.update()
                return

            if not result:
                inbox_status.value = "問い合わせはありません"
                inbox_badge.visible = False
                page.update()
                return

            unread = sum(1 for r in result if r.get("status") == "unread")
            inbox_badge.content.value = str(unread)
            inbox_badge.visible = unread > 0
            inbox_status.value = f"{len(result)}件（未読 {unread}件）"
            inbox_status.color = theme["accent"] if unread > 0 else theme["text2"]

            for item in result[:50]:
                fields = item.get("fields", {})
                ts = item.get("timestamp", "")[:16].replace("T", " ")
                is_unread = item.get("status") == "unread"
                name = fields.get("name", "名前なし")
                category = fields.get("category", "")
                message = fields.get("message", "")[:80]
                email = fields.get("email", "")
                key = item.get("_key", "")

                def _mark_read(e, k=key, rec=item):
                    _mark_r2_read(cf_account, cf_token, inbox_bucket, k, rec)
                    add_log(f"📨 既読: {rec.get('fields',{}).get('name','')}", theme["text2"])
                    _refresh_inbox()

                card = ft.Container(
                    content=ft.Column([
                        ft.Row([
                            ft.Container(
                                content=ft.Text("●" if is_unread else "○", size=10,
                                                color="#e53935" if is_unread else theme["text2"]),
                                width=16),
                            ft.Text(name, size=13, weight=ft.FontWeight.W_600,
                                    color=theme["text"], expand=True),
                            ft.Text(category, size=11, color=theme["accent"]),
                            ft.Text(ts, size=10, color=theme["text2"]),
                        ], spacing=8),
                        ft.Text(message, size=12, color=theme["text2"],
                                max_lines=2, overflow=ft.TextOverflow.ELLIPSIS),
                        ft.Row([
                            ft.Text(email, size=11, color=theme["text2"], selectable=True,
                                    expand=True),
                            ft.TextButton(content=ft.Text("既読にする", size=11),
                                          on_click=_mark_read) if is_unread else ft.Container(),
                        ], spacing=4),
                    ], spacing=4),
                    bgcolor=theme["dark"] if is_unread else theme["surface"],
                    border=ft.Border.all(1, theme["accent"] if is_unread else theme["border"]),
                    border_radius=8, padding=ft.Padding.all(12),
                )
                inbox_list.controls.append(card)
            page.update()

        threading.Thread(target=_fetch, daemon=True).start()

    # ── アクセス解析セクション ──
    ga_content = ft.Column(spacing=8)
    ga_status = ft.Text("", size=11, color=theme["text2"])

    def _refresh_ga(e=None):
        ga_content.controls.clear()
        ga_status.value = "読み込み中..."
        ga_status.color = theme["text2"]
        page.update()

        def _fetch():
            result = _fetch_ga_data(ga_property, ga_creds)
            ga_content.controls.clear()

            if isinstance(result, str):
                ga_status.value = result
                ga_status.color = "#e57373" if "エラー" in result else theme["text2"]
                page.update()
                return

            ga_status.value = "直近30日"
            ga_status.color = theme["text2"]

            # サマリーカード
            pv = result.get("pv", 0)
            users = result.get("users", 0)
            sessions = result.get("sessions", 0)

            def _metric_card(label, value, icon):
                return ft.Container(
                    content=ft.Column([
                        ft.Text(label, size=11, color=theme["text2"]),
                        ft.Row([
                            ft.Icon(icon, size=18, color=theme["accent"]),
                            ft.Text(f"{value:,}", size=22, weight=ft.FontWeight.W_700,
                                    color=theme["text"]),
                        ], spacing=6),
                    ], spacing=4, horizontal_alignment=ft.CrossAxisAlignment.CENTER),
                    bgcolor=theme["dark"], border_radius=8,
                    padding=ft.Padding.all(16), border=ft.Border.all(1, theme["border"]),
                    expand=True)

            ga_content.controls.append(ft.Row([
                _metric_card("ページビュー", pv, ft.Icons.VISIBILITY),
                _metric_card("ユーザー", users, ft.Icons.PEOPLE),
                _metric_card("セッション", sessions, ft.Icons.TRENDING_UP),
            ], spacing=8))

            # 日別PVチャート
            daily = result.get("daily", [])
            if daily:
                max_pv = max(d["pv"] for d in daily) or 1
                bars = []
                for d in daily:
                    h = max(4, int(80 * d["pv"] / max_pv))
                    day_label = d["date"][5:]  # MM-DD
                    bars.append(ft.Container(
                        content=ft.Column([
                            ft.Container(height=80 - h),  # スペーサー
                            ft.Container(
                                bgcolor=theme["accent"], border_radius=3,
                                width=20, height=h,
                                tooltip=f"{d['date']}: {d['pv']} PV"),
                            ft.Text(day_label, size=8, color=theme["text2"]),
                        ], spacing=2, horizontal_alignment=ft.CrossAxisAlignment.CENTER),
                    ))
                ga_content.controls.append(ft.Container(
                    content=ft.Column([
                        ft.Text("日別PV（14日間）", size=12, weight=ft.FontWeight.W_600,
                                color=theme["text"]),
                        ft.Row(bars, spacing=4, scroll=ft.ScrollMode.AUTO),
                    ], spacing=8),
                    bgcolor=theme["dark"], border_radius=8,
                    padding=ft.Padding.all(16), border=ft.Border.all(1, theme["border"])))

            # 人気ページ
            top_pages = result.get("top_pages", [])
            if top_pages:
                page_rows = []
                for i, p in enumerate(top_pages[:10]):
                    page_rows.append(ft.Row([
                        ft.Text(f"{i+1}", size=11, color=theme["text2"], width=24),
                        ft.Text(p["path"], size=12, color=theme["text"], expand=True,
                                max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
                        ft.Text(f"{p['pv']:,} PV", size=12, color=theme["accent"]),
                    ], spacing=8))
                ga_content.controls.append(ft.Container(
                    content=ft.Column([
                        ft.Text("人気ページ", size=12, weight=ft.FontWeight.W_600,
                                color=theme["text"]),
                        *page_rows,
                    ], spacing=6),
                    bgcolor=theme["dark"], border_radius=8,
                    padding=ft.Padding.all(16), border=ft.Border.all(1, theme["border"])))

            page.update()

        threading.Thread(target=_fetch, daemon=True).start()

    # ── イベント状況セクション ──
    events_list = ft.Column(spacing=6)

    def _build_events():
        events_list.controls.clear()
        events = data.get("events", [])
        if not events:
            events_list.controls.append(
                ft.Text("イベントデータがありません", size=12, color=theme["text2"]))
            return

        today = datetime.now().strftime("%Y-%m-%d")
        for ev in events:
            status = ev.get("status", "公開")
            title = ev.get("title", "")
            date = ev.get("date", "")
            capacity = ev.get("capacity", "")
            is_past = date < today if date else False

            status_color = {"公開": theme["green"], "満員": "#ff9800",
                            "終了": theme["text2"], "下書き": theme["text2"]}.get(status, theme["text2"])

            def _set_status(e, ev_ref=ev, new_status=""):
                ev_ref["status"] = new_status
                save_json(proj_dir / "site_data.json", data)
                add_log(f"📅 {ev_ref['title']} → {new_status}", theme["accent"])
                _build_events()
                page.update()

            action_btns = []
            if status == "公開":
                action_btns.append(ft.TextButton(
                    content=ft.Text("満員にする", size=10, color="#ff9800"),
                    on_click=lambda e, ev=ev: _set_status(e, ev, "満員")))
                action_btns.append(ft.TextButton(
                    content=ft.Text("終了", size=10, color=theme["text2"]),
                    on_click=lambda e, ev=ev: _set_status(e, ev, "終了")))
            elif status == "満員":
                action_btns.append(ft.TextButton(
                    content=ft.Text("公開に戻す", size=10, color=theme["green"]),
                    on_click=lambda e, ev=ev: _set_status(e, ev, "公開")))
            elif status == "終了":
                action_btns.append(ft.TextButton(
                    content=ft.Text("公開に戻す", size=10, color=theme["green"]),
                    on_click=lambda e, ev=ev: _set_status(e, ev, "公開")))

            events_list.controls.append(ft.Container(
                content=ft.Row([
                    ft.Container(
                        content=ft.Text(status, size=10, color="#fff",
                                        weight=ft.FontWeight.W_600),
                        bgcolor=status_color, border_radius=4,
                        padding=ft.Padding.symmetric(horizontal=8, vertical=2)),
                    ft.Column([
                        ft.Text(title, size=13, weight=ft.FontWeight.W_600,
                                color=theme["text"]),
                        ft.Text(f"{date}  {capacity}", size=11, color=theme["text2"]),
                    ], expand=True, spacing=2),
                    *action_btns,
                ], spacing=8),
                padding=ft.Padding.symmetric(horizontal=12, vertical=8),
                bgcolor=theme["surface"], border_radius=6,
                border=ft.Border.all(1, theme["border"]),
            ))

    _build_events()

    # ── 設定セクション ──
    ga_prop_field = ft.TextField(
        label="GA4 プロパティID", value=ga_property,
        hint_text="例: 123456789",
        border_color=theme["border"], focused_border_color=theme["accent"],
        bgcolor=theme["surface"], text_style=ft.TextStyle(color=theme["text"], size=13),
        label_style=ft.TextStyle(color=theme["text2"], size=12), border_radius=8,
        content_padding=ft.Padding.symmetric(horizontal=12, vertical=10), expand=True)
    ga_creds_field = ft.TextField(
        label="サービスアカウント JSON パス", value=ga_creds,
        hint_text="例: /home/user/ga-credentials.json",
        border_color=theme["border"], focused_border_color=theme["accent"],
        bgcolor=theme["surface"], text_style=ft.TextStyle(color=theme["text"], size=13),
        label_style=ft.TextStyle(color=theme["text2"], size=12), border_radius=8,
        content_padding=ft.Padding.symmetric(horizontal=12, vertical=10), expand=True)
    inbox_bucket_field = ft.TextField(
        label="問い合わせ R2 バケット名", value=inbox_bucket,
        hint_text="contact-inbox",
        border_color=theme["border"], focused_border_color=theme["accent"],
        bgcolor=theme["surface"], text_style=ft.TextStyle(color=theme["text"], size=13),
        label_style=ft.TextStyle(color=theme["text2"], size=12), border_radius=8,
        content_padding=ft.Padding.symmetric(horizontal=12, vertical=10), expand=True)

    def _save_settings(e):
        pc = load_json(proj_dir / "config.json", {})
        pc["ga_property_id"] = ga_prop_field.value.strip()
        pc["ga_credentials_path"] = ga_creds_field.value.strip()
        pc["contact_inbox_bucket"] = inbox_bucket_field.value.strip()
        save_json(proj_dir / "config.json", pc)
        nonlocal ga_property, ga_creds, inbox_bucket
        ga_property = pc["ga_property_id"]
        ga_creds = pc["ga_credentials_path"]
        inbox_bucket = pc["contact_inbox_bucket"]
        add_log("💾 管理設定を保存しました", theme["green"])
        page.update()

    # ── タブ組み立て ──
    tab_admin = ft.Container(content=ft.Column([
        ft.Container(content=ft.Column([
            # ── 問い合わせ ──
            ft.Row([
                ft.Icon(ft.Icons.MAIL, color=theme["accent"], size=22),
                ft.Text("問い合わせ", size=16, weight=ft.FontWeight.W_700,
                        color=theme["text"]),
                inbox_badge,
                ft.Container(expand=True),
                ft.IconButton(icon=ft.Icons.REFRESH, icon_color=theme["accent"],
                              icon_size=20, tooltip="更新", on_click=_refresh_inbox),
            ], spacing=8),
            inbox_status,
            inbox_list,

            ft.Container(height=16),
            ft.Divider(color=theme["border"]),
            ft.Container(height=8),

            # ── アクセス解析 ──
            ft.Row([
                ft.Icon(ft.Icons.ANALYTICS, color=theme["accent"], size=22),
                ft.Text("アクセス解析", size=16, weight=ft.FontWeight.W_700,
                        color=theme["text"]),
                ft.Container(expand=True),
                ft.IconButton(icon=ft.Icons.REFRESH, icon_color=theme["accent"],
                              icon_size=20, tooltip="更新", on_click=_refresh_ga),
            ], spacing=8),
            ga_status,
            ga_content,

            ft.Container(height=16),
            ft.Divider(color=theme["border"]),
            ft.Container(height=8),

            # ── イベント状況 ──
            ft.Row([
                ft.Icon(ft.Icons.EVENT, color=theme["accent"], size=22),
                ft.Text("イベント状況", size=16, weight=ft.FontWeight.W_700,
                        color=theme["text"]),
            ], spacing=8),
            ft.Text("ステータスを変更すると site_data.json に保存されます。反映にはサイトの再ビルドが必要です。",
                     size=11, color=theme["text2"]),
            events_list,

            ft.Container(height=16),
            ft.Divider(color=theme["border"]),
            ft.Container(height=8),

            # ── 設定 ──
            ft.Row([
                ft.Icon(ft.Icons.SETTINGS, color=theme["accent"], size=22),
                ft.Text("管理設定", size=16, weight=ft.FontWeight.W_700,
                        color=theme["text"]),
            ], spacing=8),
            ga_prop_field,
            ga_creds_field,
            inbox_bucket_field,
            ft.Button(content=ft.Text("保存"), bgcolor=theme["accent"], color="white",
                      height=36, on_click=_save_settings),
        ], spacing=8), bgcolor=theme["surface"], border_radius=12,
            padding=ft.Padding.all(24), border=ft.Border.all(1, theme["border"]),
            width=650),
    ], horizontal_alignment=ft.CrossAxisAlignment.CENTER,
       scroll=ft.ScrollMode.AUTO), expand=True, padding=ft.Padding.all(20))

    return tab_admin

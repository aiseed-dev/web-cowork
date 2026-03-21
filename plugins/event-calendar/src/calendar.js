/**
 * イベントカレンダー — vanilla JS（外部ライブラリ不要）
 *
 * 機能:
 *  - 月間カレンダーグリッド描画・月ナビゲーション
 *  - カレンダー / リスト表示の切り替え
 *  - カテゴリフィルタ
 *  - 日付クリックでイベント詳細パネル
 *  - iCalendar (.ics) ダウンロード
 *
 * 依存: なし（Pure JS）
 * データ: EVENTS グローバル配列（ビルド時に Claude が埋め込む）
 */

/*
 * イベントデータ例（Claude がビルド時に site_data.events から生成）:
 * const EVENTS = [
 *   {
 *     title: "いちご狩り体験",
 *     slug: "strawberry-picking",
 *     date: "2026-04-05",
 *     dateEnd: "",
 *     timeStart: "10:00",
 *     timeEnd: "15:00",
 *     category: "体験",
 *     location: "第2農園ハウス",
 *     locationUrl: "https://maps.google.com/...",
 *     thumbnail: "images/strawberry.webp",
 *     description: "甘くて大粒のいちごを...",
 *     capacity: "20名",
 *     price: "大人1,500円 / 子供800円",
 *     bookingUrl: "https://forms.google.com/...",
 *     status: "公開"
 *   }
 * ];
 */

(function () {
  "use strict";

  if (typeof EVENTS === "undefined") return;

  const CATEGORY_COLORS = {
    "体験": "#4caf50",
    "直売": "#ff9800",
    "ワークショップ": "#2196f3",
    "祭り・地域行事": "#e53935",
    "セミナー": "#9c27b0",
    "その他": "#9e9e9e"
  };

  const WEEKDAYS = ["日", "月", "火", "水", "木", "金", "土"];

  let currentYear, currentMonth;
  let activeCategory = "all";
  let activeView = "calendar";

  const $ = (sel) => document.querySelector(sel);
  const $$ = (sel) => document.querySelectorAll(sel);

  // ── 初期化 ──
  function init() {
    const today = new Date();
    currentYear = today.getFullYear();
    currentMonth = today.getMonth();

    // ナビゲーション
    const prevBtn = $("#ecPrev");
    const nextBtn = $("#ecNext");
    const todayBtn = $("#ecToday");
    if (prevBtn) prevBtn.addEventListener("click", () => { changeMonth(-1); });
    if (nextBtn) nextBtn.addEventListener("click", () => { changeMonth(1); });
    if (todayBtn) todayBtn.addEventListener("click", () => {
      currentYear = today.getFullYear();
      currentMonth = today.getMonth();
      render();
    });

    // カテゴリフィルタ
    $$(".ec-filter-btn").forEach(btn => {
      btn.addEventListener("click", () => {
        $$(".ec-filter-btn").forEach(b => b.classList.remove("active"));
        btn.classList.add("active");
        activeCategory = btn.dataset.category;
        render();
      });
    });

    // 表示切替
    $$(".ec-view-btn").forEach(btn => {
      btn.addEventListener("click", () => {
        $$(".ec-view-btn").forEach(b => b.classList.remove("active"));
        btn.classList.add("active");
        activeView = btn.dataset.view;
        render();
      });
    });

    render();
  }

  // ── フィルタ済みイベント取得 ──
  function filteredEvents() {
    return EVENTS.filter(ev => {
      if (ev.status === "下書き") return false;
      if (activeCategory !== "all" && ev.category !== activeCategory) return false;
      return true;
    });
  }

  // ── 月変更 ──
  function changeMonth(delta) {
    currentMonth += delta;
    if (currentMonth < 0) { currentMonth = 11; currentYear--; }
    if (currentMonth > 11) { currentMonth = 0; currentYear++; }
    render();
  }

  // ── メイン描画 ──
  function render() {
    const titleEl = $("#ecMonthTitle");
    if (titleEl) titleEl.textContent = `${currentYear}年${currentMonth + 1}月`;

    const calendarEl = $("#ecDays");
    const listEl = $("#eventList");
    const dayDetail = $("#ecDayDetail");
    if (dayDetail) dayDetail.hidden = true;

    if (activeView === "calendar") {
      if (calendarEl) { calendarEl.style.display = "grid"; renderCalendar(calendarEl); }
      if (listEl) listEl.style.display = "none";
      $$(".ec-weekdays").forEach(el => el.style.display = "grid");
    } else {
      if (calendarEl) calendarEl.style.display = "none";
      if (listEl) { listEl.style.display = "block"; renderList(listEl); }
      $$(".ec-weekdays").forEach(el => el.style.display = "none");
    }
  }

  // ── カレンダー描画 ──
  function renderCalendar(container) {
    container.innerHTML = "";
    const firstDay = new Date(currentYear, currentMonth, 1);
    const lastDay = new Date(currentYear, currentMonth + 1, 0);
    const startDow = firstDay.getDay(); // 0=日曜
    const daysInMonth = lastDay.getDate();
    const today = new Date();
    const todayStr = formatDate(today);
    const events = filteredEvents();

    // 前月の日
    const prevLast = new Date(currentYear, currentMonth, 0);
    for (let i = startDow - 1; i >= 0; i--) {
      const d = prevLast.getDate() - i;
      const dateStr = formatDate(new Date(currentYear, currentMonth - 1, d));
      container.appendChild(createDayCell(d, dateStr, true, todayStr, events));
    }

    // 当月
    for (let d = 1; d <= daysInMonth; d++) {
      const dateStr = formatDate(new Date(currentYear, currentMonth, d));
      container.appendChild(createDayCell(d, dateStr, false, todayStr, events));
    }

    // 次月（6行 × 7列 = 42セルに揃える）
    const totalCells = container.children.length;
    const remaining = (totalCells <= 35 ? 35 : 42) - totalCells;
    for (let d = 1; d <= remaining; d++) {
      const dateStr = formatDate(new Date(currentYear, currentMonth + 1, d));
      container.appendChild(createDayCell(d, dateStr, true, todayStr, events));
    }
  }

  function createDayCell(dayNum, dateStr, isOtherMonth, todayStr, events) {
    const cell = document.createElement("div");
    cell.className = "ec-day";
    if (isOtherMonth) cell.classList.add("ec-other-month");
    if (dateStr === todayStr) cell.classList.add("ec-today");
    cell.dataset.date = dateStr;

    const numSpan = document.createElement("span");
    numSpan.className = "ec-day-num";
    numSpan.textContent = dayNum;
    cell.appendChild(numSpan);

    const eventsDiv = document.createElement("div");
    eventsDiv.className = "ec-day-events";

    const dayEvents = events.filter(ev => {
      if (ev.dateEnd) {
        return dateStr >= ev.date && dateStr <= ev.dateEnd;
      }
      return ev.date === dateStr;
    });

    dayEvents.slice(0, 3).forEach(ev => {
      const dot = document.createElement("a");
      dot.className = "ec-dot";
      dot.href = `events/${ev.slug}.html`;
      dot.style.background = CATEGORY_COLORS[ev.category] || "#999";
      dot.title = ev.title;
      const label = document.createElement("span");
      label.className = "ec-dot-label";
      label.textContent = ev.title;
      dot.appendChild(label);
      eventsDiv.appendChild(dot);
    });

    if (dayEvents.length > 3) {
      const more = document.createElement("span");
      more.className = "ec-dot-more";
      more.textContent = `+${dayEvents.length - 3}`;
      more.style.fontSize = "0.7rem";
      more.style.color = "var(--text-secondary, #888)";
      eventsDiv.appendChild(more);
    }

    cell.appendChild(eventsDiv);

    // クリックでその日のイベント表示
    if (dayEvents.length > 0) {
      cell.addEventListener("click", (e) => {
        if (e.target.closest("a")) return; // リンククリックは通す
        showDayDetail(dateStr, dayEvents);
      });
    }

    return cell;
  }

  // ── 日付クリック時の詳細パネル ──
  function showDayDetail(dateStr, events) {
    const panel = $("#ecDayDetail");
    const titleEl = $("#ecDetailDate");
    const listEl = $("#ecDetailList");
    if (!panel || !listEl) return;

    const d = new Date(dateStr + "T00:00:00");
    titleEl.textContent = `${d.getMonth() + 1}月${d.getDate()}日（${WEEKDAYS[d.getDay()]}）のイベント`;

    listEl.innerHTML = events.map(ev => `
      <a href="events/${ev.slug}.html" class="ec-detail-card">
        <span class="ec-detail-cat" style="background:${CATEGORY_COLORS[ev.category] || '#999'}">${ev.category}</span>
        <strong>${ev.title}</strong>
        <span class="ec-detail-time">${ev.timeStart || ""}${ev.timeEnd ? "〜" + ev.timeEnd : ""}</span>
        ${ev.location ? `<span class="ec-detail-loc">📍 ${ev.location}</span>` : ""}
        ${ev.status === "満員" ? '<span class="ec-detail-full">満員</span>' : ""}
      </a>
    `).join("");

    panel.hidden = false;
    panel.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }

  // ── リスト描画 ──
  function renderList(container) {
    const events = filteredEvents()
      .filter(ev => ev.date)
      .sort((a, b) => a.date.localeCompare(b.date));

    const listDiv = container.querySelector(".ec-list-items") || container;
    listDiv.innerHTML = events.map(ev => {
      const d = new Date(ev.date + "T00:00:00");
      const dateLabel = `${d.getFullYear()}年${d.getMonth() + 1}月${d.getDate()}日（${WEEKDAYS[d.getDay()]}）`;
      const timeLabel = ev.timeStart ? `${ev.timeStart}${ev.timeEnd ? "〜" + ev.timeEnd : ""}` : "";
      const isFull = ev.status === "満員";
      const isEnded = ev.status === "終了";
      const cardClass = `ec-card${isFull ? " ec-card-full" : ""}${isEnded ? " ec-card-ended" : ""}`;
      const tag = isEnded ? "div" : "a";
      const href = isEnded ? "" : ` href="events/${ev.slug}.html"`;

      return `<${tag}${href} class="${cardClass}" data-category="${ev.category}" data-date="${ev.date}">
        ${ev.thumbnail ? `<div class="ec-card-thumb">
          <img src="${ev.thumbnail}" alt="${ev.title}" loading="lazy">
          <span class="ec-card-badge" style="background:${CATEGORY_COLORS[ev.category] || '#999'}">${ev.category}</span>
          ${isFull ? '<span class="ec-card-status-badge">満員</span>' : ""}
          ${isEnded ? '<span class="ec-card-status-badge">終了</span>' : ""}
        </div>` : ""}
        <div class="ec-card-body">
          <h3 class="ec-card-title">${ev.title}</h3>
          <div class="ec-card-meta">
            <span class="ec-card-date">📅 ${dateLabel} ${timeLabel}</span>
            ${ev.location ? `<span class="ec-card-location">📍 ${ev.location}</span>` : ""}
          </div>
          ${ev.description ? `<p class="ec-card-desc">${ev.description.substring(0, 100)}</p>` : ""}
          <div class="ec-card-footer">
            ${ev.price ? `<span class="ec-card-price">💰 ${ev.price}</span>` : ""}
            ${ev.capacity ? `<span class="ec-card-capacity">👥 ${ev.capacity}</span>` : ""}
          </div>
        </div>
      </${tag}>`;
    }).join("");
  }

  // ── iCalendar 生成 ──
  window.downloadIcal = function () {
    const lines = [
      "BEGIN:VCALENDAR",
      "VERSION:2.0",
      "PRODID:-//aiseed//event-calendar//JP",
      "CALSCALE:GREGORIAN",
      "METHOD:PUBLISH"
    ];

    EVENTS.filter(ev => ev.status === "公開").forEach(ev => {
      const dtStart = (ev.date || "").replace(/-/g, "");
      const dtEnd = ev.dateEnd ? ev.dateEnd.replace(/-/g, "") : dtStart;
      lines.push("BEGIN:VEVENT");
      lines.push(`DTSTART;VALUE=DATE:${dtStart}`);
      lines.push(`DTEND;VALUE=DATE:${dtEnd}`);
      lines.push(`SUMMARY:${icalEscape(ev.title)}`);
      if (ev.location) lines.push(`LOCATION:${icalEscape(ev.location)}`);
      if (ev.description) lines.push(`DESCRIPTION:${icalEscape(ev.description.substring(0, 500))}`);
      if (ev.bookingUrl) lines.push(`URL:${ev.bookingUrl}`);
      lines.push(`UID:${ev.slug}@${location.hostname}`);
      lines.push("END:VEVENT");
    });

    lines.push("END:VCALENDAR");

    const blob = new Blob([lines.join("\r\n")], { type: "text/calendar;charset=utf-8" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "events.ics";
    a.click();
    URL.revokeObjectURL(a.href);
  };

  function icalEscape(str) {
    return (str || "").replace(/[\\;,\n]/g, (m) =>
      m === "\n" ? "\\n" : "\\" + m
    );
  }

  // ── ユーティリティ ──
  function formatDate(d) {
    const y = d.getFullYear();
    const m = String(d.getMonth() + 1).padStart(2, "0");
    const day = String(d.getDate()).padStart(2, "0");
    return `${y}-${m}-${day}`;
  }

  // DOM Ready
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();

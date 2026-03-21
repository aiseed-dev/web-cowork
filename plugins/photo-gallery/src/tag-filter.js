/**
 * フォトギャラリー — タグフィルタ + ライトボックス
 * Claude が参考にするリファレンス実装
 * 外部ライブラリ不要（vanilla JS）
 */

// --- ギャラリーデータ（Claude がビルド時に site_data から埋め込む） ---
// const galleryData = [ { src, thumb, caption, tags, date, rating }, ... ];

(function() {
  'use strict';

  const grid = document.getElementById('gallery-grid');
  const filterBar = document.getElementById('gallery-filter');
  const lightbox = document.getElementById('lightbox');
  if (!grid) return;

  const items = Array.from(grid.querySelectorAll('.gallery-item'));
  let currentIndex = 0;
  let visibleItems = items;

  // --- タグフィルタ生成 ---
  function buildTagFilter() {
    const tagSet = new Set();
    items.forEach(item => {
      const tags = (item.dataset.tags || '').split(',').map(t => t.trim());
      tags.forEach(t => { if (t) tagSet.add(t); });
    });

    if (!filterBar || tagSet.size === 0) return;

    // 既存のタグボタンをクリア（「すべて」は残す）
    const allBtn = filterBar.querySelector('[data-tag="all"]');
    filterBar.innerHTML = '';
    if (allBtn) filterBar.appendChild(allBtn);

    Array.from(tagSet).sort().forEach(tag => {
      const btn = document.createElement('button');
      btn.textContent = tag;
      btn.dataset.tag = tag;
      btn.addEventListener('click', () => filterByTag(tag));
      filterBar.appendChild(btn);
    });
  }

  function filterByTag(tag) {
    // ボタンの active 状態を更新
    filterBar.querySelectorAll('button').forEach(b => {
      b.classList.toggle('active', b.dataset.tag === tag || (tag === 'all' && b.dataset.tag === 'all'));
    });

    items.forEach(item => {
      if (tag === 'all') {
        item.style.display = '';
      } else {
        const itemTags = (item.dataset.tags || '').split(',').map(t => t.trim());
        item.style.display = itemTags.includes(tag) ? '' : 'none';
      }
    });

    // visibleItems を更新
    visibleItems = items.filter(item => item.style.display !== 'none');
  }

  // 「すべて」ボタンのイベント
  const allBtn = filterBar && filterBar.querySelector('[data-tag="all"]');
  if (allBtn) {
    allBtn.addEventListener('click', () => filterByTag('all'));
  }

  buildTagFilter();

  // --- ライトボックス ---
  window.openLightbox = function(index) {
    currentIndex = index;
    showLightboxItem();
    lightbox.classList.add('open');
    document.body.style.overflow = 'hidden';
  };

  window.closeLightbox = function() {
    lightbox.classList.remove('open');
    document.body.style.overflow = '';
  };

  window.closeLightboxBg = function(e) {
    if (e.target === lightbox) closeLightbox();
  };

  window.navLightbox = function(delta) {
    currentIndex = (currentIndex + delta + visibleItems.length) % visibleItems.length;
    showLightboxItem();
  };

  function showLightboxItem() {
    const item = visibleItems[currentIndex];
    if (!item) return;

    const img = item.querySelector('img');
    const lbImg = document.getElementById('lb-img');
    const lbCaption = document.getElementById('lb-caption');
    const lbRating = document.getElementById('lb-rating');
    const lbTags = document.getElementById('lb-tags');
    const lbDate = document.getElementById('lb-date');

    // サムネイルパスからフルサイズパスへ変換 (thumbs/ を除去)
    const thumbSrc = img.src;
    const fullSrc = thumbSrc.replace('/thumbs/', '/');
    lbImg.src = fullSrc;
    lbImg.alt = img.alt;

    if (lbCaption) lbCaption.textContent = item.dataset.caption || img.alt || '';
    if (lbRating) lbRating.textContent = item.dataset.rating || '';
    if (lbTags) lbTags.textContent = item.dataset.tags ? ' | ' + item.dataset.tags : '';
    if (lbDate) lbDate.textContent = item.dataset.date ? ' | ' + item.dataset.date : '';
  }

  // キーボードナビゲーション
  document.addEventListener('keydown', function(e) {
    if (!lightbox.classList.contains('open')) return;
    if (e.key === 'Escape') closeLightbox();
    else if (e.key === 'ArrowLeft') navLightbox(-1);
    else if (e.key === 'ArrowRight') navLightbox(1);
  });
})();

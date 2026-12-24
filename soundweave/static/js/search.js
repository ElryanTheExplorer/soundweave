import { api } from './api.js';

let searchTimeout = null;
let searchResults = [];
let searchSelectedIdx = -1;
let onSelectCallback = null;

export function initSearch(onSelect) {
  onSelectCallback = onSelect;
  const input = document.getElementById('search-input');
  input.addEventListener('input', () => debounceSearch(input.value));
  input.addEventListener('focus', () => { if (input.value.length > 1) showResults(); });
  input.addEventListener('keydown', searchKeyHandler);
  document.addEventListener('click', (e) => {
    if (!e.target.closest('.search-container')) hideResults();
  });
}

function debounceSearch(q) {
  clearTimeout(searchTimeout);
  if (q.length < 2) { hideResults(); return; }
  searchTimeout = setTimeout(() => doSearch(q), 200);
}

async function doSearch(q) {
  const results = await api('/search?q=' + encodeURIComponent(q) + '&limit=12');
  searchResults = results;
  searchSelectedIdx = -1;
  renderSearchResults();
  showResults();
}

function renderSearchResults() {
  const container = document.getElementById('search-results');
  if (searchResults.length === 0) {
    container.innerHTML = '<div style="padding:14px;text-align:center;color:var(--bone-muted);font-size:12px">No tracks found</div>';
    return;
  }
  container.innerHTML = searchResults.map((t, i) => {
    const hasAudio = t.local_path ? '&#9654;' : '';
    const bpm = t.tempo ? Math.round(t.tempo) + ' bpm' : '';
    const key = t.camelot || '';
    const meta = [bpm, key].filter(Boolean).join(' / ');
    const sel = i === searchSelectedIdx ? 'background:var(--void-elevated)' : '';
    return `<div class="search-result-item" style="${sel}" data-uri="${t.uri}" data-idx="${i}">
      <div class="search-result-info">
        <div class="search-result-title">${t.title}</div>
        <div class="search-result-artist">${t.artists}${t.album ? ' — ' + t.album : ''}</div>
      </div>
      <div class="search-result-meta">${meta}</div>
      <div class="search-result-play">${hasAudio ? 'PLAY' : ''}</div>
    </div>`;
  }).join('');

  container.querySelectorAll('.search-result-item').forEach(el => {
    el.addEventListener('click', () => {
      if (onSelectCallback) onSelectCallback(el.dataset.uri);
    });
  });
}

function showResults() {
  document.getElementById('search-results').classList.add('visible');
}

function hideResults() {
  document.getElementById('search-results').classList.remove('visible');
}

function searchKeyHandler(e) {
  if (e.key === 'Escape') {
    hideResults();
    document.getElementById('search-input').blur();
    return;
  }
  if (e.key === 'ArrowDown') {
    e.preventDefault();
    searchSelectedIdx = Math.min(searchSelectedIdx + 1, searchResults.length - 1);
    renderSearchResults();
  }
  if (e.key === 'ArrowUp') {
    e.preventDefault();
    searchSelectedIdx = Math.max(searchSelectedIdx - 1, 0);
    renderSearchResults();
  }
  if (e.key === 'Enter' && searchSelectedIdx >= 0) {
    e.preventDefault();
    if (onSelectCallback) onSelectCallback(searchResults[searchSelectedIdx].uri);
  }
}

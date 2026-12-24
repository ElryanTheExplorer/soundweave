import { api } from './api.js';

export function renderTrack(track) {
  if (!track) return;
  document.getElementById('track-title').textContent = track.title;
  document.getElementById('track-artist').textContent = track.artists;
  document.getElementById('track-album').textContent = track.album;

  const meta = document.getElementById('track-meta');
  const chips = [
    { label: 'BPM', value: Math.round(track.tempo) },
    { label: 'Key', value: track.camelot },
    { label: 'Energy', value: (track.energy * 100).toFixed(0) + '%' },
    { label: 'Valence', value: (track.valence * 100).toFixed(0) + '%' },
    { label: 'Dance', value: (track.danceability * 100).toFixed(0) + '%' },
    { label: 'Source', value: track.source === 'liked' ? 'Liked' : 'Discovery' },
  ];

  let html = chips.map(c =>
    `<span class="meta-chip"><span class="label">${c.label}</span>${c.value}</span>`
  ).join('');

  if (track.local_path) {
    html += '<span class="has-audio-dot" title="Local audio available"></span>';
  } else {
    html += '<span class="no-audio-badge">NO AUDIO</span>';
  }

  if (track.mood_tags) {
    try {
      const moods = JSON.parse(track.mood_tags);
      const topMoods = Object.entries(moods)
        .sort((a, b) => b[1] - a[1])
        .slice(0, 3)
        .filter(([, v]) => v > 0.5);
      topMoods.forEach(([mood]) => {
        html += `<span class="meta-chip mood">${mood}</span>`;
      });
    } catch (e) {}
  }

  meta.innerHTML = html;
}

export function renderExplanation(explanation) {
  if (!explanation) return;
  const sb = document.getElementById('score-breakdown');

  document.getElementById('session-track').textContent = explanation.session_track || 0;
  document.getElementById('session-id').textContent = '#' + (explanation.exploration?.interactions || 0);
  document.getElementById('pick-method').textContent = explanation.method || '-';

  const expl = explanation.exploration;
  if (expl) {
    const level = expl.exploration_level;
    document.getElementById('exploration-indicator').innerHTML =
      `<span class="exploration-badge ${level}">${level} exploration</span>`;
  }

  const items = [
    { name: 'Combined', val: explanation.combined, color: 'var(--shimmer-teal)' },
    { name: 'Preference (sampled)', val: explanation.preference, color: 'var(--shimmer-violet)' },
    { name: 'Preference (exploit)', val: explanation.preference_exploit, color: 'var(--bone)' },
    { name: 'Transition', val: explanation.transition, color: 'var(--shimmer-gold)' },
  ];

  if (explanation.fatigue > 0) {
    items.push({ name: 'Fatigue', val: -explanation.fatigue, color: 'var(--shimmer-rose)' });
  }

  const td = explanation.transition_detail || {};
  for (const [k, v] of Object.entries(td)) {
    items.push({ name: 'T:' + k, val: v, color: 'var(--bone-soft)' });
  }

  sb.innerHTML = items.map(i => {
    const pct = (Math.abs(i.val) * 100).toFixed(0);
    const sign = i.val < 0 ? '-' : '';
    return `<div class="score-item"><span class="name">${i.name}</span><span class="val" style="color:${i.color}">${sign}${pct}%</span></div>`;
  }).join('');

  renderContributions(explanation);
}

export function renderContributions(explanation) {
  if (!explanation || !explanation.feature_contributions) return;
  const container = document.getElementById('contrib-bars');
  const contribs = explanation.feature_contributions;

  const sorted = Object.entries(contribs).sort((a, b) =>
    Math.abs(b[1].contribution) - Math.abs(a[1].contribution)
  );

  const maxAbs = Math.max(...sorted.map(([, v]) => Math.abs(v.contribution)), 0.01);

  container.innerHTML = sorted.map(([name, v]) => {
    const pct = Math.min(Math.abs(v.contribution) / maxAbs * 50, 50);
    const isPos = v.contribution >= 0;
    const color = isPos ? 'var(--positive)' : 'var(--negative)';
    const left = isPos ? '50%' : (50 - pct) + '%';
    const unc = v.uncertainty || 0;
    const uncColor = unc > 0.7 ? 'var(--shimmer-violet)' : unc > 0.4 ? 'var(--shimmer-teal)' : 'var(--shimmer-gold)';

    return `<div class="weight-bar-row">
      <span class="weight-bar-label">${name}<span class="uncertainty-dot" style="background:${uncColor}" title="uncertainty: ${unc.toFixed(2)}"></span></span>
      <div class="weight-bar-track">
        <div style="position:absolute;left:50%;top:0;width:1px;height:100%;background:var(--void-border)"></div>
        <div class="weight-bar-fill" style="left:${left};width:${pct}%;background:${color}"></div>
      </div>
      <span class="weight-bar-value">${v.contribution > 0 ? '+' : ''}${v.contribution.toFixed(3)}</span>
    </div>`;
  }).join('');
}

export async function renderWeights() {
  const state = await api('/model');
  const container = document.getElementById('weights-bars');
  const weights = state.weights || [];

  const expl = state.exploration;
  if (expl) {
    document.getElementById('uncertainty-summary').textContent =
      `(avg uncertainty: ${expl.avg_uncertainty.toFixed(2)})`;
  }

  if (weights.length === 0 || weights.every(w => w.weight === 0)) {
    container.innerHTML = '<div class="empty-state">No interactions yet — skip and like tracks to train</div>';
    return;
  }

  const maxAbs = Math.max(...weights.map(w => Math.abs(w.weight)), 0.01);

  container.innerHTML = weights.map(w => {
    const pct = Math.min(Math.abs(w.weight) / maxAbs * 50, 50);
    const isPos = w.weight >= 0;
    const color = isPos ? 'var(--positive)' : 'var(--negative)';
    const left = isPos ? '50%' : (50 - pct) + '%';
    const unc = w.uncertainty || 1;
    const uncWidth = Math.min(unc * 30, 50);
    const uncColor = unc > 0.7 ? 'var(--shimmer-violet)' : unc > 0.4 ? 'var(--shimmer-teal)' : 'var(--shimmer-gold)';

    return `<div class="weight-bar-row">
      <span class="weight-bar-label">${w.feature}<span class="uncertainty-dot" style="background:${uncColor}" title="σ=${unc.toFixed(2)}"></span></span>
      <div class="weight-bar-track">
        <div style="position:absolute;left:50%;top:0;width:1px;height:100%;background:var(--void-border)"></div>
        <div class="weight-bar-fill" style="left:${left};width:${pct}%;background:${color}"></div>
        <div style="position:absolute;left:${50 - uncWidth/2}%;top:-1px;width:${uncWidth}%;height:8px;border:1px solid ${uncColor};border-radius:4px;opacity:0.3" title="uncertainty range"></div>
      </div>
      <span class="weight-bar-value">${w.weight > 0 ? '+' : ''}${w.weight.toFixed(4)}</span>
    </div>`;
  }).join('');
}

export async function renderQueue() {
  const queue = await api('/queue?n=5');
  const container = document.getElementById('queue-list');

  if (!queue || queue.length === 0) {
    container.innerHTML = '<div class="empty-state">Queue empty</div>';
    return;
  }

  container.innerHTML = queue.map((item, i) => {
    const t = item.track;
    const score = item.explanation?.combined || 0;
    return `<div class="queue-item">
      <span class="queue-rank">${i + 1}</span>
      <div class="queue-info">
        <div class="queue-title">${t.title}</div>
        <div class="queue-artist">${t.artists}</div>
      </div>
      <span class="queue-score">${(score * 100).toFixed(0)}%</span>
    </div>`;
  }).join('');
}

export async function renderStats() {
  const data = await api('/stats');
  document.getElementById('stat-tracks').textContent =
    data.liked_tracks + data.saved_album_tracks;
  document.getElementById('stat-events').textContent = data.total_events;
  document.getElementById('stat-interactions').textContent =
    data.model?.interaction_count || 0;
}

export async function renderHistory() {
  const events = await api('/history?limit=15');
  const container = document.getElementById('event-log');

  if (!events || events.length === 0) {
    container.innerHTML = '<div class="empty-state">No events yet</div>';
    return;
  }

  container.innerHTML = events.map(e => {
    const time = e.timestamp ? new Date(e.timestamp).toLocaleTimeString() : '';
    return `<div class="event-item">
      <span class="event-type ${e.event_type}">${e.event_type}</span>
      <span class="event-track">${e.title || e.track_uri}</span>
      <span class="event-time">${time}</span>
    </div>`;
  }).join('');
}

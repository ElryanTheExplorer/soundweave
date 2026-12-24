import { api, setUser, getUser } from './api.js';
import { renderTrack, renderExplanation, renderWeights, renderQueue, renderStats, renderHistory } from './ui.js';
import { Player } from './player.js';
import { initSearch } from './search.js';
import { getPlaybackInfo, negotiatePlayback } from './adapters.js';

let currentTrack = null;
let currentExplanation = null;
let trackHistory = [];

const player = new Player(document.getElementById('audio-element'));

player.onEnded = () => {
  if (currentTrack && !player.autoEventSent) {
    sendPlaybackEvent('full_play');
  }
  setTimeout(() => loadNext(), 500);
};

async function loadNext() {
  if (currentTrack) trackHistory.push(currentTrack);
  if (trackHistory.length > 50) trackHistory.shift();
  const data = await api('/next');
  currentTrack = data.track;
  currentExplanation = data.explanation;
  renderTrack(currentTrack);
  renderExplanation(currentExplanation);
  renderQueue();
  renderStats();
  await playViaAdapter(currentTrack);
}

async function playViaAdapter(track) {
  if (!track) return;
  document.getElementById('player-title').textContent = track.title || 'Unknown';
  document.getElementById('player-artist').textContent = track.artists || '';
  player.playStarted = false;
  player.autoEventSent = false;
  player._updateMediaSession(track);
  try {
    const info = await getPlaybackInfo(track.uri);
    negotiatePlayback(info, player);
  } catch {
    player.loadTrack(track);
  }
}

async function doEvent(type) {
  if (!currentTrack) return;
  player.autoEventSent = true;

  const display = document.getElementById('track-display');
  display.classList.remove('flash', 'flash-neg');
  void display.offsetWidth;
  display.classList.add(type === 'skip_early' ? 'flash-neg' : 'flash');

  await api('/event', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      track_uri: currentTrack.uri,
      event_type: type,
      position_ms: player.getCurrentTimeMs(),
      duration_ms: player.getDurationMs(),
    }),
  });

  renderWeights();
  renderHistory();

  if (type === 'replay') {
    player.audio.currentTime = 0;
    player.autoEventSent = false;
    player.play();
  } else {
    loadNext();
  }
}

function sendPlaybackEvent(type) {
  if (!currentTrack || player.autoEventSent) return;
  player.autoEventSent = true;
  api('/event', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      track_uri: currentTrack.uri,
      event_type: type,
      position_ms: player.getCurrentTimeMs(),
      duration_ms: player.getDurationMs(),
    }),
  }).then(() => {
    renderWeights();
    renderHistory();
  });
}

async function setEnergy(val) {
  const v = parseFloat(val);
  const label = document.getElementById('energy-label');
  if (v < -0.3) label.textContent = 'winding down';
  else if (v > 0.3) label.textContent = 'building up';
  else label.textContent = 'neutral';

  await api('/energy', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ slope: v }),
  });
}

function playerSkip() {
  if (currentTrack && player.playStarted && !player.autoEventSent) {
    const pct = player.getPlaybackRatio();
    sendPlaybackEvent(pct < 0.25 ? 'skip_early' : 'skip_late');
  }
  loadNext();
}

function playerPrev() {
  if (player.audio.currentTime > 3) {
    player.audio.currentTime = 0;
    return;
  }
  if (trackHistory.length > 0) {
    const prev = trackHistory.pop();
    currentTrack = prev;
    currentExplanation = null;
    renderTrack(currentTrack);
    player.loadTrack(currentTrack);
    api('/play/' + prev.uri);
  }
}

async function playSeed(uri) {
  document.getElementById('search-input').value = '';
  if (currentTrack) trackHistory.push(currentTrack);
  if (trackHistory.length > 50) trackHistory.shift();

  const data = await api('/play/' + uri);
  currentTrack = data.track;
  currentExplanation = null;
  renderTrack(currentTrack);
  renderQueue();
  renderStats();
  await playViaAdapter(currentTrack);
}

async function initUserPicker() {
  const select = document.getElementById('user-select');
  try {
    const users = await api('/users');
    const current = getUser() || 'primary';
    select.innerHTML = '';
    users.forEach(u => {
      const opt = document.createElement('option');
      opt.value = u.id;
      opt.textContent = u.display_name || u.name;
      if (u.id === current) opt.selected = true;
      select.appendChild(opt);
    });
    select.addEventListener('change', () => {
      setUser(select.value);
      location.reload();
    });
  } catch (e) {}
}

// Wire up button handlers
document.querySelector('.btn-skip').addEventListener('click', () => doEvent('skip_early'));
document.querySelector('.btn-next').addEventListener('click', () => doEvent('full_play'));
document.querySelector('.btn-like').addEventListener('click', () => doEvent('like'));
document.querySelector('.btn-replay').addEventListener('click', () => doEvent('replay'));

document.getElementById('energy-slider').addEventListener('input', (e) => setEnergy(e.target.value));

document.getElementById('play-btn').addEventListener('click', () => player.toggle());
document.querySelector('.player-controls').children[0].addEventListener('click', () => playerPrev());
document.querySelector('.player-controls').children[2].addEventListener('click', () => playerSkip());
document.getElementById('progress-track').addEventListener('click', (e) => player.seekEvent(e));
document.querySelector('.player-volume input').addEventListener('input', (e) => player.setVolume(e.target.value));
document.querySelector('.volume-icon').addEventListener('click', () => player.mute());

if ('mediaSession' in navigator) {
  navigator.mediaSession.setActionHandler('previoustrack', () => playerPrev());
  navigator.mediaSession.setActionHandler('nexttrack', () => playerSkip());
}

async function initSourceIndicator() {
  try {
    const adapters = await api('/adapters');
    const indicator = document.querySelector('.source-indicator');
    const hasSpotify = adapters.adapters.includes('spotify');
    if (hasSpotify) {
      indicator.innerHTML = `
        <span class="source-dot source-dot-spotify"></span>
        <span>Spotify + Local</span>
        <a href="/auth/spotify?user=${getUser() || 'primary'}" class="connect-btn">Reconnect</a>
      `;
      const attr = document.getElementById('spotify-attribution');
      if (attr) attr.style.display = '';
    } else {
      indicator.innerHTML = `
        <span class="source-dot"></span>
        <span>Local adapter</span>
      `;
    }
  } catch {}
}

window.onSpotifyWebPlaybackSDKReady = async () => {
  try {
    const users = await api('/users');
    const uid = getUser() || 'primary';
    const user = users.find(u => u.id === uid);
    if (user && user.adapter_config) {
      const cfg = JSON.parse(user.adapter_config);
      if (cfg.spotify && cfg.spotify.access_token) {
        await player.initSpotify(cfg.spotify.access_token);
      }
    }
  } catch {}
};

initSearch(playSeed);
initUserPicker();
initSourceIndicator();
loadNext();
renderWeights();
renderHistory();

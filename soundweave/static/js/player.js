export class Player {
  constructor(audioEl) {
    this.audio = audioEl;
    this.playing = false;
    this.playStarted = false;
    this.autoEventSent = false;
    this.onPlay = null;
    this.onPause = null;
    this.onEnded = null;
    this.onTimeUpdate = null;
    this.onError = null;
    this.activeMethod = 'audio_element';
    this.spotifyPlayer = null;
    this.spotifyDeviceId = null;
    this.spotifyToken = null;

    this.audio.addEventListener('timeupdate', () => {
      if (!this.audio.duration) return;
      const pct = (this.audio.currentTime / this.audio.duration) * 100;
      document.getElementById('progress-fill').style.width = pct + '%';
      document.getElementById('player-current').textContent = this._formatTime(this.audio.currentTime);
      document.getElementById('player-duration').textContent = this._formatTime(this.audio.duration);
      if (this.onTimeUpdate) this.onTimeUpdate(pct);
    });

    this.audio.addEventListener('progress', () => {
      if (this.audio.buffered.length > 0 && this.audio.duration) {
        const buffered = (this.audio.buffered.end(this.audio.buffered.length - 1) / this.audio.duration) * 100;
        document.getElementById('progress-buffer').style.width = buffered + '%';
      }
    });

    this.audio.addEventListener('ended', () => {
      this.playing = false;
      document.getElementById('play-btn').innerHTML = '&#9654;';
      if (this.onEnded) this.onEnded();
    });

    this.audio.addEventListener('play', () => {
      this.playing = true;
      document.getElementById('play-btn').innerHTML = '&#9646;&#9646;';
      if ('mediaSession' in navigator) navigator.mediaSession.playbackState = 'playing';
      if (this.onPlay) this.onPlay();
    });

    this.audio.addEventListener('pause', () => {
      this.playing = false;
      document.getElementById('play-btn').innerHTML = '&#9654;';
      if ('mediaSession' in navigator) navigator.mediaSession.playbackState = 'paused';
      if (this.onPause) this.onPause();
    });

    this.audio.addEventListener('error', () => {
      document.getElementById('player-title').textContent = 'Playback error';
      this.playing = false;
      document.getElementById('play-btn').innerHTML = '&#9654;';
      if (this.onError) this.onError();
    });

    this._initMediaSession();
  }

  loadTrack(track) {
    if (!track || !track.local_path) {
      document.getElementById('player-title').textContent = track ? track.title : 'No track';
      document.getElementById('player-artist').textContent = track ? 'No local audio' : '';
      document.getElementById('play-btn').innerHTML = '&#9654;';
      this.audio.src = '';
      this.playing = false;
      return;
    }
    this.audio.src = '/api/audio/' + track.uri;
    document.getElementById('player-title').textContent = track.title;
    document.getElementById('player-artist').textContent = track.artists;
    this.playStarted = false;
    this.autoEventSent = false;
    this.audio.load();
    this.play();
    this._updateMediaSession(track);
  }

  play() {
    this.audio.play().then(() => { this.playStarted = true; }).catch(() => {});
  }

  pause() { this.audio.pause(); }

  toggle() {
    if (!this.audio.src || this.audio.src === window.location.href) return;
    this.playing ? this.pause() : this.play();
  }

  seek(pct) {
    if (!this.audio.duration) return;
    this.audio.currentTime = pct * this.audio.duration;
  }

  seekEvent(e) {
    if (!this.audio.duration) return;
    const rect = e.currentTarget.getBoundingClientRect();
    const pct = (e.clientX - rect.left) / rect.width;
    this.audio.currentTime = pct * this.audio.duration;
  }

  setVolume(v) { this.audio.volume = parseFloat(v); }

  mute() {
    this.audio.muted = !this.audio.muted;
    document.querySelector('.volume-icon').innerHTML = this.audio.muted ? '&#128264;' : '&#128266;';
  }

  getPlaybackRatio() {
    return this.audio.duration ? this.audio.currentTime / this.audio.duration : 0;
  }

  getCurrentTimeMs() { return Math.round((this.audio.currentTime || 0) * 1000); }
  getDurationMs() { return Math.round((this.audio.duration || 0) * 1000); }

  _formatTime(s) {
    if (isNaN(s)) return '0:00';
    const m = Math.floor(s / 60);
    const sec = Math.floor(s % 60);
    return m + ':' + (sec < 10 ? '0' : '') + sec;
  }

  _updateMediaSession(track) {
    if (!('mediaSession' in navigator) || !track) return;
    navigator.mediaSession.metadata = new MediaMetadata({
      title: track.title || 'Unknown',
      artist: track.artists || '',
      album: track.album || '',
    });
  }

  loadUrl(url) {
    this.activeMethod = 'audio_element';
    this.audio.src = url;
    this.audio.load();
    this.play();
  }

  async initSpotify(token) {
    if (!window.Spotify) return;
    this.spotifyToken = token;
    this.spotifyPlayer = new window.Spotify.Player({
      name: 'SoundWeave',
      getOAuthToken: cb => cb(this.spotifyToken),
      volume: this.audio.volume,
    });
    this.spotifyPlayer.addListener('ready', ({ device_id }) => {
      this.spotifyDeviceId = device_id;
    });
    this.spotifyPlayer.addListener('player_state_changed', state => {
      if (!state) return;
      if (state.paused && state.position === 0 && state.track_window.previous_tracks.length > 0) {
        if (this.onEnded) this.onEnded();
      }
    });
    await this.spotifyPlayer.connect();
  }

  async playSpotify(uri) {
    if (!this.spotifyDeviceId || !this.spotifyToken) return;
    this.activeMethod = 'spotify_sdk';
    this.audio.pause();
    this.audio.src = '';
    await fetch(`https://api.spotify.com/v1/me/player/play?device_id=${this.spotifyDeviceId}`, {
      method: 'PUT',
      headers: {
        'Authorization': `Bearer ${this.spotifyToken}`,
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({ uris: [uri] }),
    });
    this.playing = true;
    document.getElementById('play-btn').innerHTML = '&#9646;&#9646;';
  }

  _initMediaSession() {
    if (!('mediaSession' in navigator)) return;
    navigator.mediaSession.setActionHandler('play', () => this.play());
    navigator.mediaSession.setActionHandler('pause', () => this.pause());
    navigator.mediaSession.setActionHandler('seekto', (d) => {
      if (d.seekTime != null && this.audio.duration) this.audio.currentTime = d.seekTime;
    });
    navigator.mediaSession.setActionHandler('seekbackward', (d) => {
      this.audio.currentTime = Math.max(0, this.audio.currentTime - (d.seekOffset || 10));
    });
    navigator.mediaSession.setActionHandler('seekforward', (d) => {
      this.audio.currentTime = Math.min(this.audio.duration || 0, this.audio.currentTime + (d.seekOffset || 10));
    });
  }
}

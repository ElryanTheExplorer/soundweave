import { api, getUser } from './api.js';

const isMobile = /Mobi|Android/i.test(navigator.userAgent);

export function getClientType() {
  return isMobile ? 'mobile' : 'desktop';
}

export async function getPlaybackInfo(trackUri) {
  const clientType = getClientType();
  return api(`/playback/${trackUri}?client_type=${clientType}`);
}

export function negotiatePlayback(playbackInfo, player) {
  switch (playbackInfo.method) {
    case 'audio_element':
      player.loadUrl(playbackInfo.url);
      break;
    case 'spotify_sdk':
      player.playSpotify(playbackInfo.uri);
      break;
    case 'spotify_connect':
    case 'open_external':
      showExternalPlayback(playbackInfo);
      break;
  }
}

function showExternalPlayback(info) {
  const bar = document.getElementById('player-bar');
  const title = document.getElementById('player-title');
  title.textContent = 'Playing on Spotify';
  bar.classList.add('external-playback');
  if (info.uri) {
    window.open(`https://open.spotify.com/track/${info.uri.replace('spotify:track:', '')}`, '_blank');
  }
}

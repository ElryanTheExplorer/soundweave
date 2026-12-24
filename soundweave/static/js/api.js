let currentUser = localStorage.getItem('soundweave_user') || null;

export function setUser(uid) {
  currentUser = uid;
  if (uid) localStorage.setItem('soundweave_user', uid);
  else localStorage.removeItem('soundweave_user');
}

export function getUser() { return currentUser; }

export async function api(path, opts) {
  let url = '/api' + path;
  if (currentUser && !url.includes('user=')) {
    url += (url.includes('?') ? '&' : '?') + 'user=' + encodeURIComponent(currentUser);
  }
  const res = await fetch(url, opts);
  if (!res.ok) throw new Error(`API ${res.status}: ${path}`);
  return res.json();
}

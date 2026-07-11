// Fetch wrapper: attaches the access token, transparently refreshes it once
// on a 401, and normalizes errors. 402 responses carry upgrade_required info
// that the UI surfaces as an upgrade prompt.

// Backend base URL. Empty in local dev (Vite proxies /api and /ws to
// localhost:8000). In production set VITE_API_BASE to the deployed backend,
// e.g. https://recruit-backend.up.railway.app (no trailing slash).
export const API_BASE = (import.meta.env.VITE_API_BASE || '').replace(/\/$/, '');

let onUpgradeRequired = null;
export function setUpgradeHandler(fn) { onUpgradeRequired = fn; }

export function getTokens() {
  try { return JSON.parse(localStorage.getItem('recruit_tokens')) || {}; }
  catch { return {}; }
}
export function setTokens(tokens) {
  localStorage.setItem('recruit_tokens', JSON.stringify(tokens));
}
export function clearTokens() { localStorage.removeItem('recruit_tokens'); }

async function tryRefresh() {
  const { refresh_token } = getTokens();
  if (!refresh_token) return false;
  const r = await fetch(`${API_BASE}/api/auth/refresh`, {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify({ refresh_token }),
  });
  if (!r.ok) { clearTokens(); return false; }
  const data = await r.json();
  setTokens({ ...getTokens(), access_token: data.access_token });
  return true;
}

export class ApiError extends Error {
  constructor(status, detail) {
    super(typeof detail === 'string' ? detail : (detail?.message || 'Request failed'));
    this.status = status;
    this.detail = detail;
  }
}

export async function api(path, { method = 'GET', body, formData, retry = true } = {}) {
  const headers = {};
  const { access_token } = getTokens();
  if (access_token) headers.authorization = `Bearer ${access_token}`;
  if (body !== undefined) headers['content-type'] = 'application/json';

  const res = await fetch(`${API_BASE}${path}`, {
    method,
    headers,
    body: formData || (body !== undefined ? JSON.stringify(body) : undefined),
  });

  if (res.status === 401 && retry && access_token) {
    if (await tryRefresh()) return api(path, { method, body, formData, retry: false });
  }
  if (res.status === 204) return null;

  let data = null;
  try { data = await res.json(); } catch { /* non-JSON */ }

  if (!res.ok) {
    const detail = data?.detail ?? data;
    if (res.status === 402 && onUpgradeRequired) onUpgradeRequired(detail);
    throw new ApiError(res.status, detail);
  }
  return data;
}

export const get = (path) => api(path);
export const post = (path, body) => api(path, { method: 'POST', body });
export const put = (path, body) => api(path, { method: 'PUT', body });
export const del = (path) => api(path, { method: 'DELETE' });

export function fileUrl(key) {
  return key ? (key.startsWith('http') ? key : `${API_BASE}/api/files/${key}`) : null;
}

export async function uploadFile(path, file) {
  const fd = new FormData();
  fd.append('file', file);
  return api(path, { method: 'POST', formData: fd });
}

// Authenticated file fetch (resumes) -> object URL for viewing/downloading.
export async function fetchFileBlob(key) {
  const { access_token } = getTokens();
  const res = await fetch(`${API_BASE}/api/files/${key}`, {
    headers: access_token ? { authorization: `Bearer ${access_token}` } : {},
  });
  if (!res.ok) throw new ApiError(res.status, 'Could not load file');
  return URL.createObjectURL(await res.blob());
}

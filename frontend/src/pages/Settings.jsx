import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { API_BASE, ApiError, get, getTokens, post, put } from '../api.js';
import { useAuth } from '../auth.jsx';
import { Modal, Spinner, useFetch, useToast } from '../components.jsx';

async function downloadMyData() {
  const { access_token } = getTokens();
  const res = await fetch(`${API_BASE}/api/account/export`, {
    headers: access_token ? { authorization: `Bearer ${access_token}` } : {},
  });
  if (!res.ok) {
    let detail = 'Could not prepare your download';
    try { detail = (await res.json()).detail || detail; } catch { /* non-JSON */ }
    throw new ApiError(res.status, detail);
  }
  const match = /filename="([^"]+)"/.exec(res.headers.get('content-disposition') || '');
  const url = URL.createObjectURL(await res.blob());
  const a = document.createElement('a');
  a.href = url;
  a.download = match ? match[1] : 'recruit-data.zip';
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

function DeleteAccountModal({ onClose }) {
  const { logout } = useAuth();
  const navigate = useNavigate();
  const toast = useToast();
  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    setError('');
    try {
      await post('/api/account/delete', { password, confirm });
      logout();
      toast('Your account has been deleted');
      navigate('/login', { replace: true });
    } catch (err) {
      setError(err.message);
      setBusy(false);
    }
  }

  return (
    <Modal title="Delete your account" onClose={onClose}>
      <form onSubmit={submit}>
        <p>
          This permanently deletes your profile, applications, posts, connections, messages
          and uploaded files. It can't be undone.
        </p>
        <p className="muted small">Want a copy first? Close this and use "Download my data".</p>
        <div className="field mt-1">
          <label htmlFor="delete-password">Password</label>
          <input id="delete-password" className="input" type="password" autoComplete="current-password"
                 value={password} onChange={(e) => setPassword(e.target.value)} required />
        </div>
        <div className="field mt-1">
          <label htmlFor="delete-confirm">Type DELETE to confirm</label>
          <input id="delete-confirm" className="input" value={confirm}
                 onChange={(e) => setConfirm(e.target.value)} required />
        </div>
        {error && <div className="form-error">{error}</div>}
        <div className="row mt-1" style={{ gap: 8 }}>
          <button type="submit" className="btn danger"
                  disabled={busy || !password || confirm.trim().toUpperCase() !== 'DELETE'}>
            {busy ? 'Deleting…' : 'Delete my account'}
          </button>
          <button type="button" className="btn ghost" onClick={onClose}>Cancel</button>
        </div>
      </form>
    </Modal>
  );
}

export default function Settings() {
  const { me, refreshMe } = useAuth();
  const toast = useToast();
  const { data: emailPrefs, loading, reload } = useFetch(() => get('/api/notifications/email-preferences'), []);
  const { data: billing } = useFetch(() => get('/api/billing/status'), []);
  const [exporting, setExporting] = useState(false);
  const [deleting, setDeleting] = useState(false);

  if (loading || !me) return <Spinner />;

  async function toggle(key, enabled) {
    const prefs = { ...(me.notification_prefs || {}), [key]: enabled };
    await put('/api/profiles/me', { notification_prefs: prefs });
    await refreshMe();
    reload();
    toast('Preference saved');
  }

  async function exportData() {
    setExporting(true);
    try {
      await downloadMyData();
    } catch (err) {
      toast(err.message, 'error');
    } finally {
      setExporting(false);
    }
  }

  return (
    <div style={{ maxWidth: 640, margin: '0 auto' }}>
      <h1>Settings</h1>

      <div className="card">
        <h3>Account</h3>
        <p className="muted">
          {me.full_name} · {me.email} · <span className="badge">{me.role.replace('_', ' ')}</span>
        </p>
        <Link to={`/profile/${me.id}`} className="btn secondary sm">Edit profile</Link>
      </div>

      <div className="card">
        <h3>Subscription</h3>
        <p>
          Current plan: <span className={`badge ${me.effective_tier === 'premium' ? 'green' : ''}`}>
            {me.effective_tier === 'premium' ? '⭐ Premium' : 'Free'}
          </span>
          {me.trial_active && <span className="muted small"> (trial ends {new Date(me.trial_ends_at).toLocaleDateString()})</span>}
        </p>
        {billing && me.effective_tier !== 'premium' && (
          <p className="muted small">
            Applications used this month: {billing.limits.applications_per_month.used}/{billing.limits.applications_per_month.limit} ·
            Saved searches: {billing.limits.saved_searches.used}/{billing.limits.saved_searches.limit}
          </p>
        )}
        <Link to="/upgrade" className="btn sm">
          {me.effective_tier === 'premium' ? 'Manage subscription' : 'Upgrade to Premium'}
        </Link>
      </div>

      <div className="card">
        <h3>Email notifications</h3>
        <p className="muted small">In-app notifications are always on; choose what also lands in your inbox.</p>
        {emailPrefs?.categories.map((c) => (
          <label key={c.key} className="checkbox-row mt-1">
            <input type="checkbox" checked={c.enabled} onChange={(e) => toggle(c.key, e.target.checked)} />
            {c.label}
          </label>
        ))}
      </div>

      <div className="card">
        <h3>Privacy & safety</h3>
        <p className="muted small">Manage who can reach you.</p>
        <Link to="/network?tab=blocked" className="btn ghost sm">Blocked users</Link>
      </div>

      <div className="card">
        <h3>Your data</h3>
        <p className="muted small">
          Download a copy of everything Recruit stores about you, including your uploaded files.
        </p>
        <button className="btn secondary sm" onClick={exportData} disabled={exporting}>
          {exporting ? 'Preparing…' : 'Download my data'}
        </button>
        <hr style={{ margin: '16px 0', border: 0, borderTop: '1px solid var(--gray-200, #eee)' }} />
        <p className="muted small">Permanently delete your account and everything tied to it.</p>
        <button className="btn danger sm" onClick={() => setDeleting(true)}>Delete account</button>
      </div>
      {deleting && <DeleteAccountModal onClose={() => setDeleting(false)} />}
    </div>
  );
}

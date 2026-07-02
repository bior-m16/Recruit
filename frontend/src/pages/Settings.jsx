import { Link } from 'react-router-dom';
import { get, put } from '../api.js';
import { useAuth } from '../auth.jsx';
import { Spinner, useFetch, useToast } from '../components.jsx';

export default function Settings() {
  const { me, refreshMe } = useAuth();
  const toast = useToast();
  const { data: emailPrefs, loading, reload } = useFetch(() => get('/api/notifications/email-preferences'), []);
  const { data: billing } = useFetch(() => get('/api/billing/status'), []);

  if (loading || !me) return <Spinner />;

  async function toggle(key, enabled) {
    const prefs = { ...(me.notification_prefs || {}), [key]: enabled };
    await put('/api/profiles/me', { notification_prefs: prefs });
    await refreshMe();
    reload();
    toast('Preference saved');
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
    </div>
  );
}

import { useState } from 'react';
import { Link } from 'react-router-dom';
import { get, post, put } from '../api.js';
import { Avatar, Empty, Spinner, timeAgo, useDebounced, useFetch, useToast } from '../components.jsx';

function Metrics() {
  const { data: m } = useFetch(() => get('/api/admin/metrics'), []);
  if (!m) return <Spinner />;
  const tiles = [
    [m.total_users, 'Total users'], [m.candidates, 'Candidates'], [m.employers, 'Employers'],
    [m.companies, 'Companies'], [m.open_jobs, 'Open jobs'], [m.applications, 'Applications'],
    [m.posts, 'Posts'], [m.new_users_7d, 'New users (7d)'], [m.applications_7d, 'Applications (7d)'],
    [m.premium_users, 'Premium users'], [m.pending_verifications, 'Pending verifications'],
    [m.open_reports, 'Open reports'],
  ];
  return (
    <div className="stat-tiles">
      {tiles.map(([num, lbl]) => (
        <div className="stat-tile" key={lbl}><div className="num">{num}</div><div className="lbl">{lbl}</div></div>
      ))}
    </div>
  );
}

function Users() {
  const toast = useToast();
  const [q, setQ] = useState('');
  const debounced = useDebounced(q, 300);
  const { data: users, reload } = useFetch(
    () => get(`/api/admin/users?q=${encodeURIComponent(debounced)}`), [debounced]);

  async function toggleSuspend(u) {
    const suspend = u.account_status !== 'suspended';
    if (!window.confirm(`${suspend ? 'Suspend' : 'Reinstate'} ${u.full_name}?`)) return;
    await post(`/api/admin/users/${u.id}/suspend?suspend=${suspend}`);
    reload();
  }
  async function setSubscription(u, status) {
    await post(`/api/admin/users/${u.id}/subscription`, { subscription_status: status });
    toast(`${u.full_name} → ${status}`);
    reload();
  }

  return (
    <>
      <input className="input mb-1" placeholder="Search users by name or email…" value={q}
        onChange={(e) => setQ(e.target.value)} aria-label="Search users" />
      <table className="table card">
        <thead><tr><th>User</th><th>Role</th><th>Plan (dev toggle)</th><th>Status</th><th /></tr></thead>
        <tbody>
          {users?.map((u) => (
            <tr key={u.id}>
              <td>
                <Link to={`/profile/${u.id}`} className="row">
                  <span className="stack">
                    <span className="strong">{u.full_name}</span>
                    <span className="muted small">{u.email}</span>
                  </span>
                </Link>
              </td>
              <td><span className="badge">{u.role.replace('_', ' ')}</span></td>
              <td>
                <select className="input" style={{ width: 'auto', padding: '3px 6px' }}
                  value={u.subscription_status}
                  onChange={(e) => setSubscription(u, e.target.value)}
                  aria-label={`Subscription for ${u.full_name}`}>
                  {['free', 'trial', 'active', 'past_due', 'canceled'].map((s) => (
                    <option key={s} value={s}>{s === 'active' ? 'active (premium)' : s}</option>
                  ))}
                </select>
              </td>
              <td>
                <span className={`badge ${u.account_status === 'suspended' ? 'red' : 'green'}`}>
                  {u.account_status}
                </span>
              </td>
              <td>
                <button className="btn ghost sm" onClick={() => toggleSuspend(u)}>
                  {u.account_status === 'suspended' ? 'Reinstate' : 'Suspend'}
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}

function CompanyQueue() {
  const toast = useToast();
  const { data: companies, reload } = useFetch(() => get('/api/admin/companies/pending'), []);
  if (!companies) return <Spinner />;

  async function decide(c, approve) {
    await post(`/api/admin/companies/${c.id}/verify?approve=${approve}`);
    toast(approve ? `${c.name} verified ✓` : `${c.name} sent back to unverified`);
    reload();
  }

  return (
    <>
      {companies.length === 0 && <Empty icon="✅">No companies waiting for verification.</Empty>}
      {companies.map((c) => (
        <div key={c.id} className="card">
          <div className="row between" style={{ flexWrap: 'wrap', gap: 8 }}>
            <div className="stack">
              <span className="row" style={{ gap: 8 }}>
                <Link to={`/companies/${c.id}`} className="strong">{c.name}</Link>
                <span className={`badge ${c.verification_status === 'pending' ? 'amber' : ''}`}>{c.verification_status}</span>
                {c.email_domain_matches
                  ? <span className="badge green">✓ email domain matches website</span>
                  : <span className="badge red">✗ domain mismatch</span>}
              </span>
              <span className="muted small">
                {c.website || 'no website'} · {c.industry || 'no industry'} · owner: {c.owner_name} ({c.owner_email})
                {c.verification_submitted_at && ` · submitted ${timeAgo(c.verification_submitted_at)}`}
              </span>
              {c.verification_note && <span className="small">📝 “{c.verification_note}”</span>}
            </div>
            <div className="btn-row">
              <button className="btn sm" onClick={() => decide(c, true)}>Approve</button>
              <button className="btn danger sm" onClick={() => decide(c, false)}>Reject</button>
            </div>
          </div>
        </div>
      ))}
    </>
  );
}

function Moderation() {
  const toast = useToast();
  const { data, reload } = useFetch(() => get('/api/admin/moderation'), []);
  const { data: log } = useFetch(() => get('/api/admin/moderation/log?limit=15'), []);
  if (!data) return <Spinner />;

  async function decide(targetType, targetId, action) {
    const notes = window.prompt(`Notes for this ${action} decision (logged):`) || null;
    await post(`/api/admin/moderation/${targetType}/${targetId}`, { action, notes });
    toast(`Decision recorded: ${action}`);
    reload();
  }

  const Actions = ({ t }) => (
    <div className="btn-row">
      <button className="btn sm" onClick={() => decide(t.target_type, t.target_id, 'approve')}>Restore</button>
      <button className="btn danger sm" onClick={() => decide(t.target_type, t.target_id, 'reject')}>Remove</button>
      <button className="btn ghost sm" onClick={() => decide(t.target_type, t.target_id, 'escalate')}>Suspend account</button>
    </div>
  );

  return (
    <>
      <h3>Reported content</h3>
      {data.reported.length === 0 && <p className="muted">No open reports.</p>}
      {data.reported.map((r) => (
        <div key={`${r.target_type}-${r.target_id}`} className="card">
          <div className="row between" style={{ flexWrap: 'wrap', gap: 8 }}>
            <div className="stack" style={{ flex: 1 }}>
              <span>
                <span className="badge red">{r.report_count} report{r.report_count > 1 ? 's' : ''}</span>{' '}
                <span className="badge">{r.target_type}</span>{' '}
                <span className="badge amber">{(r.reasons || []).join(', ')}</span>
              </span>
              <span className="small clamp-2">
                {r.target ? `"${r.target.content}" — ${r.target.author_name}` : '(content deleted)'}
              </span>
              {r.target?.visibility_status === 'limited_reach' && (
                <span className="muted small">⚠ auto-limited pending this review</span>
              )}
            </div>
            <Actions t={r} />
          </div>
        </div>
      ))}

      <h3 className="mt-2">Auto-limited content (spam heuristics / report threshold)</h3>
      {data.limited_reach.length === 0 && <p className="muted">Nothing currently limited.</p>}
      {data.limited_reach.map((item) => (
        <div key={`${item.target_type}-${item.target_id}`} className="card tight row between" style={{ flexWrap: 'wrap', gap: 8 }}>
          <div className="stack" style={{ flex: 1 }}>
            <span><span className="badge amber">limited</span> <span className="badge">{item.target_type}</span></span>
            <span className="small clamp-2">"{item.content}" — {item.author_name}</span>
          </div>
          <Actions t={item} />
        </div>
      ))}

      <h3 className="mt-2">Action log</h3>
      <table className="table card">
        <thead><tr><th>When</th><th>Admin</th><th>Action</th><th>Target</th><th>Notes</th></tr></thead>
        <tbody>
          {log?.map((l) => (
            <tr key={l.id}>
              <td>{timeAgo(l.created_at)}</td><td>{l.admin_name}</td>
              <td><span className="badge">{l.action}</span></td>
              <td>{l.target_type}</td><td className="small muted">{l.notes || '—'}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}

function SettingsTab() {
  const toast = useToast();
  const { data: settings, reload } = useFetch(() => get('/api/admin/settings'), []);
  if (!settings) return <Spinner />;

  async function edit(s) {
    const raw = window.prompt(`New JSON value for ${s.key}:`, JSON.stringify(s.value));
    if (raw == null) return;
    try {
      await put(`/api/admin/settings/${s.key}`, { value: JSON.parse(raw) });
      toast('Setting saved');
      reload();
    } catch (e) { toast(e.message || 'Invalid JSON', 'error'); }
  }

  return (
    <table className="table card">
      <thead><tr><th>Key</th><th>Value</th><th /></tr></thead>
      <tbody>
        {settings.map((s) => (
          <tr key={s.key}>
            <td className="strong">{s.key}</td>
            <td className="small" style={{ maxWidth: 380, overflow: 'hidden', textOverflow: 'ellipsis' }}>
              {JSON.stringify(s.value)}
            </td>
            <td><button className="btn ghost sm" onClick={() => edit(s)}>Edit</button></td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

export default function Admin() {
  const [tab, setTab] = useState('metrics');
  const tabs = [
    ['metrics', '📊 Metrics'], ['users', '👥 Users'], ['companies', '🏢 Verification queue'],
    ['moderation', '🛡️ Moderation'], ['settings', '⚙️ Settings'],
  ];
  return (
    <div>
      <h1>Platform admin</h1>
      <div className="tabs" role="tablist">
        {tabs.map(([k, label]) => (
          <button key={k} className={`tab ${tab === k ? 'active' : ''}`} onClick={() => setTab(k)}>{label}</button>
        ))}
      </div>
      {tab === 'metrics' && <Metrics />}
      {tab === 'users' && <Users />}
      {tab === 'companies' && <CompanyQueue />}
      {tab === 'moderation' && <Moderation />}
      {tab === 'settings' && <SettingsTab />}
    </div>
  );
}

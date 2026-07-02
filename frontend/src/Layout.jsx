import { useEffect, useRef, useState } from 'react';
import { Link, NavLink, useNavigate } from 'react-router-dom';
import { get } from './api.js';
import { useAuth } from './auth.jsx';
import { Avatar, Logo, useDebounced } from './components.jsx';
import { useWs } from './ws.jsx';
import AssistantDock from './pages/AssistantDock.jsx';

function GlobalSearch() {
  const [q, setQ] = useState('');
  const [results, setResults] = useState(null);
  const [open, setOpen] = useState(false);
  const debounced = useDebounced(q, 300); // debounced: no query per keystroke
  const navigate = useNavigate();
  const boxRef = useRef(null);

  useEffect(() => {
    if (!debounced.trim()) { setResults(null); return; }
    get(`/api/search?q=${encodeURIComponent(debounced)}`)
      .then(setResults).catch(() => {});
  }, [debounced]);

  useEffect(() => {
    const onClick = (e) => { if (!boxRef.current?.contains(e.target)) setOpen(false); };
    document.addEventListener('mousedown', onClick);
    return () => document.removeEventListener('mousedown', onClick);
  }, []);

  const go = (path) => { setOpen(false); setQ(''); navigate(path); };
  const hasAny = results && ['people', 'companies', 'jobs', 'schools'].some((k) => results[k]?.length);

  return (
    <div className="search-box" ref={boxRef}>
      <input
        className="input" placeholder="Search jobs, people, companies…" value={q}
        aria-label="Global search"
        onChange={(e) => { setQ(e.target.value); setOpen(true); }}
        onFocus={() => setOpen(true)}
        onKeyDown={(e) => { if (e.key === 'Enter' && q.trim()) go(`/search?q=${encodeURIComponent(q)}`); }}
      />
      {open && q.trim() && (
        <div className="search-dropdown">
          {!hasAny && <div className="empty" style={{ padding: 14 }}>No matches yet…</div>}
          {results?.jobs?.length > 0 && <div className="search-section">Jobs</div>}
          {results?.jobs?.map((j) => (
            <button key={j.id} className="search-item" onClick={() => go(`/jobs/${j.id}`)}>
              <Avatar name={j.company_name} src={j.logo_url} size="sm" square />
              <span className="stack"><span className="strong">{j.title}</span><span className="muted small">{j.company_name}</span></span>
            </button>
          ))}
          {results?.people?.length > 0 && <div className="search-section">People</div>}
          {results?.people?.map((p) => (
            <button key={p.id} className="search-item" onClick={() => go(`/profile/${p.id}`)}>
              <Avatar name={p.full_name} src={p.avatar_url} size="sm" />
              <span className="stack"><span className="strong">{p.full_name}</span><span className="muted small">{p.headline || p.role}</span></span>
            </button>
          ))}
          {results?.companies?.length > 0 && <div className="search-section">Companies</div>}
          {results?.companies?.map((c) => (
            <button key={c.id} className="search-item" onClick={() => go(`/companies/${c.id}`)}>
              <Avatar name={c.name} src={c.logo_url} size="sm" square />
              <span className="stack"><span className="strong">{c.name}</span><span className="muted small">{c.industry || 'Company'}</span></span>
            </button>
          ))}
          {results?.schools?.length > 0 && <div className="search-section">Schools</div>}
          {results?.schools?.map((s) => (
            <button key={s.id} className="search-item" onClick={() => go(`/search?q=${encodeURIComponent(s.name)}`)}>
              <Avatar name={s.name} src={s.logo_url} size="sm" square />
              <span className="strong">{s.name}</span>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

function TrialBanner() {
  const { me } = useAuth();
  if (!me?.trial_active) return null;
  const days = Math.max(1, Math.ceil(me.trial_seconds_left / 86400));
  return (
    <div className="trial-banner">
      🎉 Full Premium access — {days} day{days > 1 ? 's' : ''} left in your free trial.{' '}
      <Link to="/upgrade">See what Premium keeps unlocked →</Link>
    </div>
  );
}

export default function Layout({ children }) {
  const { me, logout } = useAuth();
  const { unread } = useWs();
  const navigate = useNavigate();
  const [menuOpen, setMenuOpen] = useState(false);
  const [notifCount, setNotifCount] = useState(0);

  useEffect(() => {
    if (me) get('/api/notifications?limit=1').then((d) => setNotifCount(d.unread_count)).catch(() => {});
  }, [me?.id]);

  const totalNotif = notifCount + unread.notifications;

  const links = [
    { to: '/', icon: '🏠', label: 'Home' },
    { to: '/jobs', icon: '💼', label: 'Jobs' },
    { to: '/network', icon: '👥', label: 'Network' },
    { to: '/messages', icon: '💬', label: 'Messages', badge: unread.messages },
    { to: '/events', icon: '📅', label: 'Events' },
    { to: '/notifications', icon: '🔔', label: 'Alerts', badge: totalNotif },
  ];
  if (me?.role === 'employer') links.splice(2, 0, { to: '/employer', icon: '📋', label: 'Hiring' });
  if (me?.role === 'school_admin') links.splice(2, 0, { to: '/school', icon: '🎓', label: 'School' });
  if (me?.role === 'platform_admin') links.push({ to: '/admin', icon: '🛡️', label: 'Admin' });

  return (
    <div className="app-shell">
      <TrialBanner />
      <header className="topnav">
        <div className="container topnav-inner">
          <Logo withWord={window.innerWidth > 560} />
          <GlobalSearch />
          <nav className="nav-links" aria-label="Primary">
            {links.map((l) => (
              <NavLink key={l.to} to={l.to} end={l.to === '/'}
                className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}>
                <span className="icon" aria-hidden="true">{l.icon}</span>
                <span className="label">{l.label}</span>
                {l.badge > 0 && <span className="nav-badge">{l.badge > 9 ? '9+' : l.badge}</span>}
              </NavLink>
            ))}
            <div style={{ position: 'relative' }}>
              <button className="nav-link" onClick={() => setMenuOpen((o) => !o)}
                aria-haspopup="menu" aria-expanded={menuOpen}>
                <Avatar name={me?.full_name} src={me?.avatar_url} size="sm" />
                <span className="label">Me ▾</span>
              </button>
              {menuOpen && (
                <div className="search-dropdown" style={{ width: 200, right: 0, left: 'auto' }} role="menu">
                  <button className="search-item" onClick={() => { setMenuOpen(false); navigate(`/profile/${me.id}`); }}>View profile</button>
                  <button className="search-item" onClick={() => { setMenuOpen(false); navigate('/settings'); }}>Settings</button>
                  <button className="search-item" onClick={() => { setMenuOpen(false); navigate('/upgrade'); }}>
                    {me?.effective_tier === 'premium' ? 'Subscription' : '⭐ Upgrade to Premium'}
                  </button>
                  <button className="search-item" onClick={() => { logout(); navigate('/login'); }}>Sign out</button>
                </div>
              )}
            </div>
          </nav>
        </div>
      </header>
      <main className="container page" style={{ flex: 1 }}>{children}</main>
      <AssistantDock />
    </div>
  );
}

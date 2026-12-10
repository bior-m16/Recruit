import { useEffect, useRef, useState } from 'react';
import { Link, NavLink, useNavigate } from 'react-router-dom';
import { get } from './api.js';
import { useAuth } from './auth.jsx';
import {
  Bell, Briefcase, CalendarDays, ChevronDown, ClipboardList, GraduationCap, House, LogOut, MessageCircle,
  Monitor, Moon, Search, Settings, ShieldCheck, Sparkles, Sun, UserRound, Users,
} from 'lucide-react';
import { Avatar, Logo, useDebounced, useTheme } from './components.jsx';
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

  const inputRef = useRef(null);
  useEffect(() => {
    const onKey = (e) => {
      const tag = document.activeElement?.tagName;
      if (e.key === '/' && !['INPUT', 'TEXTAREA', 'SELECT'].includes(tag) && !document.activeElement?.isContentEditable) {
        e.preventDefault(); inputRef.current?.focus();
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);

  const go = (path) => { setOpen(false); setQ(''); navigate(path); };
  const hasAny = results && ['people', 'companies', 'jobs', 'schools'].some((k) => results[k]?.length);

  return (
    <div className="search-box" ref={boxRef} role="search">
      <Search size={16} className="search-icon" aria-hidden="true" />
      <input
        ref={inputRef} type="search"
        className="input" placeholder="Search jobs, people, companies…" value={q}
        aria-label="Global search" aria-expanded={open && !!q.trim()} aria-controls="global-search-results"
        autoComplete="off"
        onChange={(e) => { setQ(e.target.value); setOpen(true); }}
        onFocus={() => setOpen(true)}
        onKeyDown={(e) => {
          if (e.key === 'Enter' && q.trim()) go(`/search?q=${encodeURIComponent(q)}`);
          if (e.key === 'Escape') { setOpen(false); e.currentTarget.blur(); }
        }}
      />
      <kbd className="search-kbd" aria-hidden="true">/</kbd>
      {open && q.trim() && (
        <div className="search-dropdown" id="global-search-results">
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
      <Sparkles size={14} aria-hidden="true" style={{ display: 'inline', verticalAlign: '-2px', marginRight: 6 }} />
      Full Premium access — {days} day{days > 1 ? 's' : ''} left in your free trial.{' '}
      <Link to="/upgrade">See what Premium keeps unlocked →</Link>
    </div>
  );
}

const THEME_OPTIONS = [
  { value: 'light', label: 'Light', Icon: Sun },
  { value: 'dark', label: 'Dark', Icon: Moon },
  { value: 'system', label: 'Auto', Icon: Monitor },
];

function UserMenu() {
  const { me, logout } = useAuth();
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);
  const [theme, setTheme] = useTheme();
  const ref = useRef(null);
  const triggerRef = useRef(null);

  useEffect(() => {
    if (!open) return undefined;
    const onClick = (e) => { if (!ref.current?.contains(e.target)) setOpen(false); };
    const onKey = (e) => {
      if (e.key === 'Escape') { setOpen(false); triggerRef.current?.focus(); }
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
        const items = [...ref.current.querySelectorAll('[role="menuitem"]')];
        const i = items.indexOf(document.activeElement);
        const next = e.key === 'ArrowDown' ? (i + 1) % items.length : (i - 1 + items.length) % items.length;
        e.preventDefault(); items[next]?.focus();
      }
    };
    document.addEventListener('mousedown', onClick);
    document.addEventListener('keydown', onKey);
    return () => { document.removeEventListener('mousedown', onClick); document.removeEventListener('keydown', onKey); };
  }, [open]);

  const go = (path) => { setOpen(false); navigate(path); };

  return (
    <div className="user-menu" ref={ref}>
      <button ref={triggerRef} className="user-trigger" onClick={() => setOpen((o) => !o)}
        aria-haspopup="menu" aria-expanded={open} aria-label="Account menu">
        <Avatar name={me?.full_name} src={me?.avatar_url} size="sm" />
        <ChevronDown size={14} aria-hidden="true" />
      </button>
      {open && (
        <div className="menu" role="menu" aria-label="Account">
          <div className="menu-header">
            <Avatar name={me?.full_name} src={me?.avatar_url} />
            <div className="stack" style={{ gap: 0 }}>
              <span className="strong">{me?.full_name}</span>
              <span className="muted small">{me?.email}</span>
            </div>
          </div>
          <div className="menu-sep" />
          <button role="menuitem" className="menu-item" onClick={() => go(`/profile/${me.id}`)}><UserRound size={16} aria-hidden="true" />View profile</button>
          <button role="menuitem" className="menu-item" onClick={() => go('/settings')}><Settings size={16} aria-hidden="true" />Settings</button>
          <button role="menuitem" className="menu-item" onClick={() => go('/upgrade')}>
            <Sparkles size={16} aria-hidden="true" />
            {me?.effective_tier === 'premium' ? 'Subscription' : 'Upgrade to Premium'}
          </button>
          <div className="menu-sep" />
          <div className="menu-label" id="theme-label">Theme</div>
          <div className="segmented" role="radiogroup" aria-labelledby="theme-label">
            {THEME_OPTIONS.map(({ value, label, Icon }) => (
              <button key={value} role="radio" aria-checked={theme === value} onClick={() => setTheme(value)}>
                <Icon size={14} aria-hidden="true" />{label}
              </button>
            ))}
          </div>
          <div className="menu-sep" />
          <button role="menuitem" className="menu-item" onClick={() => { setOpen(false); logout(); navigate('/login'); }}>
            <LogOut size={16} aria-hidden="true" />Sign out
          </button>
        </div>
      )}
    </div>
  );
}

export default function Layout({ children }) {
  const { me } = useAuth();
  const { unread } = useWs();
  const [notifCount, setNotifCount] = useState(0);

  useEffect(() => {
    if (me) get('/api/notifications?limit=1').then((d) => setNotifCount(d.unread_count)).catch(() => {});
  }, [me?.id]);

  const totalNotif = notifCount + unread.notifications;

  const links = [
    { to: '/', Icon: House, label: 'Home' },
    { to: '/jobs', Icon: Briefcase, label: 'Jobs' },
    { to: '/network', Icon: Users, label: 'Network' },
    { to: '/messages', Icon: MessageCircle, label: 'Messages', badge: unread.messages },
    { to: '/events', Icon: CalendarDays, label: 'Events' },
    { to: '/notifications', Icon: Bell, label: 'Alerts', badge: totalNotif },
  ];
  if (me?.role === 'employer') links.splice(2, 0, { to: '/employer', Icon: ClipboardList, label: 'Hiring' });
  if (me?.role === 'school_admin') links.splice(2, 0, { to: '/school', Icon: GraduationCap, label: 'School' });
  if (me?.role === 'platform_admin') links.push({ to: '/admin', Icon: ShieldCheck, label: 'Admin' });

  return (
    <div className="app-shell">
      <a href="#main" className="skip-link">Skip to content</a>
      <TrialBanner />
      <header className="topnav">
        <div className="container topnav-inner">
          <Logo />
          <GlobalSearch />
          <nav className="nav-links" aria-label="Primary">
            {links.map(({ to, Icon, label, badge }) => (
              <NavLink key={to} to={to} end={to === '/'}
                aria-label={badge > 0 ? `${label}, ${badge} unread` : label}
                className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}>
                <span className="icon" aria-hidden="true"><Icon size={20} strokeWidth={1.9} /></span>
                <span className="label" aria-hidden="true">{label}</span>
                {badge > 0 && <span className="nav-badge" aria-hidden="true">{badge > 9 ? '9+' : badge}</span>}
              </NavLink>
            ))}
          </nav>
          <UserMenu />
        </div>
      </header>
      <main id="main" tabIndex={-1} className="container page" style={{ flex: 1 }}>{children}</main>
      <AssistantDock />
    </div>
  );
}

import { createContext, useContext, useEffect, useRef, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import {
  Ban, Bell, Bookmark, BookmarkCheck, Briefcase, Building2, CalendarDays, CircleAlert, CircleCheck,
  FileText, GraduationCap, Inbox, Info, Mail, MessageCircle, Newspaper, SearchX, Sparkles, Star, Users, X,
} from 'lucide-react';
import { fileUrl } from './api.js';

/* ---------- brand ---------- */
export function Logo({ size, withWord = true }) {
  return (
    <Link to="/" className="row logo-link" style={{ gap: 8 }} aria-label="Recruit home">
      <span className={`logo-badge ${size === 'lg' ? 'lg' : ''}`} aria-hidden="true">R</span>
      {withWord && <span className="logo-word">Recr<em>uit</em></span>}
    </Link>
  );
}

/* ---------- theme (light / dark / system) ---------- */
const THEME_KEY = 'recruit-theme';
function resolveTheme(pref) {
  if (pref === 'light' || pref === 'dark') return pref;
  return window.matchMedia?.('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
}
export function useTheme() {
  const [pref, setPref] = useState(() => localStorage.getItem(THEME_KEY) || 'system');
  useEffect(() => {
    const apply = () => { document.documentElement.dataset.theme = resolveTheme(pref); };
    apply();
    if (pref === 'system') localStorage.removeItem(THEME_KEY); else localStorage.setItem(THEME_KEY, pref);
    const mq = window.matchMedia?.('(prefers-color-scheme: dark)');
    mq?.addEventListener?.('change', apply);
    return () => mq?.removeEventListener?.('change', apply);
  }, [pref]);
  return [pref, setPref];
}

/* ---------- primitives ---------- */
function hueFor(text) {
  let h = 0;
  for (const ch of text || '') h = (h * 31 + ch.charCodeAt(0)) % 360;
  return h;
}

export function Avatar({ name, src, size = '', square = false }) {
  const initials = (name || '?').split(' ').filter(Boolean).map((w) => w[0]).slice(0, 2).join('').toUpperCase();
  return (
    <span className={`avatar ${size} ${square ? 'square' : ''} ${src ? '' : 'tinted'}`}
      style={src ? undefined : { '--h': hueFor(name) }}>
      {src ? <img src={fileUrl(src)} alt={name || ''} loading="lazy" /> : <span aria-hidden="true">{initials}</span>}
    </span>
  );
}

/* Loading state: shimmering skeleton rows instead of a bare spinner. */
export function Spinner({ rows = 3 }) {
  return (
    <div className="skeleton-list" role="status" aria-live="polite">
      <span className="sr-only">Loading…</span>
      {Array.from({ length: rows }, (_, i) => (
        <div className="skeleton-card" key={i} aria-hidden="true">
          <span className="skeleton circle" />
          <div className="stack" style={{ flex: 1, gap: 10, paddingTop: 4 }}>
            <span className="skeleton line-lg" />
            <span className="skeleton line" />
            <span className="skeleton line-sm" />
          </div>
        </div>
      ))}
    </div>
  );
}

/* Pages pass an emoji for the empty-state icon; map it to a crisp line icon. */
const EMPTY_ICONS = {
  '🔍': SearchX, '📰': Newspaper, '⭐': Star, '🔔': Bell, '🎓': GraduationCap, '🧑‍🎓': GraduationCap,
  '🏢': Building2, '📄': FileText, '💼': Briefcase, '👥': Users, '✨': Sparkles, '🚫': Ban,
  '💬': MessageCircle, '✉️': Mail, '✅': CircleCheck, '📅': CalendarDays, '🗂️': Inbox,
};

export function Empty({ icon = '🗂️', children }) {
  const IconCmp = typeof icon === 'string' ? EMPTY_ICONS[icon] : null;
  return (
    <div className="empty">
      <span className="icon" aria-hidden="true">{IconCmp ? <IconCmp size={24} strokeWidth={1.75} /> : icon}</span>
      <div>{children}</div>
    </div>
  );
}

const FOCUSABLE = 'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

export function Modal({ title, onClose, children, wide }) {
  const dialogRef = useRef(null);
  const closeRef = useRef(onClose);
  closeRef.current = onClose;
  useEffect(() => {
    const previouslyFocused = document.activeElement;
    const node = dialogRef.current;
    const first = node?.querySelector('input, select, textarea') || node?.querySelector(FOCUSABLE);
    first?.focus();
    const onKey = (e) => {
      if (e.key === 'Escape') closeRef.current();
      if (e.key === 'Tab' && node) {
        const items = [...node.querySelectorAll(FOCUSABLE)];
        if (!items.length) return;
        const [a, b] = [items[0], items[items.length - 1]];
        if (e.shiftKey && document.activeElement === a) { e.preventDefault(); b.focus(); }
        else if (!e.shiftKey && document.activeElement === b) { e.preventDefault(); a.focus(); }
      }
    };
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    window.addEventListener('keydown', onKey);
    return () => {
      window.removeEventListener('keydown', onKey);
      document.body.style.overflow = prevOverflow;
      previouslyFocused?.focus?.();
    };
  }, []);
  const titleId = `modal-${(title || 'dialog').replace(/\W+/g, '-').toLowerCase()}`;
  return (
    <div className="modal-overlay" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div ref={dialogRef} className="modal" style={wide ? { maxWidth: 760 } : {}} role="dialog" aria-modal="true" aria-labelledby={titleId}>
        <div className="modal-head">
          <h2 id={titleId}>{title}</h2>
          <button className="btn ghost sm icon-only" onClick={onClose} aria-label="Close dialog"><X size={16} /></button>
        </div>
        {children}
      </div>
    </div>
  );
}

export function UnverifiedFlag() {
  return (
    <span className="unverified-flag" tabIndex={0} aria-label="Unverified listing warning">
      <Info size={15} aria-hidden="true" />
      <span className="tooltip" role="tooltip">
        Unverified listing — this employer has not been verified. Continue at your own risk.
      </span>
    </span>
  );
}

/* ---------- toasts ---------- */
const ToastContext = createContext(() => {});
export function ToastProvider({ children }) {
  const [toasts, setToasts] = useState([]);
  const push = (message, kind = 'info') => {
    const id = Math.random();
    setToasts((t) => [...t, { id, message, kind }]);
    setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), 3800);
  };
  return (
    <ToastContext.Provider value={push}>
      {children}
      <div className="toast-wrap" role="status" aria-live="polite">
        {toasts.map((t) => (
          <div key={t.id} className={`toast ${t.kind === 'error' ? 'error' : ''}`} role={t.kind === 'error' ? 'alert' : undefined}>
            {t.kind === 'error' ? <CircleAlert size={16} aria-hidden="true" /> : <CircleCheck size={16} aria-hidden="true" />}
            {t.message}
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}
export function useToast() { return useContext(ToastContext); }

/* ---------- helpers ---------- */
export function timeAgo(iso) {
  if (!iso) return '';
  const secs = (Date.now() - new Date(iso).getTime()) / 1000;
  if (secs < 60) return 'just now';
  if (secs < 3600) return `${Math.floor(secs / 60)}m ago`;
  if (secs < 86400) return `${Math.floor(secs / 3600)}h ago`;
  if (secs < 86400 * 30) return `${Math.floor(secs / 86400)}d ago`;
  return new Date(iso).toLocaleDateString();
}

export function payRange(job) {
  if (job.pay_min == null && job.pay_max == null) return null;
  const fmt = (n) => {
    n = Number(n);
    return n >= 1000 ? `$${Math.round(n / 1000)}k` : `$${n}/hr`;
  };
  if (job.pay_min != null && job.pay_max != null) return `${fmt(job.pay_min)}–${fmt(job.pay_max)}`;
  return fmt(job.pay_min ?? job.pay_max);
}

export const EMPLOYMENT_LABELS = {
  full_time: 'Full-time', part_time: 'Part-time', internship: 'Internship',
  contract: 'Contract', temporary: 'Temporary',
};

/* ---------- job card ---------- */
export function JobCard({ job, onSave, saved, actions }) {
  const navigate = useNavigate();
  return (
    <div className="card tight">
      <div className="row start">
        <Avatar name={job.company_name} src={job.logo_url} square />
        <div className="stack" style={{ flex: 1 }}>
          <div className="row" style={{ gap: 6 }}>
            <Link to={`/jobs/${job.id}`} className="strong job-title">{job.title}</Link>
            {job.verification_status !== 'verified' && <UnverifiedFlag />}
            {job.is_featured && <span className="badge red">Featured</span>}
          </div>
          <span className="muted">
            <Link to={`/companies/${job.company_id}`} className="strong" style={{ color: 'var(--color-text-2)' }}>{job.company_name}</Link>
            {job.location ? ` · ${job.location}` : ''}
            {job.work_mode && job.work_mode !== 'onsite' ? ` · ${job.work_mode}` : ''}
          </span>
          <div className="pill-row">
            <span className="badge">{EMPLOYMENT_LABELS[job.employment_type] || job.employment_type}</span>
            {payRange(job) && <span className="badge green">{payRange(job)}</span>}
            {job.created_at && <span className="badge">{timeAgo(job.created_at)}</span>}
          </div>
        </div>
        <div className="stack" style={{ alignItems: 'flex-end', gap: 6 }}>
          {onSave && (
            <button className="btn ghost sm" onClick={() => onSave(job)} aria-pressed={!!saved}>
              {saved ? <BookmarkCheck size={14} aria-hidden="true" /> : <Bookmark size={14} aria-hidden="true" />}
              {saved ? 'Saved' : 'Save'}
            </button>
          )}
          {actions}
          <button className="btn sm secondary" onClick={() => navigate(`/jobs/${job.id}`)}>View</button>
        </div>
      </div>
    </div>
  );
}

/* ---------- debounce hook ---------- */
export function useDebounced(value, ms = 300) {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => {
    const t = setTimeout(() => setDebounced(value), ms);
    return () => clearTimeout(t);
  }, [value, ms]);
  return debounced;
}

/* ---------- async data hook ---------- */
export function useFetch(fn, deps = []) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const reloadRef = useRef(0);
  const [tick, setTick] = useState(0);
  useEffect(() => {
    let alive = true;
    setLoading(true);
    fn().then((d) => { if (alive) { setData(d); setError(null); } })
      .catch((e) => { if (alive) setError(e); })
      .finally(() => { if (alive) setLoading(false); });
    return () => { alive = false; };
  }, [...deps, tick]);
  return { data, loading, error, reload: () => { reloadRef.current += 1; setTick(reloadRef.current); } };
}

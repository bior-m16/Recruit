import { createContext, useContext, useEffect, useRef, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { fileUrl } from './api.js';

/* ---------- brand ---------- */
export function Logo({ size, withWord = true }) {
  return (
    <Link to="/" className="row" style={{ gap: 8 }} aria-label="Recruit home">
      <span className={`logo-badge ${size === 'lg' ? 'lg' : ''}`} aria-hidden="true">R</span>
      {withWord && <span className="logo-word">Recr<em>uit</em></span>}
    </Link>
  );
}

/* ---------- primitives ---------- */
export function Avatar({ name, src, size = '', square = false }) {
  const initials = (name || '?').split(' ').map((w) => w[0]).slice(0, 2).join('').toUpperCase();
  return (
    <span className={`avatar ${size} ${square ? 'square' : ''}`}>
      {src ? <img src={fileUrl(src)} alt={name || ''} /> : initials}
    </span>
  );
}

export function Spinner() { return <div className="spinner" role="status" aria-label="Loading" />; }

export function Empty({ icon = '🗂️', children }) {
  return (
    <div className="empty">
      <span className="icon" aria-hidden="true">{icon}</span>
      {children}
    </div>
  );
}

export function Modal({ title, onClose, children, wide }) {
  useEffect(() => {
    const onKey = (e) => e.key === 'Escape' && onClose();
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose]);
  return (
    <div className="modal-overlay" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div className="modal" style={wide ? { maxWidth: 760 } : {}} role="dialog" aria-modal="true" aria-label={title}>
        <div className="row between mb-1">
          <h2>{title}</h2>
          <button className="btn ghost sm" onClick={onClose} aria-label="Close dialog">✕</button>
        </div>
        {children}
      </div>
    </div>
  );
}

export function UnverifiedFlag() {
  return (
    <span className="unverified-flag" tabIndex={0} aria-label="Unverified listing warning">
      ⓘ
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
      <div className="toast-wrap" aria-live="polite">
        {toasts.map((t) => (
          <div key={t.id} className={`toast ${t.kind === 'error' ? 'error' : ''}`}>{t.message}</div>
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
            <Link to={`/jobs/${job.id}`} className="strong">{job.title}</Link>
            {job.verification_status !== 'verified' && <UnverifiedFlag />}
            {job.is_featured && <span className="badge red">Featured</span>}
          </div>
          <span className="muted">
            <Link to={`/companies/${job.company_id}`}>{job.company_name}</Link>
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
              {saved ? '★ Saved' : '☆ Save'}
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

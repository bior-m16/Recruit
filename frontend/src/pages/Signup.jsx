import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { post } from '../api.js';
import { Logo } from '../components.jsx';

// Beta operator contact for data questions/deletion requests — update if you
// want a different address shown to testers.
const BETA_CONTACT_EMAIL = 'biorabrahamkuir@gmail.com';

const ROLES = [
  { key: 'candidate', label: 'Job seeker', hint: 'Students, grads, and career-changers looking for roles' },
  { key: 'employer', label: 'Employer', hint: 'Post jobs and hire talent for your company' },
  { key: 'school_admin', label: 'School', hint: 'Career services connecting students with employers' },
];

export default function Signup() {
  const navigate = useNavigate();
  const [role, setRole] = useState('candidate');
  const [form, setForm] = useState({ full_name: '', email: '', password: '' });
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(null);

  async function submit(e) {
    e.preventDefault();
    setBusy(true); setError('');
    try {
      const res = await post('/api/auth/signup', { ...form, role });
      setDone(res);
    } catch (err) {
      setError(err.message || 'Signup failed');
    } finally {
      setBusy(false);
    }
  }

  if (done) {
    return (
      <div className="auth-wrap">
        <div className="auth-card center">
          <Logo size="lg" withWord={false} />
          <h1 className="mt-2">Check your email 📬</h1>
          <p className="muted">
            We sent a verification link to <strong>{form.email}</strong>. Verify to activate your
            account — your <strong>3-day free Premium trial</strong> starts now.
          </p>
          {done.dev_verification_token && (
            <p className="small muted">
              Dev mode: <button className="btn sm secondary"
                onClick={() => navigate(`/verify-email?token=${done.dev_verification_token}`)}>
                Verify instantly
              </button>
            </p>
          )}
          <Link to="/login" className="btn ghost mt-1">Back to sign in</Link>
        </div>
      </div>
    );
  }

  return (
    <div className="auth-wrap">
      <div className="auth-card">
        <div className="center mb-1"><Logo size="lg" withWord={false} /></div>
        <h1 className="center">Join Recruit</h1>
        <p className="muted center">Every account starts with a 3-day free trial of Premium.</p>
        <form onSubmit={submit}>
          <div className="field">
            <label>I am a…</label>
            <div className="role-picker" role="radiogroup" aria-label="Account type">
              {ROLES.map((r) => (
                <button type="button" key={r.key} role="radio" aria-checked={role === r.key}
                  className={`role-option ${role === r.key ? 'active' : ''}`}
                  onClick={() => setRole(r.key)}>
                  {r.label}
                </button>
              ))}
            </div>
            <p className="form-hint">{ROLES.find((r) => r.key === role).hint}</p>
          </div>
          <div className="field">
            <label htmlFor="name">Full name</label>
            <input id="name" className="input" required value={form.full_name}
              onChange={(e) => setForm({ ...form, full_name: e.target.value })} />
          </div>
          <div className="field">
            <label htmlFor="email">Email</label>
            <input id="email" className="input" type="email" required value={form.email}
              onChange={(e) => setForm({ ...form, email: e.target.value })} autoComplete="email" />
            {role === 'employer' && (
              <p className="form-hint">Use your work email — it speeds up company verification.</p>
            )}
          </div>
          <div className="field">
            <label htmlFor="password">Password</label>
            <input id="password" className="input" type="password" required minLength={8}
              value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })}
              autoComplete="new-password" />
            <p className="form-hint">At least 8 characters.</p>
          </div>
          {error && <p className="form-error" role="alert">{error}</p>}
          <div className="small" style={{
            background: 'var(--gray-100)', borderRadius: 8, padding: '10px 12px',
            color: 'var(--gray-700)', marginBottom: 14,
          }}>
            <strong>Heads up — Recruit is an early beta.</strong> The data you add
            (profile, résumé, applications, messages) is used only to run the product and is
            never shared with or sold to third parties. Expect occasional rough edges. You can
            request deletion of your account and all your data at any time by emailing{' '}
            <a href={`mailto:${BETA_CONTACT_EMAIL}`} className="strong" style={{ color: 'var(--red)' }}>
              {BETA_CONTACT_EMAIL}
            </a>. Creating an account means you're okay with this.
          </div>
          <button className="btn" style={{ width: '100%' }} disabled={busy}>
            {busy ? 'Creating account…' : 'Create account'}
          </button>
        </form>
        <p className="muted center mt-2">
          Already have an account? <Link to="/login" className="strong" style={{ color: 'var(--red)' }}>Sign in</Link>
        </p>
      </div>
    </div>
  );
}

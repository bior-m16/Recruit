import { useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { post } from '../api.js';
import { Logo } from '../components.jsx';

export default function ResetPassword() {
  const [params] = useSearchParams();
  const token = params.get('token');
  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);

  async function submit(e) {
    e.preventDefault();
    setError('');
    if (password.length < 8) { setError('Use at least 8 characters.'); return; }
    if (password !== confirm) { setError("The passwords don't match."); return; }
    setBusy(true);
    try {
      await post('/api/auth/reset-password', { token, password });
      setDone(true);
    } catch (err) {
      setError(err.message || 'Could not reset your password.');
    } finally {
      setBusy(false);
    }
  }

  if (!token || done) {
    return (
      <div className="auth-wrap">
        <div className="auth-card center">
          <Logo size="lg" withWord={false} />
          {done ? (
            <>
              <h1 className="mt-2">Password updated ✅</h1>
              <p className="muted">You can sign in with your new password now. Any other
                devices that were signed in have been signed out.</p>
              <Link to="/login" className="btn">Sign in</Link>
            </>
          ) : (
            <>
              <h1 className="mt-2">Reset link missing</h1>
              <p className="muted">Open the link from your email again, or request a new one.</p>
              <Link to="/forgot-password" className="btn ghost">Request a new link</Link>
            </>
          )}
        </div>
      </div>
    );
  }

  return (
    <div className="auth-wrap">
      <div className="auth-card">
        <div className="center mb-1"><Logo size="lg" withWord={false} /></div>
        <h1 className="center">Choose a new password</h1>
        <form onSubmit={submit}>
          <div className="field">
            <label htmlFor="password">New password</label>
            <input id="password" className="input" type="password" required minLength={8}
              maxLength={128} value={password} onChange={(e) => setPassword(e.target.value)}
              autoComplete="new-password" autoFocus />
          </div>
          <div className="field">
            <label htmlFor="confirm">Confirm new password</label>
            <input id="confirm" className="input" type="password" required value={confirm}
              onChange={(e) => setConfirm(e.target.value)} autoComplete="new-password" />
          </div>
          {error && (
            <p className="form-error" role="alert">
              {error}{' '}
              {error.includes('expired') && <Link to="/forgot-password">Request a new link</Link>}
            </p>
          )}
          <button type="submit" className="btn" style={{ width: '100%' }} disabled={busy}>
            {busy ? 'Saving…' : 'Update password'}
          </button>
        </form>
      </div>
    </div>
  );
}

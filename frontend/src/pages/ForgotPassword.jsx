import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { post } from '../api.js';
import { Logo } from '../components.jsx';

export default function ForgotPassword() {
  const navigate = useNavigate();
  const [email, setEmail] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(null);

  async function submit(e) {
    e.preventDefault();
    setBusy(true); setError('');
    try {
      setDone(await post('/api/auth/forgot-password', { email }));
    } catch (err) {
      setError(err.message || 'Something went wrong. Try again.');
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
            If an account exists for <strong>{email}</strong>, we sent it a link to reset your
            password. The link expires in an hour.
          </p>
          {done.dev_reset_token && (
            <p className="small muted">
              Dev mode: <button className="btn sm secondary"
                onClick={() => navigate(`/reset-password?token=${done.dev_reset_token}`)}>
                Reset now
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
        <h1 className="center">Forgot your password?</h1>
        <p className="muted center">Enter your account email and we'll send you a reset link.</p>
        <form onSubmit={submit}>
          <div className="field">
            <label htmlFor="email">Email</label>
            <input id="email" className="input" type="email" required value={email}
              onChange={(e) => setEmail(e.target.value)} autoComplete="email" autoFocus />
          </div>
          {error && <p className="form-error" role="alert">{error}</p>}
          <button type="submit" className="btn" style={{ width: '100%' }} disabled={busy}>
            {busy ? 'Sending…' : 'Send reset link'}
          </button>
        </form>
        <p className="muted center mt-2">
          Remembered it? <Link to="/login" className="strong" style={{ color: 'var(--red)' }}>Sign in</Link>
        </p>
      </div>
    </div>
  );
}

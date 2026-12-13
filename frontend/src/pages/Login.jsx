import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useAuth } from '../auth.jsx';
import { Logo } from '../components.jsx';

export default function Login() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  async function submit(e) {
    e.preventDefault();
    setBusy(true); setError('');
    try {
      await login(email, password);
      navigate('/');
    } catch (err) {
      setError(err.message || 'Login failed');
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="auth-wrap">
      <div className="auth-card">
        <div className="center mb-1"><Logo size="lg" withWord={false} /></div>
        <h1 className="center">Welcome back</h1>
        <p className="muted center">Sign in to Recruit — where careers start.</p>
        <form onSubmit={submit}>
          <div className="field">
            <label htmlFor="email">Email</label>
            <input id="email" className="input" type="email" required value={email}
              onChange={(e) => setEmail(e.target.value)} autoComplete="email" />
          </div>
          <div className="field">
            <div className="row between">
              <label htmlFor="password">Password</label>
              <Link to="/forgot-password" className="small" style={{ color: 'var(--red)' }}>
                Forgot password?
              </Link>
            </div>
            <input id="password" className="input" type="password" required value={password}
              onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" />
          </div>
          {error && <p className="form-error" role="alert">{error}</p>}
          <button className="btn" style={{ width: '100%' }} disabled={busy}>
            {busy ? 'Signing in…' : 'Sign in'}
          </button>
        </form>
        <p className="muted center mt-2">
          New to Recruit? <Link to="/signup" className="strong" style={{ color: 'var(--red)' }}>Create an account</Link>
        </p>
        <p className="small muted center">
          Demo logins (password <code>Password123!</code>): alice@example.com (candidate),
          grace@nimbuscloud.io (employer), karen@stanford.edu (school), priya@recruit.app (admin)
        </p>
      </div>
    </div>
  );
}

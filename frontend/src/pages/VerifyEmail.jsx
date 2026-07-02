import { useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { post } from '../api.js';
import { Logo, Spinner } from '../components.jsx';

export default function VerifyEmail() {
  const [params] = useSearchParams();
  const [state, setState] = useState('working');

  useEffect(() => {
    const token = params.get('token');
    if (!token) { setState('missing'); return; }
    post('/api/auth/verify-email', { token })
      .then(() => setState('ok'))
      .catch(() => setState('bad'));
  }, []);

  return (
    <div className="auth-wrap">
      <div className="auth-card center">
        <Logo size="lg" withWord={false} />
        {state === 'working' && <Spinner />}
        {state === 'ok' && (
          <>
            <h1 className="mt-2">Email verified ✅</h1>
            <p className="muted">Your account is active. Sign in to get started.</p>
            <Link to="/login" className="btn">Sign in</Link>
          </>
        )}
        {(state === 'bad' || state === 'missing') && (
          <>
            <h1 className="mt-2">Verification failed</h1>
            <p className="muted">This link is invalid or was already used. Try signing in — if your
              email is already verified, it'll just work.</p>
            <Link to="/login" className="btn ghost">Back to sign in</Link>
          </>
        )}
      </div>
    </div>
  );
}

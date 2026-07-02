import { post } from '../api.js';
import { useAuth } from '../auth.jsx';
import { get } from '../api.js';
import { Logo, Spinner, useFetch, useToast } from '../components.jsx';

export default function Upgrade() {
  const { me } = useAuth();
  const toast = useToast();
  const { data: billing, loading } = useFetch(() => get('/api/billing/status'), []);

  if (loading) return <Spinner />;

  async function upgrade() {
    const res = await post('/api/billing/upgrade');
    toast(res.message);
  }

  const premium = me?.effective_tier === 'premium';

  return (
    <div style={{ maxWidth: 560, margin: '0 auto' }} className="center">
      <Logo size="lg" withWord={false} />
      <h1 className="mt-1">{premium ? 'You have Premium ⭐' : 'Recruit Premium'}</h1>
      <p className="muted">
        {me?.trial_active
          ? `You're enjoying full Premium access on your free trial (ends ${new Date(me.trial_ends_at).toLocaleDateString()}).`
          : premium
            ? 'Thanks for being a Premium member.'
            : 'Unlock everything Recruit has to offer.'}
      </p>

      <div className="card" style={{ textAlign: 'left' }}>
        <h3>{me?.role === 'employer' ? 'Premium for employers' : 'Premium for job seekers'}</h3>
        <ul style={{ paddingLeft: 20, margin: 0 }}>
          {billing?.premium_benefits.map((b) => <li key={b} className="mt-1">✅ {b}</li>)}
        </ul>
        {!premium && billing && me?.role !== 'employer' && (
          <p className="muted small mt-2">
            This month you've used {billing.limits.applications_per_month.used} of your{' '}
            {billing.limits.applications_per_month.limit} free applications and{' '}
            {billing.limits.saved_searches.used} of {billing.limits.saved_searches.limit} saved searches.
          </p>
        )}
        {billing?.companies?.map((c) => (
          <p key={c.id} className="muted small mt-1">
            {c.name}: {c.open_jobs}/{c.open_jobs_limit} free active postings in use
            {c.subscription_status === 'active' && ' · company has Premium'}
          </p>
        ))}
      </div>

      {!premium && (
        <>
          <button className="btn" style={{ fontSize: '1rem', padding: '12px 34px' }} onClick={upgrade}>
            Upgrade to Premium
          </button>
          <p className="muted small mt-1">
            Payments aren't live yet — this button will connect to checkout when billing launches.
          </p>
        </>
      )}
    </div>
  );
}

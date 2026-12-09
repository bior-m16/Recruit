import { useEffect, useRef, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { get, post } from '../api.js';
import { useAuth } from '../auth.jsx';
import { Logo, Spinner, useFetch, useToast } from '../components.jsx';

// Sends the browser to a Stripe-hosted page (Checkout or the billing portal).
async function goTo(path, body, toast, setBusy) {
  setBusy(true);
  try {
    const { url } = await post(path, body);
    window.location.assign(url);
  } catch (e) {
    toast(e.message || 'Something went wrong. Please try again.');
    setBusy(false);
  }
}

export default function Upgrade() {
  const { me, refreshMe } = useAuth();
  const toast = useToast();
  const [params, setParams] = useSearchParams();
  const [busy, setBusy] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const { data: billing, loading, reload } = useFetch(() => get('/api/billing/status'), []);
  const handled = useRef(false);

  // Back from Stripe Checkout: switch the plan right away (the webhook does
  // the same thing, this just avoids waiting on it), then clean the URL.
  useEffect(() => {
    if (handled.current) return;
    const outcome = params.get('checkout');
    if (!outcome) return;
    handled.current = true;
    const sessionId = params.get('session_id');
    setParams({}, { replace: true });
    if (outcome === 'canceled') {
      toast('Checkout canceled. You have not been charged.');
      return;
    }
    if (outcome === 'success' && sessionId) {
      setConfirming(true);
      post('/api/billing/checkout/confirm', { session_id: sessionId })
        .then(() => toast('Payment received. Welcome to Premium! ⭐'))
        .catch(() => toast('Payment received. Your plan will update in a moment.'))
        .finally(async () => {
          await refreshMe();
          reload();
          setConfirming(false);
        });
    }
  }, [params, setParams, toast, refreshMe, reload]);

  if (loading || confirming) return <Spinner />;

  const premium = me?.effective_tier === 'premium';
  const isEmployer = me?.role === 'employer';
  const checkoutAvailable = billing?.checkout_available;
  const paidPersonal = me?.subscription_status === 'active' || me?.subscription_status === 'past_due';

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
      {me?.subscription_status === 'past_due' && (
        <p className="small" style={{ color: 'var(--red)' }}>
          Your last payment didn't go through. Update your card to keep Premium.
        </p>
      )}

      <div className="card" style={{ textAlign: 'left' }}>
        <h3>{isEmployer ? 'Premium for employers' : 'Premium for job seekers'}</h3>
        <ul style={{ paddingLeft: 20, margin: 0 }}>
          {billing?.premium_benefits.map((b) => <li key={b} className="mt-1">✅ {b}</li>)}
        </ul>
        {!premium && billing && !isEmployer && (
          <p className="muted small mt-2">
            This month you've used {billing.limits.applications_per_month.used} of your{' '}
            {billing.limits.applications_per_month.limit} free applications and{' '}
            {billing.limits.saved_searches.used} of {billing.limits.saved_searches.limit} saved searches.
          </p>
        )}
      </div>

      {isEmployer && billing?.companies?.map((c) => {
        const companyPaid = c.subscription_status === 'active' || c.subscription_status === 'past_due';
        const isOwner = c.member_role === 'owner';
        return (
          <div key={c.id} className="card" style={{ textAlign: 'left' }}>
            <h3>{c.name}</h3>
            <p className="muted small">
              {c.subscription_status === 'active'
                ? 'Premium is active for this company.'
                : `${c.open_jobs}/${c.open_jobs_limit} free active postings in use.`}
              {c.subscription_status === 'past_due' && ' The last payment failed; update the card to keep Premium.'}
            </p>
            {!isOwner && !companyPaid && (
              <p className="muted small">Ask a company owner to upgrade.</p>
            )}
            {isOwner && companyPaid && c.has_billing_account && (
              <button className="btn secondary sm" disabled={busy}
                onClick={() => goTo('/api/billing/portal', { company_id: c.id }, toast, setBusy)}>
                Manage billing
              </button>
            )}
            {isOwner && !companyPaid && checkoutAvailable && (
              <button className="btn sm" disabled={busy}
                onClick={() => goTo('/api/billing/checkout', { company_id: c.id }, toast, setBusy)}>
                {busy ? 'Opening checkout…' : `Upgrade ${c.name}`}
              </button>
            )}
          </div>
        );
      })}

      {!isEmployer && paidPersonal && billing?.has_billing_account && (
        <button className="btn secondary" disabled={busy}
          onClick={() => goTo('/api/billing/portal', {}, toast, setBusy)}>
          Manage billing
        </button>
      )}

      {!isEmployer && !paidPersonal && checkoutAvailable && (
        <>
          <button className="btn" style={{ fontSize: '1rem', padding: '12px 34px' }} disabled={busy}
            onClick={() => goTo('/api/billing/checkout', {}, toast, setBusy)}>
            {busy ? 'Opening checkout…' : 'Upgrade to Premium'}
          </button>
          <p className="muted small mt-1">Secure payment by Stripe. Cancel anytime.</p>
        </>
      )}

      {billing && !checkoutAvailable && !premium && (
        <p className="muted small mt-1">
          Payments aren't set up on this server yet. A platform admin can switch your plan to Premium in the meantime.
        </p>
      )}
    </div>
  );
}

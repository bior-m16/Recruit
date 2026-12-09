import { useState } from 'react';
import { del, get, post } from '../api.js';
import { Spinner, useFetch, useToast } from '../components.jsx';

// Interview scheduling: the hiring team offers times, the candidate picks one.
// Times are entered and shown in the viewer's own time zone.

export function formatSlot(slot) {
  const start = new Date(slot.starts_at);
  const end = new Date(start.getTime() + slot.duration_minutes * 60000);
  const day = start.toLocaleDateString(undefined, { weekday: 'short', month: 'short', day: 'numeric' });
  const t = (d) => d.toLocaleTimeString(undefined, { hour: 'numeric', minute: '2-digit' });
  return `${day}, ${t(start)} – ${t(end)}`;
}

function LocationLine({ location }) {
  if (!location) return null;
  const isLink = /^https?:\/\//i.test(location);
  return (
    <span className="muted small">
      📍 {isLink ? <a href={location} target="_blank" rel="noreferrer" style={{ color: 'var(--red)' }}>{location}</a> : location}
    </span>
  );
}

/** Employer side, shown in the applicant drawer once the stage is Interviewing. */
export function InterviewScheduler({ applicationId, status }) {
  const toast = useToast();
  const { data, loading, reload } = useFetch(
    () => get(`/api/applications/${applicationId}/interview-slots`), [applicationId, status]);
  const [times, setTimes] = useState(['']);
  const [duration, setDuration] = useState(30);
  const [location, setLocation] = useState('');
  const [saving, setSaving] = useState(false);

  if (status !== 'interviewing' && !data?.slots?.length) {
    return null;
  }

  async function offer() {
    const chosen = times.filter(Boolean);
    if (!chosen.length) { toast('Add at least one time', 'error'); return; }
    setSaving(true);
    try {
      await post(`/api/applications/${applicationId}/interview-slots`, {
        slots: chosen.map((t) => ({ starts_at: new Date(t).toISOString(), duration_minutes: Number(duration) })),
        location: location || null,
      });
      toast(`Offered ${chosen.length} time${chosen.length > 1 ? 's' : ''} to the candidate`);
      setTimes(['']);
      reload();
    } catch (e) { toast(e.message, 'error'); }
    finally { setSaving(false); }
  }

  async function cancel(slot) {
    const msg = slot.status === 'booked'
      ? 'The candidate booked this time. Cancel it and let them know?'
      : 'Withdraw this time?';
    if (!window.confirm(msg)) return;
    try { await del(`/api/interview-slots/${slot.id}`); reload(); }
    catch (e) { toast(e.message, 'error'); }
  }

  return (
    <>
      <h3>Interview</h3>
      {loading && <Spinner />}
      {!data?.booked && data?.slots?.length > 0 && (
        <p className="form-hint">Waiting for the candidate to pick a time.</p>
      )}
      {data?.slots?.map((s) => (
        <div key={s.id} className="row small" style={{ padding: '4px 0' }}>
          <span style={{ flex: 1 }}>
            {formatSlot(s)} {s.status === 'booked' && <span className="badge green">Booked</span>}
          </span>
          <button className="btn ghost sm" onClick={() => cancel(s)}>
            {s.status === 'booked' ? 'Cancel interview' : 'Withdraw'}
          </button>
        </div>
      ))}

      {status === 'interviewing' && (
        <div className="card tight mt-1" style={{ background: 'var(--gray-100)' }}>
          <span className="strong small">Offer times</span>
          {times.map((t, i) => (
            <div className="row mt-1" key={i}>
              <input className="input" type="datetime-local" value={t} aria-label={`Time option ${i + 1}`}
                onChange={(e) => setTimes(times.map((x, j) => (j === i ? e.target.value : x)))} />
              {times.length > 1 && (
                <button className="btn ghost sm" aria-label="Remove time"
                  onClick={() => setTimes(times.filter((_, j) => j !== i))}>✕</button>
              )}
            </div>
          ))}
          {times.length < 10 && (
            <button className="btn ghost sm mt-1" onClick={() => setTimes([...times, ''])}>+ Add another time</button>
          )}
          <div className="row mt-1">
            <select className="input" style={{ maxWidth: 140 }} value={duration}
              onChange={(e) => setDuration(e.target.value)} aria-label="Length">
              {[15, 30, 45, 60, 90].map((m) => <option key={m} value={m}>{m} minutes</option>)}
            </select>
            <input className="input" placeholder="Video link, phone or address (optional)" value={location}
              onChange={(e) => setLocation(e.target.value)} />
          </div>
          <button className="btn sm mt-1" onClick={offer} disabled={saving}>
            {saving ? 'Sending…' : 'Send times to candidate'}
          </button>
        </div>
      )}
    </>
  );
}

/** Candidate side, shown on My applications for applications in the interview stage. */
export function InterviewPicker({ applicationId }) {
  const toast = useToast();
  const { data, loading, reload } = useFetch(
    () => get(`/api/applications/${applicationId}/interview-slots`), [applicationId]);

  if (loading || !data) return null;
  const open = data.slots.filter((s) => s.status === 'open');

  async function book(slot) {
    try { await post(`/api/interview-slots/${slot.id}/book`); toast('Interview booked'); reload(); }
    catch (e) { toast(e.message, 'error'); }
  }
  async function release(slot) {
    if (!window.confirm('Cancel this interview time? You can pick another one afterwards.')) return;
    try { await post(`/api/interview-slots/${slot.id}/release`); reload(); }
    catch (e) { toast(e.message, 'error'); }
  }

  if (data.booked) {
    return (
      <div className="stack mt-1" style={{ background: 'var(--green-soft)', padding: '8px 10px', borderRadius: 8 }}>
        <span className="small"><span className="strong">📅 Interview booked:</span> {formatSlot(data.booked)}</span>
        <LocationLine location={data.booked.location} />
        <button className="btn ghost sm" style={{ alignSelf: 'flex-start' }} onClick={() => release(data.booked)}>
          Cancel or pick another time
        </button>
      </div>
    );
  }
  if (!open.length) {
    return <span className="muted small mt-1">The hiring team will send interview times soon.</span>;
  }
  return (
    <div className="stack mt-1">
      <span className="small strong">Pick an interview time</span>
      <LocationLine location={open[0].location} />
      <div className="btn-row">
        {open.map((s) => (
          <button key={s.id} className="btn secondary sm" onClick={() => book(s)}>{formatSlot(s)}</button>
        ))}
      </div>
    </div>
  );
}

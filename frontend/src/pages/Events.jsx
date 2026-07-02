import { useState } from 'react';
import { Link } from 'react-router-dom';
import { get, post } from '../api.js';
import { useAuth } from '../auth.jsx';
import { Avatar, Empty, Modal, Spinner, useFetch, useToast } from '../components.jsx';

function CreateEventModal({ me, schools, onClose, onCreated }) {
  const toast = useToast();
  const [form, setForm] = useState({ event_type: 'virtual' });
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value });

  async function save() {
    try {
      await post('/api/events', {
        title: form.title, description: form.description, event_type: form.event_type,
        start_time: form.start_time, end_time: form.end_time || null,
        location_or_link: form.location_or_link,
        company_id: form.host?.startsWith('c:') ? form.host.slice(2) : null,
        school_id: form.host?.startsWith('s:') ? form.host.slice(2) : null,
      });
      toast('Event created');
      onCreated();
    } catch (e) { toast(e.message, 'error'); }
  }

  const hosts = [
    ...(me.companies || []).map((c) => ({ key: `c:${c.id}`, label: c.name })),
    ...(schools || []).map((s) => ({ key: `s:${s.id}`, label: s.name })),
  ];

  return (
    <Modal title="Host an event" onClose={onClose}>
      <div className="field"><label>Hosted by *</label>
        <select className="input" value={form.host || ''} onChange={set('host')}>
          <option value="">Select host…</option>
          {hosts.map((h) => <option key={h.key} value={h.key}>{h.label}</option>)}
        </select>
      </div>
      <div className="field"><label>Title *</label><input className="input" value={form.title || ''} onChange={set('title')} /></div>
      <div className="field"><label>Description</label><textarea className="input" rows={3} value={form.description || ''} onChange={set('description')} /></div>
      <div className="field"><label>Type</label>
        <select className="input" value={form.event_type} onChange={set('event_type')}>
          <option value="virtual">Virtual</option>
          <option value="in_person">In person</option>
        </select>
      </div>
      <div className="row">
        <div className="field" style={{ flex: 1 }}><label>Starts *</label>
          <input type="datetime-local" className="input" value={form.start_time || ''} onChange={set('start_time')} /></div>
        <div className="field" style={{ flex: 1 }}><label>Ends</label>
          <input type="datetime-local" className="input" value={form.end_time || ''} onChange={set('end_time')} /></div>
      </div>
      <div className="field">
        <label>{form.event_type === 'virtual' ? 'Meeting link' : 'Location'}</label>
        <input className="input" value={form.location_or_link || ''} onChange={set('location_or_link')} />
      </div>
      <div className="btn-row"><button className="btn" onClick={save}>Create event</button></div>
    </Modal>
  );
}

function Calendar({ events, month, setMonth }) {
  const [y, m] = month.split('-').map(Number);
  const first = new Date(y, m - 1, 1);
  const startDow = first.getDay();
  const daysInMonth = new Date(y, m, 0).getDate();
  const cells = [];
  for (let i = 0; i < startDow; i += 1) cells.push(null);
  for (let d = 1; d <= daysInMonth; d += 1) cells.push(d);

  const byDay = {};
  (events || []).forEach((e) => {
    const day = new Date(e.start_time);
    if (day.getFullYear() === y && day.getMonth() === m - 1) {
      (byDay[day.getDate()] = byDay[day.getDate()] || []).push(e);
    }
  });

  function shift(delta) {
    const next = new Date(y, m - 1 + delta, 1);
    setMonth(`${next.getFullYear()}-${String(next.getMonth() + 1).padStart(2, '0')}`);
  }

  return (
    <div className="card">
      <div className="row between mb-1">
        <button className="btn ghost sm" onClick={() => shift(-1)} aria-label="Previous month">←</button>
        <h3>{first.toLocaleDateString([], { month: 'long', year: 'numeric' })}</h3>
        <button className="btn ghost sm" onClick={() => shift(1)} aria-label="Next month">→</button>
      </div>
      <div className="cal-grid" role="grid">
        {['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'].map((d) => (
          <div key={d} className="muted small center">{d}</div>
        ))}
        {cells.map((d, i) => (
          <div key={i} className={`cal-cell ${d ? '' : 'other'}`}>
            {d && <span className="strong">{d}</span>}
            {d && byDay[d]?.map((e) => (
              <Link key={e.id} to={`/events/${e.id}`} className="cal-event" title={e.title}>{e.title}</Link>
            ))}
          </div>
        ))}
      </div>
    </div>
  );
}

export default function Events() {
  const { me } = useAuth();
  const toast = useToast();
  const now = new Date();
  const [view, setView] = useState('list');
  const [month, setMonth] = useState(`${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}`);
  const [creating, setCreating] = useState(false);

  const { data: events, loading, reload } = useFetch(
    () => get(view === 'calendar' ? `/api/events?month=${month}` : '/api/events'),
    [view, month],
  );
  const canHost = me?.role === 'employer' || me?.role === 'school_admin' || me?.role === 'platform_admin';

  async function rsvp(e, status) {
    try { await post(`/api/events/${e.id}/rsvp?status=${status}`); reload(); }
    catch (err) { toast(err.message, 'error'); }
  }

  return (
    <div style={{ maxWidth: 860, margin: '0 auto' }}>
      <div className="row between mb-1">
        <h1>Events & career fairs</h1>
        <div className="btn-row">
          <button className={`btn sm ${view === 'list' ? 'secondary' : 'ghost'}`} onClick={() => setView('list')}>List</button>
          <button className={`btn sm ${view === 'calendar' ? 'secondary' : 'ghost'}`} onClick={() => setView('calendar')}>Calendar</button>
          {canHost && <button className="btn sm" onClick={() => setCreating(true)}>+ Host event</button>}
        </div>
      </div>

      {loading && <Spinner />}
      {view === 'calendar' && <Calendar events={events} month={month} setMonth={setMonth} />}
      {view === 'list' && events?.length === 0 && <Empty icon="📅">No upcoming events.</Empty>}
      {view === 'list' && events?.map((e) => (
        <div key={e.id} className="card tight row start">
          <Avatar name={e.company_name || e.school_name} src={e.company_logo || e.school_logo} square />
          <div className="stack" style={{ flex: 1 }}>
            <Link to={`/events/${e.id}`} className="strong">{e.title}</Link>
            <span className="muted small">
              {e.company_name || e.school_name} · {new Date(e.start_time).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' })}
            </span>
            <div className="pill-row">
              <span className="badge">{e.event_type === 'virtual' ? '🖥 Virtual' : '📍 In person'}</span>
              <span className="badge green">{e.going_count} going</span>
              {e.my_rsvp && <span className="badge blue">You: {e.my_rsvp.replace('_', ' ')}</span>}
            </div>
          </div>
          <div className="stack">
            <button className="btn secondary sm" onClick={() => rsvp(e, 'going')}>Going</button>
            <button className="btn ghost sm" onClick={() => rsvp(e, 'interested')}>Interested</button>
          </div>
        </div>
      ))}

      {creating && (
        <CreateEventModal me={me} schools={me?.schools} onClose={() => setCreating(false)}
          onCreated={() => { setCreating(false); reload(); }} />
      )}
    </div>
  );
}

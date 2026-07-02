import { Link, useNavigate, useParams } from 'react-router-dom';
import { get, post } from '../api.js';
import { Avatar, Spinner, useFetch, useToast } from '../components.jsx';

export default function EventDetail() {
  const { id } = useParams();
  const navigate = useNavigate();
  const toast = useToast();
  const { data: e, loading, reload } = useFetch(() => get(`/api/events/${id}`), [id]);

  if (loading) return <Spinner />;
  if (!e) return <p className="empty">Event not found.</p>;

  async function rsvp(status) {
    try { await post(`/api/events/${id}/rsvp?status=${status}`); reload(); }
    catch (err) { toast(err.message, 'error'); }
  }

  const hostLink = e.company_id ? `/companies/${e.company_id}` : null;

  return (
    <div style={{ maxWidth: 700, margin: '0 auto' }}>
      <button className="btn ghost sm mb-1" onClick={() => navigate(-1)}>← Back</button>
      <div className="card">
        <div className="row start">
          <Avatar name={e.company_name || e.school_name} src={e.company_logo || e.school_logo} size="lg" square />
          <div className="stack" style={{ flex: 1 }}>
            <h1 style={{ margin: 0 }}>{e.title}</h1>
            <span className="muted">
              Hosted by {hostLink
                ? <Link to={hostLink} className="strong" style={{ color: 'var(--red)' }}>{e.company_name}</Link>
                : <strong>{e.school_name}</strong>}
            </span>
            <div className="pill-row mt-1">
              <span className="badge">{e.event_type === 'virtual' ? '🖥 Virtual' : '📍 In person'}</span>
              <span className="badge blue">
                {new Date(e.start_time).toLocaleString([], { dateStyle: 'full', timeStyle: 'short' })}
              </span>
              <span className="badge green">{e.going_count} going · {e.interested_count} interested</span>
            </div>
          </div>
        </div>
        {e.location_or_link && (
          <p className="mt-1">
            {e.event_type === 'virtual'
              ? <>Join link: <a href={e.location_or_link} target="_blank" rel="noreferrer" style={{ color: 'var(--red)' }}>{e.location_or_link}</a></>
              : <>📍 {e.location_or_link}</>}
          </p>
        )}
        {e.description && <p style={{ whiteSpace: 'pre-wrap' }}>{e.description}</p>}
        <div className="btn-row mt-1">
          <button className={`btn ${e.my_rsvp === 'going' ? '' : 'secondary'}`} onClick={() => rsvp('going')}>
            {e.my_rsvp === 'going' ? '✓ Going' : 'RSVP: Going'}
          </button>
          <button className="btn ghost" onClick={() => rsvp('interested')}>
            {e.my_rsvp === 'interested' ? '✓ Interested' : 'Interested'}
          </button>
          {e.my_rsvp && e.my_rsvp !== 'not_going' && (
            <button className="btn ghost" onClick={() => rsvp('not_going')}>Can't make it</button>
          )}
        </div>

        {e.attending_companies?.length > 0 && (
          <>
            <hr className="divider" />
            <h3>Attending employers</h3>
            <div className="pill-row">
              {e.attending_companies.map((c) => (
                <Link key={c.id} to={`/companies/${c.id}`} className="badge" style={{ padding: '6px 12px' }}>
                  <Avatar name={c.name} src={c.logo_url} size="sm" square /> {c.name}
                </Link>
              ))}
            </div>
          </>
        )}

        {e.attendees?.length > 0 && (
          <>
            <hr className="divider" />
            <h3>Who's coming ({e.attendees.length})</h3>
            {e.attendees.slice(0, 12).map((a) => (
              <Link key={a.id} to={`/profile/${a.id}`} className="row mt-1">
                <Avatar name={a.full_name} src={a.avatar_url} size="sm" />
                <span className="stack">
                  <span className="strong small">{a.full_name}</span>
                  <span className="muted small">{a.headline || a.role} · {a.rsvp_status}</span>
                </span>
              </Link>
            ))}
          </>
        )}
      </div>
    </div>
  );
}

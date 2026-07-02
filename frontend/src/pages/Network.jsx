import { useState } from 'react';
import { Link } from 'react-router-dom';
import { del, get, post } from '../api.js';
import { Avatar, Empty, Spinner, useFetch, useToast } from '../components.jsx';

function PersonRow({ p, children }) {
  return (
    <div className="card tight row">
      <Link to={`/profile/${p.profile_id}`}><Avatar name={p.full_name} src={p.avatar_url} /></Link>
      <div className="stack" style={{ flex: 1 }}>
        <Link to={`/profile/${p.profile_id}`} className="strong">{p.full_name}</Link>
        <span className="muted small clamp-2">{p.headline || p.role}</span>
      </div>
      <div className="btn-row">{children}</div>
    </div>
  );
}

export default function Network() {
  const toast = useToast();
  const [tab, setTab] = useState('connections');
  const { data, loading, reload } = useFetch(() => get('/api/connections'), []);
  const { data: suggestions, reload: reloadSuggestions } = useFetch(() => get('/api/connections/suggestions'), []);
  const { data: blocked, reload: reloadBlocked } = useFetch(() => get('/api/connections/blocked'), []);

  if (loading) return <Spinner />;

  async function respond(id, accept) {
    await post(`/api/connections/${id}/respond?accept=${accept}`);
    reload();
  }

  return (
    <div style={{ maxWidth: 720, margin: '0 auto' }}>
      <h1>My network</h1>
      <div className="tabs" role="tablist">
        <button className={`tab ${tab === 'connections' ? 'active' : ''}`} onClick={() => setTab('connections')}>
          Connections ({data?.accepted.length ?? 0})
        </button>
        <button className={`tab ${tab === 'requests' ? 'active' : ''}`} onClick={() => setTab('requests')}>
          Requests {data?.incoming.length > 0 && <span className="nav-badge" style={{ position: 'static' }}>{data.incoming.length}</span>}
        </button>
        <button className={`tab ${tab === 'suggestions' ? 'active' : ''}`} onClick={() => setTab('suggestions')}>Suggestions</button>
        <button className={`tab ${tab === 'blocked' ? 'active' : ''}`} onClick={() => setTab('blocked')}>Blocked</button>
      </div>

      {tab === 'connections' && (
        <>
          {data.accepted.length === 0 && <Empty icon="👥">No connections yet — check the Suggestions tab.</Empty>}
          {data.accepted.map((p) => (
            <PersonRow key={p.id} p={p}>
              <button className="btn ghost sm" onClick={async () => {
                if (window.confirm(`Remove ${p.full_name} from your connections?`)) {
                  await del(`/api/connections/${p.id}`); reload();
                }
              }}>Remove</button>
            </PersonRow>
          ))}
        </>
      )}

      {tab === 'requests' && (
        <>
          <h3>Incoming</h3>
          {data.incoming.length === 0 && <p className="muted">No pending requests.</p>}
          {data.incoming.map((p) => (
            <PersonRow key={p.id} p={p}>
              <button className="btn sm" onClick={() => respond(p.id, true)}>Accept</button>
              <button className="btn ghost sm" onClick={() => respond(p.id, false)}>Decline</button>
            </PersonRow>
          ))}
          <h3 className="mt-2">Sent</h3>
          {data.outgoing.length === 0 && <p className="muted">No outgoing requests.</p>}
          {data.outgoing.map((p) => (
            <PersonRow key={p.id} p={p}><span className="badge amber">Pending</span></PersonRow>
          ))}
        </>
      )}

      {tab === 'suggestions' && (
        <>
          {!suggestions?.length && <Empty icon="✨">No suggestions right now.</Empty>}
          {suggestions?.map((p) => (
            <PersonRow key={p.profile_id} p={p}>
              {p.same_school && <span className="badge blue">Same school</span>}
              {p.mutual_count > 0 && <span className="badge">{p.mutual_count} mutual</span>}
              <button className="btn secondary sm" onClick={async () => {
                try {
                  await post('/api/connections', { addressee_id: p.profile_id });
                  toast('Request sent'); reloadSuggestions(); reload();
                } catch (e) { toast(e.message, 'error'); }
              }}>Connect</button>
            </PersonRow>
          ))}
        </>
      )}

      {tab === 'blocked' && (
        <>
          {!blocked?.length && <Empty icon="🚫">You haven't blocked anyone.</Empty>}
          {blocked?.map((b) => (
            <PersonRow key={b.profile_id} p={{ ...b, headline: 'Blocked' }}>
              <button className="btn ghost sm" onClick={async () => {
                await del(`/api/connections/block/${b.profile_id}`); reloadBlocked();
              }}>Unblock</button>
            </PersonRow>
          ))}
        </>
      )}
    </div>
  );
}

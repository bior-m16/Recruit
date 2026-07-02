import { useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { del, get, post } from '../api.js';
import { Avatar, Empty, JobCard, Spinner, useFetch, useToast } from '../components.jsx';
import { PostCard } from './Feed.jsx';

export default function CompanyPage() {
  const { id } = useParams();
  const toast = useToast();
  const [tab, setTab] = useState('about');
  const { data: c, loading, reload } = useFetch(() => get(`/api/companies/${id}`), [id]);
  const { data: posts } = useFetch(() => get(`/api/posts/company/${id}`), [id]);

  if (loading) return <Spinner />;
  if (!c) return <p className="empty">Company not found.</p>;

  async function toggleFollow() {
    try {
      if (c.following) await del(`/api/companies/${id}/follow`);
      else await post(`/api/companies/${id}/follow`);
      reload();
    } catch (e) { toast(e.message, 'error'); }
  }

  return (
    <div style={{ maxWidth: 820, margin: '0 auto' }}>
      <div className="card">
        <div className="row start">
          <Avatar name={c.name} src={c.logo_url} size="lg" square />
          <div className="stack" style={{ flex: 1 }}>
            <div className="row" style={{ gap: 8 }}>
              <h1 style={{ margin: 0 }}>{c.name}</h1>
              {c.verification_status === 'verified'
                ? <span className="badge green">✓ Verified employer</span>
                : <span className="badge amber">Unverified</span>}
            </div>
            <span className="muted">
              {[c.industry, c.size && `${c.size} employees`].filter(Boolean).join(' · ')}
            </span>
            <span className="muted small">
              {c.follower_count} follower{c.follower_count === 1 ? '' : 's'} · {c.open_jobs.length} open job{c.open_jobs.length === 1 ? '' : 's'}
              {c.website && <> · <a href={c.website} target="_blank" rel="noreferrer" style={{ color: 'var(--red)' }}>{c.website}</a></>}
            </span>
          </div>
          <div className="stack">
            <button className={`btn sm ${c.following ? 'ghost' : ''}`} onClick={toggleFollow}>
              {c.following ? '✓ Following' : '+ Follow'}
            </button>
            {c.my_role && <Link to="/employer" className="btn secondary sm">Manage</Link>}
          </div>
        </div>
      </div>

      <div className="tabs" role="tablist">
        {['about', 'jobs', 'people', 'posts'].map((t) => (
          <button key={t} className={`tab ${tab === t ? 'active' : ''}`} onClick={() => setTab(t)} role="tab">
            {t === 'jobs' ? `Jobs (${c.open_jobs.length})` : t[0].toUpperCase() + t.slice(1)}
          </button>
        ))}
      </div>

      {tab === 'about' && (
        <div className="card">
          <h3>About {c.name}</h3>
          <p style={{ whiteSpace: 'pre-wrap' }}>{c.description || 'No description yet.'}</p>
        </div>
      )}

      {tab === 'jobs' && (
        <>
          {c.open_jobs.length === 0 && <Empty icon="💼">No open roles right now — follow to hear when that changes.</Empty>}
          {c.open_jobs.map((j) => (
            <JobCard key={j.id} job={{ ...j, company_id: c.id, company_name: c.name, logo_url: c.logo_url, verification_status: c.verification_status }} />
          ))}
        </>
      )}

      {tab === 'people' && (
        <div className="card">
          {c.members.map((m) => (
            <Link key={m.id} to={`/profile/${m.id}`} className="row mt-1">
              <Avatar name={m.full_name} src={m.avatar_url} />
              <div className="stack">
                <span className="strong">{m.full_name}</span>
                <span className="muted small">{m.headline || m.member_role}</span>
              </div>
              <span className="badge" style={{ marginLeft: 'auto' }}>{m.member_role}</span>
            </Link>
          ))}
        </div>
      )}

      {tab === 'posts' && (
        <>
          {!posts?.length && <Empty icon="📰">No posts from this company yet.</Empty>}
          {posts?.map((p) => <PostCard key={p.id} post={p} />)}
        </>
      )}
    </div>
  );
}

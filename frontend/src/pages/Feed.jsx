import { Flag, Heart, Lock, MessageCircle, Share2 } from 'lucide-react';
import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { del, get, post } from '../api.js';
import { useAuth } from '../auth.jsx';
import { Avatar, Empty, JobCard, Spinner, timeAgo, useFetch, useToast } from '../components.jsx';

export function PostCard({ post: p, onChanged, detail = false }) {
  const { me } = useAuth();
  const toast = useToast();
  const navigate = useNavigate();
  const [liked, setLiked] = useState(p.liked_by_me);
  const [likes, setLikes] = useState(p.like_count);

  async function toggleLike() {
    try {
      if (liked) { await del(`/api/posts/${p.id}/like`); setLikes((n) => n - 1); }
      else { await post(`/api/posts/${p.id}/like`); setLikes((n) => n + 1); }
      setLiked(!liked);
    } catch { /* noop */ }
  }

  async function share() {
    const url = `${window.location.origin}/posts/${p.id}`;
    try { await navigator.clipboard.writeText(url); toast('Post link copied — share it anywhere'); }
    catch { toast(url); }
  }

  async function report() {
    const reason = window.prompt('Why are you reporting this post? (spam, harassment, scam…)');
    if (!reason) return;
    try { await post('/api/reports', { target_type: 'post', target_id: p.id, reason }); toast('Reported. Our team will review it.'); }
    catch (e) { toast(e.message, 'error'); }
  }

  const authorLink = p.company_id ? `/companies/${p.company_id}` : `/profile/${p.author_id}`;
  const displayName = p.company_id ? p.company_name : p.author_name;

  return (
    <article className="card">
      <div className="row start">
        <Link to={authorLink}>
          <Avatar name={displayName} src={p.company_id ? p.company_logo : p.author_avatar} square={!!p.company_id} />
        </Link>
        <div className="stack" style={{ flex: 1 }}>
          <Link to={authorLink} className="strong">{displayName}</Link>
          <span className="muted small">
            {p.company_id ? `via ${p.author_name} · ` : (p.author_headline ? `${p.author_headline} · ` : '')}
            {timeAgo(p.created_at)}
            {p.visibility === 'connections' && <> · <Lock size={11} aria-hidden="true" style={{ display: 'inline', verticalAlign: '-1px' }} /> connections</>}
          </span>
        </div>
        {p.visibility_status === 'limited_reach' && me?.id === p.author_id && (
          <span className="badge amber" title="Visible to you; pending review">Limited</span>
        )}
      </div>
      <p className="mt-1" style={{ whiteSpace: 'pre-wrap' }}>{p.content}</p>
      <div className="row between">
        <div className="btn-row">
          <button className="btn ghost sm" onClick={toggleLike} aria-pressed={liked}>
            <Heart size={15} aria-hidden="true" fill={liked ? 'currentColor' : 'none'} style={liked ? { color: 'var(--color-primary)' } : undefined} />
            {likes}<span className="sr-only"> likes</span>
          </button>
          <button className="btn ghost sm" onClick={() => navigate(`/posts/${p.id}`)}>
            <MessageCircle size={15} aria-hidden="true" />
            {p.comment_count}<span className="sr-only"> comments</span>
          </button>
          <button className="btn ghost sm" onClick={share}><Share2 size={15} aria-hidden="true" />Share</button>
        </div>
        <div className="btn-row">
          {me?.id === p.author_id && (
            <button className="btn ghost sm" onClick={async () => {
              if (window.confirm('Delete this post?')) { await del(`/api/posts/${p.id}`); onChanged?.(); }
            }}>Delete</button>
          )}
          {me?.id !== p.author_id && <button className="btn ghost sm icon-only" onClick={report} aria-label="Report post" title="Report post"><Flag size={14} aria-hidden="true" /></button>}
        </div>
      </div>
      {detail && p.comments && (
        <>
          <hr className="divider" />
          {p.comments.map((c) => (
            <div key={c.id} className="row start mt-1">
              <Avatar name={c.author_name} src={c.author_avatar} size="sm" />
              <div className="stack" style={{ background: 'var(--gray-100)', borderRadius: 10, padding: '6px 12px', flex: 1 }}>
                <span><Link to={`/profile/${c.author_id}`} className="strong small">{c.author_name}</Link>
                  <span className="muted small"> · {timeAgo(c.created_at)}</span></span>
                <span>{c.content}</span>
              </div>
            </div>
          ))}
        </>
      )}
    </article>
  );
}

function Composer({ onPosted, companies }) {
  const { me } = useAuth();
  const toast = useToast();
  const [content, setContent] = useState('');
  const [visibility, setVisibility] = useState('public');
  const [asCompany, setAsCompany] = useState('');
  const [busy, setBusy] = useState(false);

  async function submit() {
    if (!content.trim()) return;
    setBusy(true);
    try {
      await post('/api/posts', {
        content, visibility, company_id: asCompany || null,
      });
      setContent('');
      toast('Posted!');
      onPosted();
    } catch (e) {
      toast(e.message, 'error');
    } finally { setBusy(false); }
  }

  return (
    <div className="card feed-composer">
      <div className="row start">
        <Avatar name={me?.full_name} src={me?.avatar_url} />
        <textarea className="input" rows={2} style={{ flex: 1 }}
          placeholder="Share an update, milestone, or opportunity…"
          value={content} onChange={(e) => setContent(e.target.value)}
          aria-label="Write a post" />
      </div>
      <div className="row between mt-1">
        <div className="btn-row">
          <select className="input" style={{ width: 'auto', padding: '4px 8px' }} value={visibility}
            onChange={(e) => setVisibility(e.target.value)} aria-label="Post visibility">
            <option value="public">🌐 Public</option>
            <option value="connections">👥 Connections</option>
          </select>
          {companies?.length > 0 && (
            <select className="input" style={{ width: 'auto', padding: '4px 8px' }} value={asCompany}
              onChange={(e) => setAsCompany(e.target.value)} aria-label="Post as">
              <option value="">Post as myself</option>
              {companies.map((c) => <option key={c.id} value={c.id}>As {c.name}</option>)}
            </select>
          )}
        </div>
        <button className="btn sm" onClick={submit} disabled={busy || !content.trim()}>Post</button>
      </div>
    </div>
  );
}

function RecommendationsWidget() {
  const { me } = useAuth();
  const { data } = useFetch(
    () => (me?.role === 'candidate' ? get('/api/recommendations?limit=3') : Promise.resolve(null)),
    [me?.id],
  );
  if (!data?.jobs?.length) return null;
  return (
    <div className="card tight">
      <div className="card-title">
        <h3>✨ Matched for you</h3>
        <Link to="/jobs" className="small strong" style={{ color: 'var(--red)' }}>See all</Link>
      </div>
      {data.jobs.map((j) => (
        <Link key={j.id} to={`/jobs/${j.id}`} className="row mt-1">
          <Avatar name={j.company_name} src={j.logo_url} size="sm" square />
          <div className="stack">
            <span className="strong small">{j.title}</span>
            <span className="muted small">{j.company_name} · {Math.round(j.score * 100)}% match</span>
          </div>
        </Link>
      ))}
    </div>
  );
}

function SuggestionsWidget() {
  const toast = useToast();
  const { data, reload } = useFetch(() => get('/api/connections/suggestions'), []);
  if (!data?.length) return null;
  return (
    <div className="card tight">
      <h3>People you may know</h3>
      {data.slice(0, 4).map((p) => (
        <div key={p.profile_id} className="row mt-1">
          <Link to={`/profile/${p.profile_id}`}><Avatar name={p.full_name} src={p.avatar_url} size="sm" /></Link>
          <div className="stack" style={{ flex: 1 }}>
            <Link to={`/profile/${p.profile_id}`} className="strong small">{p.full_name}</Link>
            <span className="muted small clamp-2">{p.headline || p.role}</span>
          </div>
          <button className="btn secondary sm" onClick={async () => {
            try { await post('/api/connections', { addressee_id: p.profile_id }); toast('Request sent'); reload(); }
            catch (e) { toast(e.message, 'error'); }
          }}>Connect</button>
        </div>
      ))}
    </div>
  );
}

export default function Feed() {
  const { me } = useAuth();
  const { data: posts, loading, reload } = useFetch(() => get('/api/posts/feed'), []);

  return (
    <div className="grid-main">
      <div>
        <Composer onPosted={reload} companies={me?.companies} />
        {loading && <Spinner />}
        {posts?.length === 0 && (
          <Empty icon="📰">Your feed is quiet. Connect with people and follow companies to fill it up.</Empty>
        )}
        {posts?.map((p) => <PostCard key={p.id} post={p} onChanged={reload} />)}
      </div>
      <aside className="sidebar-desktop">
        <RecommendationsWidget />
        <SuggestionsWidget />
      </aside>
    </div>
  );
}

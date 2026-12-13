import { useNavigate } from 'react-router-dom';
import { get, post } from '../api.js';
import { Empty, Spinner, timeAgo, useFetch } from '../components.jsx';
import { useWs } from '../ws.jsx';

const RENDERERS = {
  message_received: (p) => [`💬 New message from ${p.from_name}`, p.preview, '/messages'],
  application_status_changed: (p) => [`📄 ${p.job_title}: status changed to ${String(p.status || '').replace('_', ' ')}`, null, '/applications'],
  new_application: (p) => [`🎯 ${p.candidate_name || 'Someone'} applied to ${p.job_title}`, null, '/employer'],
  connection_request: (p) => [`👥 ${p.from_name} wants to connect`, null, '/network'],
  connection_accepted: (p) => [`🤝 ${p.by_name} accepted your connection request`, null, '/network'],
  job_digest: (p) => [
    `✨ ${p.jobs?.length || 0} new job matches for you (${p.cadence === 'realtime' ? 'real-time' : 'weekly digest'})`,
    p.jobs?.map((j) => `${j.title} at ${j.company}`).join(' · '), '/jobs'],
  saved_search_alert: (p) => [`🔔 New jobs for “${p.name}”`, p.jobs?.map((j) => j.title).join(' · '), '/jobs'],
  company_verification: (p) => [
    p.approved ? `✅ ${p.company_name} is now verified` : `ℹ️ ${p.company_name} verification needs more info`,
    null, '/employer'],
  moderation_decision: (p) => ['🛡️ ' + (p.message || 'A moderation decision was made about your content'), null, null],
  post_comment: (p) => [`💬 ${p.commenter} commented on your post`, null, p.post_id ? `/posts/${p.post_id}` : null],
  event_reminder: (p) => [
    `📅 Reminder: ${p.title}`,
    p.minutes_until_start ? `Starts in about ${p.minutes_until_start} min` : null,
    p.event_id ? `/events/${p.event_id}` : '/events'],
  interview_slots_offered: (p) => [`🗓️ ${p.company_name || 'A company'} offered interview times for ${p.job_title}`, 'Pick the one that suits you', '/applications'],
  interview_booked: (p) => [`✅ ${p.candidate_name} booked an interview for ${p.job_title}`,
    p.starts_at ? new Date(p.starts_at).toLocaleString() : null, '/employer'],
  interview_cancelled: (p) => [
    p.by === 'candidate' ? `↩️ ${p.candidate_name} cancelled their interview for ${p.job_title}` : `⚠️ Your interview for ${p.job_title} was cancelled`,
    p.by === 'candidate' ? 'The time is open again' : 'Check for other times', p.by === 'candidate' ? '/employer' : '/applications'],
};

export default function Notifications() {
  const navigate = useNavigate();
  const ws = useWs();
  const { data, loading, reload } = useFetch(() => get('/api/notifications?limit=50'), []);

  if (loading) return <Spinner />;

  async function open(n) {
    await post(`/api/notifications/${n.id}/read`).catch(() => {});
    const [, , link] = (RENDERERS[n.type] || (() => [n.type, null, null]))(n.payload || {});
    ws.setUnread((u) => ({ ...u, notifications: 0 }));
    if (link) navigate(link);
    else reload();
  }

  return (
    <div style={{ maxWidth: 640, margin: '0 auto' }}>
      <div className="row between mb-1">
        <h1>Notifications</h1>
        {data.unread_count > 0 && (
          <button className="btn ghost sm" onClick={async () => {
            await post('/api/notifications/read-all');
            ws.setUnread((u) => ({ ...u, notifications: 0 }));
            reload();
          }}>Mark all read</button>
        )}
      </div>
      {data.notifications.length === 0 && <Empty icon="🔔">You're all caught up.</Empty>}
      {data.notifications.map((n) => {
        const [title, subtitle] = (RENDERERS[n.type] || (() => [n.type.replaceAll('_', ' '), null]))(n.payload || {});
        return (
          <button key={n.id} className="card tight row" style={{ width: '100%', cursor: 'pointer', textAlign: 'left', opacity: n.read_at ? 0.65 : 1 }}
            onClick={() => open(n)}>
            <div className="stack" style={{ flex: 1 }}>
              <span className={n.read_at ? '' : 'strong'}>{title}</span>
              {subtitle && <span className="muted small clamp-2">{subtitle}</span>}
              <span className="muted small">{timeAgo(n.created_at)}</span>
            </div>
            {!n.read_at && <span className="nav-badge" style={{ position: 'static' }} aria-label="Unread">●</span>}
          </button>
        );
      })}
    </div>
  );
}

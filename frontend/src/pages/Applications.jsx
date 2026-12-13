import { Link } from 'react-router-dom';
import { get, post } from '../api.js';
import { Avatar, Empty, Spinner, timeAgo, useFetch, useToast } from '../components.jsx';
import { InterviewPicker } from './Interviews.jsx';

const STATUS_META = {
  applied: ['Applied', 'blue'],
  under_review: ['Under review', 'amber'],
  interviewing: ['Interviewing', 'amber'],
  offer: ['Offer 🎉', 'green'],
  rejected: ['Not selected', ''],
  withdrawn: ['Withdrawn', ''],
};

export default function Applications() {
  const toast = useToast();
  const { data: apps, loading, reload } = useFetch(() => get('/api/applications/mine'), []);

  if (loading) return <Spinner />;

  async function withdraw(app) {
    if (!window.confirm(`Withdraw your application for ${app.title}?`)) return;
    try { await post(`/api/applications/${app.id}/withdraw`); reload(); }
    catch (e) { toast(e.message, 'error'); }
  }

  return (
    <div style={{ maxWidth: 760, margin: '0 auto' }}>
      <h1>My applications</h1>
      {apps?.length === 0 && (
        <Empty icon="📄">
          Nothing yet. <Link to="/jobs" className="strong" style={{ color: 'var(--red)' }}>Find your first role →</Link>
        </Empty>
      )}
      {apps?.map((a) => {
        const [label, color] = STATUS_META[a.status] || [a.status, ''];
        return (
          <div className="card tight row start" key={a.id}>
            <Avatar name={a.company_name} src={a.logo_url} square />
            <div className="stack" style={{ flex: 1 }}>
              <Link to={`/jobs/${a.job_id}`} className="strong">{a.title}</Link>
              <span className="muted small">
                {a.company_name} · applied {timeAgo(a.applied_at)}
                {a.status_updated_at !== a.applied_at && ` · updated ${timeAgo(a.status_updated_at)}`}
              </span>
              {a.job_status !== 'open' && <span className="muted small">Posting is now {a.job_status}</span>}
              {a.status === 'interviewing' && <InterviewPicker applicationId={a.id} />}
            </div>
            <div className="stack" style={{ alignItems: 'flex-end' }}>
              <span className={`badge ${color}`}>{label}</span>
              {!['withdrawn', 'rejected'].includes(a.status) && (
                <button className="btn ghost sm" onClick={() => withdraw(a)}>Withdraw</button>
              )}
            </div>
          </div>
        );
      })}
    </div>
  );
}

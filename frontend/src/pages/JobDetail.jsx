import { useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { del, get, post } from '../api.js';
import { useAuth } from '../auth.jsx';
import {
  Avatar, EMPLOYMENT_LABELS, Modal, Spinner, UnverifiedFlag, payRange, timeAgo,
  useFetch, useToast,
} from '../components.jsx';

function ApplyModal({ job, onClose, onApplied }) {
  const toast = useToast();
  const { me } = useAuth();
  const [coverNote, setCoverNote] = useState('');
  const [answers, setAnswers] = useState({});
  const [busy, setBusy] = useState(false);
  const hasResume = !!me?.candidate?.resume_url;

  async function submit() {
    setBusy(true);
    try {
      await post('/api/applications', { job_id: job.id, cover_note: coverNote || null, answers });
      toast('Application submitted 🎉');
      onApplied();
    } catch (e) {
      if (e.status !== 402) toast(e.message, 'error');
      onClose();
    } finally { setBusy(false); }
  }

  return (
    <Modal title={`Apply — ${job.title}`} onClose={onClose}>
      <p className="muted small">
        {hasResume
          ? '✅ Your stored resume will be attached (one-click apply).'
          : '⚠️ No resume on file — you can still apply, but adding one from your profile is recommended.'}
      </p>
      {job.questions.map((q) => (
        <div className="field" key={q.id}>
          <label htmlFor={`q-${q.id}`}>
            {q.question_text}{q.is_required && ' *'}
          </label>
          {q.question_type === 'yes_no' ? (
            <select id={`q-${q.id}`} className="input" value={answers[q.id] || ''}
              onChange={(e) => setAnswers({ ...answers, [q.id]: e.target.value })}>
              <option value="">Select…</option>
              <option>Yes</option>
              <option>No</option>
            </select>
          ) : (
            <textarea id={`q-${q.id}`} className="input" rows={q.question_type === 'long_text' ? 4 : 2}
              value={answers[q.id] || ''}
              onChange={(e) => setAnswers({ ...answers, [q.id]: e.target.value })} />
          )}
        </div>
      ))}
      <div className="field">
        <label htmlFor="cover">Cover note (optional)</label>
        <textarea id="cover" className="input" rows={3} maxLength={4000} value={coverNote}
          placeholder="Why are you a great fit?"
          onChange={(e) => setCoverNote(e.target.value)} />
      </div>
      <div className="btn-row">
        <button className="btn" onClick={submit} disabled={busy}>
          {busy ? 'Submitting…' : 'Submit application'}
        </button>
        <button className="btn ghost" onClick={onClose}>Cancel</button>
      </div>
    </Modal>
  );
}

export default function JobDetail() {
  const { id } = useParams();
  const navigate = useNavigate();
  const toast = useToast();
  const { me } = useAuth();
  const [applying, setApplying] = useState(false);
  const { data: job, loading, reload } = useFetch(() => get(`/api/jobs/${id}`), [id]);

  if (loading) return <Spinner />;
  if (!job) return <p className="empty">Job not found.</p>;

  const unverified = job.verification_status !== 'verified';
  const deadline = job.application_deadline ? new Date(job.application_deadline) : null;
  const deadlinePassed = deadline && deadline < new Date();
  const canApply = me?.role === 'candidate' && job.status === 'open' && !job.my_application && !deadlinePassed;

  async function toggleSave() {
    try {
      if (job.saved) await del(`/api/jobs/${id}/save`);
      else await post(`/api/jobs/${id}/save`);
      reload();
    } catch (e) { toast(e.message, 'error'); }
  }

  async function report() {
    const reason = window.prompt('Why are you reporting this listing?');
    if (!reason) return;
    try { await post('/api/reports', { target_type: 'job', target_id: id, reason }); toast('Reported for review.'); }
    catch (e) { toast(e.message, 'error'); }
  }

  return (
    <div style={{ maxWidth: 760, margin: '0 auto' }}>
      <button className="btn ghost sm mb-1" onClick={() => navigate(-1)}>← Back</button>
      <div className="card">
        <div className="row start">
          <Avatar name={job.company_name} src={job.logo_url} size="lg" square />
          <div className="stack" style={{ flex: 1 }}>
            <div className="row" style={{ gap: 8 }}>
              <h1 style={{ margin: 0 }}>{job.title}</h1>
              {unverified && <UnverifiedFlag />}
            </div>
            <span>
              <Link to={`/companies/${job.company_id}`} className="strong" style={{ color: 'var(--red)' }}>
                {job.company_name}
              </Link>
              <span className="muted"> · {job.location || 'Location flexible'} · posted {timeAgo(job.created_at)}</span>
            </span>
            <div className="pill-row mt-1">
              <span className="badge">{EMPLOYMENT_LABELS[job.employment_type]}</span>
              <span className="badge">{job.work_mode}</span>
              {payRange(job) && <span className="badge green">{payRange(job)}</span>}
              {job.is_featured && <span className="badge red">Featured</span>}
              {job.visibility === 'school_targeted' && (
                <span className="badge blue">
                  🎓 {job.target_schools.map((s) => s.name).join(', ') || 'School-targeted'}
                </span>
              )}
              {job.status !== 'open' && <span className="badge amber">{job.status}</span>}
            </div>
          </div>
        </div>

        {unverified && (
          <p className="mt-1 small" style={{ background: 'var(--amber-soft)', color: 'var(--amber)', padding: '8px 12px', borderRadius: 8 }}>
            ⓘ Unverified listing — this employer has not been verified. Continue at your own risk.
          </p>
        )}
        {deadline && (
          <p className={`small ${deadlinePassed ? 'form-error' : 'muted'}`}>
            {deadlinePassed ? 'Application deadline has passed' : `Apply by ${deadline.toLocaleDateString()}`}
          </p>
        )}

        <div className="btn-row mt-1">
          {canApply && <button className="btn" onClick={() => setApplying(true)}>Apply now</button>}
          {job.my_application && (
            <Link to="/applications" className="badge green" style={{ padding: '8px 16px' }}>
              ✓ Applied — {job.my_application.status.replace('_', ' ')}
            </Link>
          )}
          {job.status === 'closed' && !job.my_application && (
            <span className="badge amber" style={{ padding: '8px 16px' }}>This job is closed</span>
          )}
          {me?.role === 'candidate' && (
            <button className="btn ghost" onClick={toggleSave}>{job.saved ? '★ Saved' : '☆ Save'}</button>
          )}
          <button className="btn ghost" onClick={report}>⚑ Report</button>
          {job.is_staff && (
            <Link to="/employer" className="btn secondary">Manage in ATS ({job.applicant_count} applicants)</Link>
          )}
        </div>

        <hr className="divider" />
        <h3>About this role</h3>
        <p style={{ whiteSpace: 'pre-wrap' }}>{job.description}</p>
        {job.qualifications && (
          <>
            <h3>Qualifications</h3>
            <p style={{ whiteSpace: 'pre-wrap' }}>{job.qualifications}</p>
          </>
        )}
        <hr className="divider" />
        <h3>About {job.company_name}</h3>
        <p className="muted">
          {job.industry || 'Company'}{job.size ? ` · ${job.size} employees` : ''}
          {job.website && <> · <a href={job.website} target="_blank" rel="noreferrer" style={{ color: 'var(--red)' }}>{job.website}</a></>}
        </p>
      </div>
      {applying && (
        <ApplyModal job={job} onClose={() => setApplying(false)}
          onApplied={() => { setApplying(false); reload(); }} />
      )}
    </div>
  );
}

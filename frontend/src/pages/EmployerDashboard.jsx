import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { get, post, put, fetchFileBlob } from '../api.js';
import { useAuth } from '../auth.jsx';
import {
  Avatar, EMPLOYMENT_LABELS, Empty, Modal, Spinner, timeAgo, useFetch, useToast,
} from '../components.jsx';
import { InterviewScheduler } from './Interviews.jsx';

const STAGES = ['applied', 'under_review', 'interviewing', 'offer', 'rejected'];
const STAGE_LABELS = {
  applied: 'New', under_review: 'Reviewing', interviewing: 'Interviewing',
  offer: 'Offer', rejected: 'Rejected', withdrawn: 'Withdrawn',
};

function NewCompanyModal({ onClose, onCreated }) {
  const toast = useToast();
  const [form, setForm] = useState({});
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value });
  async function save() {
    try {
      await post('/api/companies', {
        name: form.name, description: form.description, website: form.website,
        industry: form.industry, size: form.size || null,
      });
      toast('Company created — submit it for verification to remove the “unverified” badge');
      onCreated();
    } catch (e) { toast(e.message, 'error'); }
  }
  return (
    <Modal title="Create company page" onClose={onClose}>
      <div className="field"><label>Company name *</label><input className="input" value={form.name || ''} onChange={set('name')} /></div>
      <div className="field"><label>Website</label><input className="input" value={form.website || ''} onChange={set('website')} placeholder="https://…" /></div>
      <div className="field"><label>Industry</label><input className="input" value={form.industry || ''} onChange={set('industry')} /></div>
      <div className="field"><label>Size</label>
        <select className="input" value={form.size || ''} onChange={set('size')}>
          <option value="">Select…</option>
          {['1-10', '11-50', '51-200', '201-500', '501-1000', '1001-5000', '5000+'].map((s) => <option key={s}>{s}</option>)}
        </select>
      </div>
      <div className="field"><label>About</label><textarea className="input" rows={3} value={form.description || ''} onChange={set('description')} /></div>
      <div className="btn-row"><button className="btn" onClick={save}>Create</button></div>
    </Modal>
  );
}

function JobFormModal({ companyId, job, onClose, onSaved }) {
  const toast = useToast();
  const isEdit = !!job;
  const [form, setForm] = useState(job ? {
    title: job.title, description: job.description, qualifications: job.qualifications || '',
    location: job.location || '', work_mode: job.work_mode, employment_type: job.employment_type,
    pay_min: job.pay_min || '', pay_max: job.pay_max || '',
    application_deadline: job.application_deadline?.slice(0, 10) || '', is_featured: job.is_featured,
  } : { work_mode: 'onsite', employment_type: 'full_time', visibility: 'public' });
  const [schools, setSchools] = useState([]);
  const [targets, setTargets] = useState([]);
  const [questions, setQuestions] = useState([]);
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value });

  useEffect(() => {
    if (!isEdit) get('/api/schools').then(setSchools).catch(() => {});
  }, []);

  async function save() {
    try {
      const payload = {
        ...form,
        pay_min: form.pay_min ? Number(form.pay_min) : null,
        pay_max: form.pay_max ? Number(form.pay_max) : null,
        application_deadline: form.application_deadline ? new Date(form.application_deadline).toISOString() : null,
      };
      if (isEdit) {
        await put(`/api/jobs/${job.id}`, payload);
      } else {
        await post('/api/jobs', {
          ...payload, company_id: companyId,
          target_school_ids: form.visibility === 'school_targeted' ? targets : [],
          questions: questions.filter((q) => q.question_text.trim()),
        });
      }
      toast(isEdit ? 'Job updated' : 'Job created as draft — publish it when ready');
      onSaved();
    } catch (e) { if (e.status !== 402) toast(e.message, 'error'); }
  }

  return (
    <Modal title={isEdit ? 'Edit job' : 'Post a job'} onClose={onClose} wide>
      <div className="field"><label>Title *</label><input className="input" value={form.title || ''} onChange={set('title')} /></div>
      <div className="field"><label>Description *</label><textarea className="input" rows={5} value={form.description || ''} onChange={set('description')} /></div>
      <div className="field"><label>Required qualifications</label><textarea className="input" rows={3} value={form.qualifications || ''} onChange={set('qualifications')} /></div>
      <div className="row">
        <div className="field" style={{ flex: 1 }}><label>Location</label><input className="input" value={form.location || ''} onChange={set('location')} /></div>
        <div className="field"><label>Work mode</label>
          <select className="input" value={form.work_mode} onChange={set('work_mode')}>
            <option value="onsite">Onsite</option><option value="hybrid">Hybrid</option><option value="remote">Remote</option>
          </select>
        </div>
        <div className="field"><label>Type</label>
          <select className="input" value={form.employment_type} onChange={set('employment_type')}>
            {Object.entries(EMPLOYMENT_LABELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        </div>
      </div>
      <div className="row">
        <div className="field" style={{ flex: 1 }}><label>Pay min ($)</label><input type="number" className="input" value={form.pay_min || ''} onChange={set('pay_min')} /></div>
        <div className="field" style={{ flex: 1 }}><label>Pay max ($)</label><input type="number" className="input" value={form.pay_max || ''} onChange={set('pay_max')} /></div>
        <div className="field" style={{ flex: 1 }}><label>Deadline</label><input type="date" className="input" value={form.application_deadline || ''} onChange={set('application_deadline')} /></div>
      </div>
      <label className="checkbox-row">
        <input type="checkbox" checked={!!form.is_featured}
          onChange={(e) => setForm({ ...form, is_featured: e.target.checked })} />
        ⭐ Feature this listing (Premium)
      </label>

      {!isEdit && (
        <>
          <div className="field mt-1"><label>Visibility</label>
            <select className="input" value={form.visibility} onChange={set('visibility')}>
              <option value="public">Public — anyone can see and apply</option>
              <option value="school_targeted">School-targeted — only verified students of selected schools</option>
            </select>
          </div>
          {form.visibility === 'school_targeted' && (
            <div className="field">
              <label>Target schools</label>
              <div className="pill-row">
                {schools.map((s) => (
                  <button key={s.id} type="button"
                    className={`role-option ${targets.includes(s.id) ? 'active' : ''}`}
                    onClick={() => setTargets((t) => (t.includes(s.id) ? t.filter((x) => x !== s.id) : [...t, s.id]))}>
                    {s.name}
                  </button>
                ))}
              </div>
            </div>
          )}
          <div className="field">
            <label>Custom application questions</label>
            {questions.map((q, i) => (
              <div className="row mt-1" key={i}>
                <input className="input" placeholder="Question text" value={q.question_text}
                  onChange={(e) => setQuestions(questions.map((x, j) => (j === i ? { ...x, question_text: e.target.value } : x)))} />
                <select className="input" style={{ width: 130 }} value={q.question_type}
                  onChange={(e) => setQuestions(questions.map((x, j) => (j === i ? { ...x, question_type: e.target.value } : x)))}>
                  <option value="short_text">Short text</option>
                  <option value="long_text">Long text</option>
                  <option value="yes_no">Yes / No</option>
                </select>
                <button className="btn ghost sm" onClick={() => setQuestions(questions.filter((_, j) => j !== i))}>✕</button>
              </div>
            ))}
            <button className="btn ghost sm mt-1" type="button"
              onClick={() => setQuestions([...questions, { question_text: '', question_type: 'short_text', is_required: true }])}>
              + Add question
            </button>
          </div>
        </>
      )}
      <div className="btn-row mt-1">
        <button className="btn" onClick={save}>{isEdit ? 'Save changes' : 'Create draft'}</button>
        <button className="btn ghost" onClick={onClose}>Cancel</button>
      </div>
    </Modal>
  );
}

function ApplicantDrawer({ applicationId, onClose, onChanged }) {
  const toast = useToast();
  const [note, setNote] = useState('');
  const { data: app, loading, reload } = useFetch(() => get(`/api/applications/${applicationId}`), [applicationId]);

  if (loading) return <Modal title="Applicant" onClose={onClose}><Spinner /></Modal>;
  if (!app) return null;

  async function setStatus(status) {
    try { await post(`/api/applications/${applicationId}/status`, { status }); reload(); onChanged(); }
    catch (e) { toast(e.message, 'error'); }
  }
  async function addNote() {
    if (!note.trim()) return;
    await post(`/api/applications/${applicationId}/notes`, { body: note });
    setNote(''); reload();
  }
  async function viewResume() {
    try { window.open(await fetchFileBlob(app.resume_url_snapshot), '_blank'); }
    catch (e) { toast(e.message, 'error'); }
  }

  return (
    <Modal title={app.full_name} onClose={onClose} wide>
      <div className="row start">
        <Avatar name={app.full_name} src={app.avatar_url} size="lg" />
        <div className="stack" style={{ flex: 1 }}>
          <Link to={`/profile/${app.candidate_id}`} className="strong" style={{ color: 'var(--red)' }}>
            View full profile →
          </Link>
          <span className="muted">{app.headline}</span>
          <span className="muted small">Applied {timeAgo(app.applied_at)} for {app.job_title}</span>
          {app.resume_url_snapshot && (
            <button className="btn secondary sm" style={{ alignSelf: 'flex-start' }} onClick={viewResume}>
              📄 View resume
            </button>
          )}
        </div>
        <span className="badge blue">{STAGE_LABELS[app.status] || app.status}</span>
      </div>

      <div className="field mt-1">
        <label>Move to stage</label>
        <div className="btn-row">
          {STAGES.filter((s) => s !== 'applied').map((s) => (
            <button key={s} className={`btn sm ${app.status === s ? '' : 'ghost'}`}
              onClick={() => setStatus(s)} disabled={app.status === 'withdrawn'}>
              {STAGE_LABELS[s]}
            </button>
          ))}
        </div>
        {app.status === 'withdrawn' && <p className="form-hint">Candidate withdrew — stage locked.</p>}
      </div>

      <InterviewScheduler applicationId={applicationId} status={app.status} />

      {app.cover_note && (<><h3>Cover note</h3><p style={{ whiteSpace: 'pre-wrap' }}>{app.cover_note}</p></>)}
      {app.answers?.length > 0 && (
        <>
          <h3>Application answers</h3>
          {app.answers.map((a, i) => (
            <p key={i}><span className="strong small">{a.question_text}</span><br />{a.answer_text}</p>
          ))}
        </>
      )}

      <h3>Team notes (private)</h3>
      {app.notes?.map((n) => (
        <p key={n.id} className="small" style={{ background: 'var(--gray-100)', padding: '6px 10px', borderRadius: 8 }}>
          <span className="strong">{n.author_name}</span> · {timeAgo(n.created_at)}<br />{n.body}
        </p>
      ))}
      <div className="row">
        <input className="input" placeholder="Add a note for your team…" value={note}
          onChange={(e) => setNote(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && addNote()} />
        <button className="btn sm" onClick={addNote}>Add</button>
      </div>
    </Modal>
  );
}

function Pipeline({ jobId }) {
  const toast = useToast();
  const [selected, setSelected] = useState(new Set());
  const [openApp, setOpenApp] = useState(null);
  const { data, loading, reload } = useFetch(() => get(`/api/applications/job/${jobId}`), [jobId]);

  if (loading) return <Spinner />;
  const byStage = {};
  (data?.applicants || []).forEach((a) => { (byStage[a.status] = byStage[a.status] || []).push(a); });

  async function bulkMove(status) {
    if (selected.size === 0) return;
    await post('/api/applications/bulk/status', { application_ids: [...selected], status });
    toast(`Moved ${selected.size} applicant${selected.size > 1 ? 's' : ''}`);
    setSelected(new Set());
    reload();
  }

  return (
    <>
      {selected.size > 0 && (
        <div className="card tight row between" style={{ background: 'var(--red-soft)' }}>
          <span className="strong">{selected.size} selected</span>
          <div className="btn-row">
            {STAGES.filter((s) => s !== 'applied').map((s) => (
              <button key={s} className="btn sm ghost" onClick={() => bulkMove(s)}>→ {STAGE_LABELS[s]}</button>
            ))}
          </div>
        </div>
      )}
      <div className="pipeline">
        {[...STAGES, 'withdrawn'].map((stage) => (
          <div className="pipeline-col" key={stage}>
            <h4>{STAGE_LABELS[stage]} ({byStage[stage]?.length || 0})</h4>
            {byStage[stage]?.map((a) => (
              <div key={a.id} className="card tight" style={{ marginBottom: 6, cursor: 'pointer' }}>
                <div className="row">
                  <input type="checkbox" checked={selected.has(a.id)} aria-label={`Select ${a.full_name}`}
                    onChange={(e) => {
                      const next = new Set(selected);
                      e.target.checked ? next.add(a.id) : next.delete(a.id);
                      setSelected(next);
                    }} />
                  <button style={{ all: 'unset', cursor: 'pointer', flex: 1 }} onClick={() => setOpenApp(a.id)}>
                    <div className="row">
                      <Avatar name={a.full_name} src={a.avatar_url} size="sm" />
                      <div className="stack">
                        <span className="strong small">{a.full_name}</span>
                        <span className="muted small">{timeAgo(a.applied_at)}{Number(a.note_count) > 0 && ` · 📝${a.note_count}`}</span>
                      </div>
                    </div>
                  </button>
                </div>
              </div>
            ))}
          </div>
        ))}
      </div>
      {openApp && <ApplicantDrawer applicationId={openApp} onClose={() => setOpenApp(null)} onChanged={reload} />}
    </>
  );
}

export default function EmployerDashboard() {
  const { me, refreshMe } = useAuth();
  const toast = useToast();
  const [companyId, setCompanyId] = useState(me?.companies?.[0]?.id || '');
  const [tab, setTab] = useState('jobs');
  const [modal, setModal] = useState(null);
  const [pipelineJob, setPipelineJob] = useState(null);

  const { data: jobs, loading: jobsLoading, reload: reloadJobs } = useFetch(
    () => (companyId ? get(`/api/jobs/mine?company_id=${companyId}`) : Promise.resolve([])), [companyId]);
  const { data: company, reload: reloadCompany } = useFetch(
    () => (companyId ? get(`/api/companies/${companyId}`) : Promise.resolve(null)), [companyId]);
  const { data: analytics } = useFetch(
    () => (companyId && tab === 'analytics' ? get(`/api/companies/${companyId}/analytics`) : Promise.resolve(null)),
    [companyId, tab]);

  if (!me) return <Spinner />;

  if (!me.companies?.length) {
    return (
      <div style={{ maxWidth: 560, margin: '0 auto' }} className="center">
        <h1>Set up your company</h1>
        <p className="muted">Create your company page to start posting jobs and building your employer brand.</p>
        <button className="btn" onClick={() => setModal('newCompany')}>Create company page</button>
        {modal === 'newCompany' && (
          <NewCompanyModal onClose={() => setModal(null)}
            onCreated={async () => { setModal(null); await refreshMe(); window.location.reload(); }} />
        )}
      </div>
    );
  }

  async function setJobStatus(job, status) {
    try {
      await post(`/api/jobs/${job.id}/status?status=${status}`);
      toast(status === 'open' ? 'Job published' : `Job ${status}`);
      reloadJobs();
    } catch (e) { if (e.status !== 402) toast(e.message, 'error'); }
  }

  async function submitVerification() {
    const note = window.prompt(
      'Tell our team about your company (registration info, how to verify you own the domain, etc.):');
    if (!note || note.length < 10) return;
    try {
      await post(`/api/companies/${companyId}/verification`, { note, documents: [] });
      toast('Submitted — our team will review shortly');
      reloadCompany();
    } catch (e) { toast(e.message, 'error'); }
  }

  async function addMember() {
    const email = window.prompt('Teammate\'s Recruit email (must be an employer account):');
    if (!email) return;
    try {
      await post(`/api/companies/${companyId}/members`, { email, role: 'recruiter' });
      toast('Teammate added'); reloadCompany();
    } catch (e) { toast(e.message, 'error'); }
  }

  return (
    <div>
      <div className="row between mb-1" style={{ flexWrap: 'wrap', gap: 10 }}>
        <h1 style={{ margin: 0 }}>Hiring dashboard</h1>
        <div className="btn-row">
          {me.companies.length > 1 && (
            <select className="input" style={{ width: 'auto' }} value={companyId}
              onChange={(e) => { setCompanyId(e.target.value); setPipelineJob(null); }}
              aria-label="Select company">
              {me.companies.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
            </select>
          )}
          <button className="btn" onClick={() => setModal('newJob')}>+ Post a job</button>
        </div>
      </div>

      {company && company.verification_status !== 'verified' && (
        <div className="card tight" style={{ background: 'var(--amber-soft)' }}>
          <div className="row between">
            <span className="small">
              ⓘ <strong>{company.name} is {company.verification_status === 'pending' ? 'pending verification' : 'unverified'}.</strong>{' '}
              Your listings show an "unverified" notice to candidates until an admin approves your company.
            </span>
            {company.verification_status !== 'pending' && (
              <button className="btn sm" onClick={submitVerification}>Get verified</button>
            )}
          </div>
        </div>
      )}

      <div className="tabs" role="tablist">
        <button className={`tab ${tab === 'jobs' ? 'active' : ''}`} onClick={() => { setTab('jobs'); setPipelineJob(null); }}>Jobs & applicants</button>
        <button className={`tab ${tab === 'analytics' ? 'active' : ''}`} onClick={() => setTab('analytics')}>Analytics</button>
        <button className={`tab ${tab === 'team' ? 'active' : ''}`} onClick={() => setTab('team')}>Team</button>
      </div>

      {tab === 'jobs' && !pipelineJob && (
        <>
          {jobsLoading && <Spinner />}
          {jobs?.length === 0 && <Empty icon="💼">No jobs yet — post your first opening.</Empty>}
          {jobs?.map((j) => (
            <div key={j.id} className="card tight row between" style={{ flexWrap: 'wrap', gap: 8 }}>
              <div className="stack" style={{ flex: 1, minWidth: 220 }}>
                <span className="row" style={{ gap: 6 }}>
                  <Link to={`/jobs/${j.id}`} className="strong">{j.title}</Link>
                  <span className={`badge ${j.status === 'open' ? 'green' : j.status === 'draft' ? 'amber' : ''}`}>{j.status}</span>
                  {j.is_featured && <span className="badge red">Featured</span>}
                </span>
                <span className="muted small">
                  {j.view_count} views · {j.applicant_count} applicants · {EMPLOYMENT_LABELS[j.employment_type]} · {timeAgo(j.created_at)}
                </span>
              </div>
              <div className="btn-row">
                <button className="btn secondary sm" onClick={() => setPipelineJob(j)}>
                  Applicants ({j.applicant_count})
                </button>
                <button className="btn ghost sm" onClick={() => setModal({ editJob: j })}>Edit</button>
                {j.status !== 'open' && <button className="btn sm" onClick={() => setJobStatus(j, 'open')}>
                  {j.status === 'closed' ? 'Republish' : 'Publish'}</button>}
                {j.status === 'open' && <button className="btn ghost sm" onClick={() => setJobStatus(j, 'closed')}>Close</button>}
              </div>
            </div>
          ))}
        </>
      )}

      {tab === 'jobs' && pipelineJob && (
        <>
          <div className="row between mb-1">
            <h2 style={{ margin: 0 }}>Applicants — {pipelineJob.title}</h2>
            <button className="btn ghost sm" onClick={() => setPipelineJob(null)}>← All jobs</button>
          </div>
          <Pipeline jobId={pipelineJob.id} />
        </>
      )}

      {tab === 'analytics' && (
        analytics ? (
          <>
            <div className="stat-tiles mb-1">
              <div className="stat-tile"><div className="num">{analytics.totals.views}</div><div className="lbl">Job views</div></div>
              <div className="stat-tile"><div className="num">{analytics.totals.applicants}</div><div className="lbl">Total applicants</div></div>
              <div className="stat-tile"><div className="num">{analytics.totals.open_jobs}</div><div className="lbl">Open jobs</div></div>
              <div className="stat-tile"><div className="num">{analytics.totals.followers}</div><div className="lbl">Followers</div></div>
            </div>
            {analytics.premium_analytics ? (
              <>
                <div className="card">
                  <h3>Applicant funnel</h3>
                  {analytics.funnel?.length === 0 && <p className="muted">No applications yet.</p>}
                  {analytics.funnel?.map((f) => (
                    <div key={f.status} className="row mt-1">
                      <span style={{ width: 110 }} className="small strong">{STAGE_LABELS[f.status] || f.status}</span>
                      <div style={{ flex: 1, background: 'var(--gray-100)', borderRadius: 6 }}>
                        <div style={{
                          width: `${Math.min(100, f.count * 20)}%`, background: 'var(--red)',
                          borderRadius: 6, color: '#fff', fontSize: '.75rem', padding: '2px 8px',
                        }}>{f.count}</div>
                      </div>
                    </div>
                  ))}
                </div>
                <div className="card">
                  <h3>Post performance</h3>
                  {analytics.post_performance?.length === 0 && <p className="muted">No company posts yet.</p>}
                  <table className="table">
                    <thead><tr><th>Post</th><th>Likes</th><th>Comments</th><th>When</th></tr></thead>
                    <tbody>
                      {analytics.post_performance?.map((p) => (
                        <tr key={p.id}>
                          <td>{p.preview}…</td><td>{p.like_count}</td><td>{p.comment_count}</td><td>{timeAgo(p.created_at)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </>
            ) : (
              <div className="card center">
                <p>📊 Funnel metrics and post performance are part of <strong>Premium analytics</strong>.</p>
                <Link to="/upgrade" className="btn sm">Upgrade</Link>
              </div>
            )}
            <table className="table card">
              <thead><tr><th>Job</th><th>Status</th><th>Views</th><th>Applicants</th></tr></thead>
              <tbody>
                {analytics.jobs.map((j) => (
                  <tr key={j.id}><td>{j.title}</td><td>{j.status}</td><td>{j.view_count}</td><td>{j.applicant_count}</td></tr>
                ))}
              </tbody>
            </table>
          </>
        ) : <Spinner />
      )}

      {tab === 'team' && company && (
        <div className="card">
          <div className="card-title">
            <h3>Team members</h3>
            <button className="btn secondary sm" onClick={addMember}>+ Add teammate</button>
          </div>
          {company.members.map((m) => (
            <div key={m.id} className="row mt-1">
              <Avatar name={m.full_name} src={m.avatar_url} size="sm" />
              <span className="strong">{m.full_name}</span>
              <span className="badge" style={{ marginLeft: 'auto' }}>{m.member_role}</span>
            </div>
          ))}
        </div>
      )}

      {modal === 'newJob' && (
        <JobFormModal companyId={companyId} onClose={() => setModal(null)}
          onSaved={() => { setModal(null); reloadJobs(); }} />
      )}
      {modal?.editJob && (
        <JobFormModal companyId={companyId} job={modal.editJob} onClose={() => setModal(null)}
          onSaved={() => { setModal(null); reloadJobs(); }} />
      )}
      {modal === 'newCompany' && (
        <NewCompanyModal onClose={() => setModal(null)}
          onCreated={async () => { setModal(null); await refreshMe(); }} />
      )}
    </div>
  );
}

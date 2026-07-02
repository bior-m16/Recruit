import { useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { del, get, post, put, uploadFile, fetchFileBlob } from '../api.js';
import { useAuth } from '../auth.jsx';
import { Avatar, Modal, Spinner, timeAgo, useFetch, useToast } from '../components.jsx';
import { PostCard } from './Feed.jsx';

function EditProfileModal({ me, onClose, onSaved }) {
  const toast = useToast();
  const [form, setForm] = useState({
    full_name: me.full_name || '', headline: me.headline || '',
    bio: me.bio || '', location: me.location || '',
  });
  async function save() {
    try {
      await put('/api/profiles/me', form);
      toast('Profile updated');
      onSaved();
    } catch (e) { toast(e.message, 'error'); }
  }
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value });
  return (
    <Modal title="Edit profile" onClose={onClose}>
      <div className="field"><label>Full name</label><input className="input" value={form.full_name} onChange={set('full_name')} /></div>
      <div className="field"><label>Headline</label><input className="input" maxLength={200} value={form.headline} onChange={set('headline')} placeholder="e.g. CS senior seeking backend roles" /></div>
      <div className="field"><label>Location</label><input className="input" value={form.location} onChange={set('location')} /></div>
      <div className="field"><label>About</label><textarea className="input" rows={4} value={form.bio} onChange={set('bio')} /></div>
      <div className="btn-row"><button className="btn" onClick={save}>Save</button><button className="btn ghost" onClick={onClose}>Cancel</button></div>
    </Modal>
  );
}

function AddEntryModal({ kind, onClose, onSaved }) {
  const toast = useToast();
  const isEdu = kind === 'education';
  const [form, setForm] = useState({});
  const [schools, setSchools] = useState([]);
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value });

  async function searchSchools(q) {
    set('school_name')({ target: { value: q } });
    setForm((f) => ({ ...f, school_name: q, school_id: null }));
    if (q.length > 1) setSchools(await get(`/api/schools?q=${encodeURIComponent(q)}`));
  }

  async function save() {
    try {
      if (isEdu) {
        await post('/api/profiles/me/education', {
          school_id: form.school_id || null,
          school_name: form.school_id ? null : (form.school_name || null),
          degree: form.degree, field_of_study: form.field_of_study,
          start_date: form.start_date || null, end_date: form.end_date || null,
          is_current: !form.end_date,
        });
      } else {
        await post('/api/profiles/me/experience', {
          company_name: form.company_name, title: form.title, location: form.location,
          start_date: form.start_date || null, end_date: form.end_date || null,
          is_current: !form.end_date, description: form.description,
        });
      }
      onSaved();
    } catch (e) { toast(e.message, 'error'); }
  }

  return (
    <Modal title={isEdu ? 'Add education' : 'Add experience'} onClose={onClose}>
      {isEdu ? (
        <>
          <div className="field" style={{ position: 'relative' }}>
            <label>School</label>
            <input className="input" value={form.school_name || ''} placeholder="Search schools…"
              onChange={(e) => searchSchools(e.target.value)} />
            {schools.length > 0 && !form.school_id && (
              <div className="search-dropdown">
                {schools.map((s) => (
                  <button key={s.id} className="search-item"
                    onClick={() => { setForm({ ...form, school_id: s.id, school_name: s.name }); setSchools([]); }}>
                    <Avatar name={s.name} src={s.logo_url} size="sm" square /> {s.name}
                    {s.verified && ' ✓'}
                  </button>
                ))}
              </div>
            )}
            <p className="form-hint">Pick from the directory to link your school (enables school-targeted jobs), or type any school name.</p>
          </div>
          <div className="field"><label>Degree</label><input className="input" value={form.degree || ''} onChange={set('degree')} placeholder="B.S., M.S.…" /></div>
          <div className="field"><label>Field of study</label><input className="input" value={form.field_of_study || ''} onChange={set('field_of_study')} /></div>
        </>
      ) : (
        <>
          <div className="field"><label>Company *</label><input className="input" required value={form.company_name || ''} onChange={set('company_name')} /></div>
          <div className="field"><label>Title *</label><input className="input" required value={form.title || ''} onChange={set('title')} /></div>
          <div className="field"><label>Location</label><input className="input" value={form.location || ''} onChange={set('location')} /></div>
          <div className="field"><label>Description</label><textarea className="input" rows={3} value={form.description || ''} onChange={set('description')} /></div>
        </>
      )}
      <div className="row">
        <div className="field" style={{ flex: 1 }}><label>Start</label><input type="date" className="input" value={form.start_date || ''} onChange={set('start_date')} /></div>
        <div className="field" style={{ flex: 1 }}><label>End (blank = current)</label><input type="date" className="input" value={form.end_date || ''} onChange={set('end_date')} /></div>
      </div>
      <div className="btn-row"><button className="btn" onClick={save}>Add</button><button className="btn ghost" onClick={onClose}>Cancel</button></div>
    </Modal>
  );
}

function PreferencesModal({ onClose }) {
  const toast = useToast();
  const { data: existing } = useFetch(() => get('/api/profiles/me/preferences'), []);
  const [form, setForm] = useState(null);
  const f = form ?? {
    desired_roles: (existing?.desired_roles || []).join(', '),
    desired_locations: (existing?.desired_locations || []).join(', '),
    min_salary: existing?.min_salary || '',
    employment_types: existing?.employment_types || [],
    remote_ok: existing?.remote_ok || false,
    industries: (existing?.industries || []).join(', '),
  };
  const setF = (patch) => setForm({ ...f, ...patch });
  const csv = (s) => s.split(',').map((x) => x.trim()).filter(Boolean);

  async function save() {
    try {
      await put('/api/profiles/me/preferences', {
        desired_roles: csv(f.desired_roles), desired_locations: csv(f.desired_locations),
        min_salary: f.min_salary ? Number(f.min_salary) : null, max_salary: null,
        industries: csv(f.industries), employment_types: f.employment_types, remote_ok: f.remote_ok,
      });
      toast('Preferences saved — your AI matches just got sharper');
      onClose();
    } catch (e) { toast(e.message, 'error'); }
  }

  const toggleType = (t) => setF({
    employment_types: f.employment_types.includes(t)
      ? f.employment_types.filter((x) => x !== t) : [...f.employment_types, t],
  });

  return (
    <Modal title="Job preferences (drives AI matching)" onClose={onClose}>
      <div className="field"><label>Desired roles (comma-separated)</label>
        <input className="input" value={f.desired_roles} onChange={(e) => setF({ desired_roles: e.target.value })} placeholder="Backend Engineer, Data Analyst" /></div>
      <div className="field"><label>Locations</label>
        <input className="input" value={f.desired_locations} onChange={(e) => setF({ desired_locations: e.target.value })} placeholder="San Francisco, Remote" /></div>
      <div className="field"><label>Industries</label>
        <input className="input" value={f.industries} onChange={(e) => setF({ industries: e.target.value })} placeholder="Software, Robotics" /></div>
      <div className="field"><label>Minimum salary ($/yr)</label>
        <input className="input" type="number" value={f.min_salary} onChange={(e) => setF({ min_salary: e.target.value })} /></div>
      <div className="field"><label>Job types</label>
        <div className="pill-row">
          {['internship', 'full_time', 'part_time', 'contract'].map((t) => (
            <button key={t} type="button" className={`role-option ${f.employment_types.includes(t) ? 'active' : ''}`}
              onClick={() => toggleType(t)}>{t.replace('_', '-')}</button>
          ))}
        </div>
      </div>
      <label className="checkbox-row">
        <input type="checkbox" checked={f.remote_ok} onChange={(e) => setF({ remote_ok: e.target.checked })} />
        Open to remote work
      </label>
      <div className="btn-row mt-2"><button className="btn" onClick={save}>Save preferences</button></div>
    </Modal>
  );
}

export default function Profile() {
  const { id } = useParams();
  const { me, refreshMe } = useAuth();
  const toast = useToast();
  const navigate = useNavigate();
  const isMe = me?.id === id;
  const [modal, setModal] = useState(null);
  const [skillInput, setSkillInput] = useState('');

  const { data: p, loading, reload } = useFetch(() => get(`/api/profiles/${id}`), [id]);
  const { data: posts } = useFetch(() => get(`/api/posts/by/${id}`), [id]);
  const { data: viewers } = useFetch(
    () => (isMe ? get('/api/profiles/me/viewers').catch((e) => ({ gated: e.status === 402 })) : Promise.resolve(null)),
    [id, isMe],
  );

  if (loading) return <Spinner />;
  if (!p) return <p className="empty">Profile not found.</p>;

  const refreshAll = () => { reload(); if (isMe) refreshMe(); };

  async function connect() {
    try { await post('/api/connections', { addressee_id: id }); toast('Connection request sent'); reload(); }
    catch (e) { toast(e.message, 'error'); }
  }
  async function message() {
    const text = window.prompt(`Message ${p.full_name}:`);
    if (!text) return;
    try {
      const res = await post('/api/conversations', { recipient_id: id, message: text });
      navigate(`/messages?c=${res.conversation_id}`);
    } catch (e) { toast(e.message, 'error'); }
  }
  async function blockUser() {
    if (!window.confirm(`Block ${p.full_name}? They won't be able to message or connect with you.`)) return;
    await post(`/api/connections/block/${id}`);
    toast('User blocked');
    navigate('/');
  }
  async function reportUser() {
    const reason = window.prompt('Why are you reporting this profile?');
    if (!reason) return;
    await post('/api/reports', { target_type: 'profile', target_id: id, reason });
    toast('Reported for review.');
  }
  async function addSkill() {
    if (!skillInput.trim()) return;
    await post('/api/profiles/me/skills', { name: skillInput.trim() });
    setSkillInput('');
    reload();
  }
  async function uploadResume(e) {
    const file = e.target.files?.[0];
    if (!file) return;
    try { await uploadFile('/api/uploads/resume', file); toast('Resume uploaded'); refreshAll(); }
    catch (err) { toast(err.message, 'error'); }
  }
  async function uploadAvatar(e) {
    const file = e.target.files?.[0];
    if (!file) return;
    try { await uploadFile('/api/uploads/avatar', file); toast('Photo updated'); refreshAll(); }
    catch (err) { toast(err.message, 'error'); }
  }
  async function viewResume() {
    try { window.open(await fetchFileBlob(p.candidate.resume_url), '_blank'); }
    catch (e) { toast(e.message, 'error'); }
  }
  async function endorse(skill) {
    try {
      if (skill.endorsed_by_me) await del(`/api/profiles/${id}/skills/${skill.id}/endorse`);
      else await post(`/api/profiles/${id}/skills/${skill.id}/endorse`);
      reload();
    } catch (e) { toast(e.message, 'error'); }
  }

  const conn = p.connection;

  return (
    <div className="grid-main">
      <div>
        <div className="card">
          <div className="row start">
            <div style={{ position: 'relative' }}>
              <Avatar name={p.full_name} src={p.avatar_url} size="lg" />
              {isMe && (
                <label className="btn ghost sm" style={{ position: 'absolute', bottom: -6, right: -6, padding: '2px 7px' }}>
                  📷<input type="file" accept="image/*" hidden onChange={uploadAvatar} />
                </label>
              )}
            </div>
            <div className="stack" style={{ flex: 1 }}>
              <h1 style={{ margin: 0 }}>{p.full_name}</h1>
              <span className="muted">{p.headline || (p.role === 'employer' ? 'Employer' : 'Member')}</span>
              <span className="muted small">
                {p.location && `${p.location} · `}{p.connection_count} connection{p.connection_count === 1 ? '' : 's'}
                {p.candidate?.open_to_work && <span className="badge green" style={{ marginLeft: 6 }}>Open to work</span>}
              </span>
            </div>
          </div>
          <div className="btn-row mt-1">
            {isMe ? (
              <>
                <button className="btn secondary sm" onClick={() => setModal('edit')}>Edit profile</button>
                {p.role === 'candidate' && (
                  <>
                    <button className="btn ghost sm" onClick={() => setModal('prefs')}>🎯 Job preferences</button>
                    <label className="btn ghost sm" style={{ cursor: 'pointer' }}>
                      📄 {p.candidate?.resume_url ? 'Replace resume' : 'Upload resume'}
                      <input type="file" accept="application/pdf" hidden onChange={uploadResume} />
                    </label>
                    <button className="btn ghost sm" onClick={async () => {
                      await put('/api/profiles/me/candidate', { open_to_work: !p.candidate?.open_to_work });
                      reload();
                    }}>
                      {p.candidate?.open_to_work ? 'Turn off "Open to work"' : 'Turn on "Open to work"'}
                    </button>
                  </>
                )}
              </>
            ) : (
              <>
                {!conn && <button className="btn sm" onClick={connect}>Connect</button>}
                {conn?.status === 'pending' && <span className="badge amber">Request pending</span>}
                {conn?.status === 'accepted' && <span className="badge green">✓ Connected</span>}
                <button className="btn secondary sm" onClick={message}>Message</button>
                <button className="btn ghost sm" onClick={reportUser}>⚑ Report</button>
                <button className="btn ghost sm" onClick={blockUser}>Block</button>
              </>
            )}
          </div>
          {p.bio && (<><hr className="divider" /><h3>About</h3><p style={{ whiteSpace: 'pre-wrap' }}>{p.bio}</p></>)}
          {isMe && p.role === 'candidate' && p.candidate?.resume_url && (
            <p className="small"><button className="btn ghost sm" onClick={viewResume}>📄 View my resume</button></p>
          )}
        </div>

        {p.role === 'candidate' && (
          <>
            <div className="card">
              <div className="card-title"><h2>Experience</h2>
                {isMe && <button className="btn ghost sm" onClick={() => setModal('experience')}>+ Add</button>}</div>
              {!p.experience?.length && <p className="muted">No experience added yet.</p>}
              {p.experience?.map((e) => (
                <div key={e.id} className="row start mt-1">
                  <Avatar name={e.company_name} square size="sm" />
                  <div className="stack" style={{ flex: 1 }}>
                    <span className="strong">{e.title}</span>
                    <span className="muted small">{e.company_name}{e.location && ` · ${e.location}`}
                      {e.start_date && ` · ${e.start_date.slice(0, 7)} – ${e.is_current ? 'present' : (e.end_date || '').slice(0, 7)}`}</span>
                    {e.description && <span className="small">{e.description}</span>}
                  </div>
                  {isMe && <button className="btn ghost sm" onClick={async () => { await del(`/api/profiles/me/experience/${e.id}`); reload(); }}>✕</button>}
                </div>
              ))}
            </div>

            <div className="card">
              <div className="card-title"><h2>Education</h2>
                {isMe && <button className="btn ghost sm" onClick={() => setModal('education')}>+ Add</button>}</div>
              {!p.education?.length && <p className="muted">No education added yet.</p>}
              {p.education?.map((e) => (
                <div key={e.id} className="row start mt-1">
                  <Avatar name={e.school_directory_name || e.school_name} src={e.school_logo} square size="sm" />
                  <div className="stack" style={{ flex: 1 }}>
                    <span className="strong">{e.school_directory_name || e.school_name}</span>
                    <span className="muted small">{[e.degree, e.field_of_study].filter(Boolean).join(', ')}
                      {e.start_date && ` · ${e.start_date.slice(0, 4)} – ${e.is_current ? 'present' : (e.end_date || '').slice(0, 4)}`}</span>
                  </div>
                  {isMe && <button className="btn ghost sm" onClick={async () => { await del(`/api/profiles/me/education/${e.id}`); reload(); }}>✕</button>}
                </div>
              ))}
              {p.affiliations?.length > 0 && (
                <p className="small muted mt-1">
                  School affiliations: {p.affiliations.map((a) => `${a.name}${a.verified ? ' ✓ verified' : ' (pending verification)'}`).join(', ')}
                </p>
              )}
            </div>

            <div className="card">
              <div className="card-title"><h2>Skills</h2></div>
              <div className="pill-row">
                {p.skills?.map((s) => (
                  <button key={s.id} className="badge" style={{ cursor: isMe ? 'default' : 'pointer', border: 'none' }}
                    title={isMe ? '' : (s.endorsed_by_me ? 'Remove endorsement' : 'Endorse this skill')}
                    onClick={() => !isMe && endorse(s)}>
                    {s.name}
                    {Number(s.endorsement_count) > 0 && ` · ${s.endorsement_count} 👍`}
                    {s.endorsed_by_me && ' ✓'}
                    {isMe && (
                      <span role="button" aria-label={`Remove ${s.name}`} style={{ marginLeft: 4, cursor: 'pointer' }}
                        onClick={async (ev) => { ev.stopPropagation(); await del(`/api/profiles/me/skills/${s.id}`); reload(); }}>✕</span>
                    )}
                  </button>
                ))}
                {!p.skills?.length && <span className="muted">No skills listed yet.</span>}
              </div>
              {isMe && (
                <div className="row mt-1">
                  <input className="input" placeholder="Add a skill (e.g. Python)" value={skillInput}
                    onChange={(e) => setSkillInput(e.target.value)}
                    onKeyDown={(e) => e.key === 'Enter' && addSkill()} />
                  <button className="btn sm" onClick={addSkill}>Add</button>
                </div>
              )}
            </div>
          </>
        )}

        {p.role === 'employer' && p.companies?.length > 0 && (
          <div className="card">
            <h2>Companies</h2>
            {p.companies.map((c) => (
              <Link to={`/companies/${c.id}`} key={c.id} className="row mt-1">
                <Avatar name={c.name} src={c.logo_url} square size="sm" />
                <span className="strong">{c.name}</span>
                <span className="badge">{c.member_role}</span>
              </Link>
            ))}
          </div>
        )}

        {posts?.length > 0 && (
          <div>
            <h2>Activity</h2>
            {posts.map((post) => <PostCard key={post.id} post={post} />)}
          </div>
        )}
      </div>

      <aside className="sidebar-desktop">
        {isMe && viewers && (
          <div className="card tight">
            <h3>👀 Who viewed your profile</h3>
            {viewers.gated ? (
              <p className="muted small">
                See who's checking you out with Premium.{' '}
                <Link to="/upgrade" className="strong" style={{ color: 'var(--red)' }}>Upgrade →</Link>
              </p>
            ) : (
              <>
                <p className="muted small">{viewers.total} viewer{viewers.total === 1 ? '' : 's'} recently</p>
                {viewers.viewers?.slice(0, 5).map((v) => (
                  <Link key={v.viewer_id} to={`/profile/${v.viewer_id}`} className="row mt-1">
                    <Avatar name={v.full_name} src={v.avatar_url} size="sm" />
                    <div className="stack">
                      <span className="strong small">{v.full_name}</span>
                      <span className="muted small">{timeAgo(v.viewed_at)}</span>
                    </div>
                  </Link>
                ))}
              </>
            )}
          </div>
        )}
      </aside>

      {modal === 'edit' && <EditProfileModal me={p} onClose={() => setModal(null)} onSaved={() => { setModal(null); refreshAll(); }} />}
      {(modal === 'education' || modal === 'experience') && (
        <AddEntryModal kind={modal} onClose={() => setModal(null)} onSaved={() => { setModal(null); reload(); }} />
      )}
      {modal === 'prefs' && <PreferencesModal onClose={() => setModal(null)} />}
    </div>
  );
}

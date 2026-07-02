import { useState } from 'react';
import { Link } from 'react-router-dom';
import { del, get, post } from '../api.js';
import { Avatar, Empty, Spinner, timeAgo, useFetch, useToast } from '../components.jsx';

export default function SchoolAdmin() {
  const toast = useToast();
  const [schoolId, setSchoolId] = useState('');
  const [tab, setTab] = useState('overview');

  const { data: schools, loading } = useFetch(() => get('/api/school-admin/schools'), []);
  const activeSchool = schoolId || schools?.[0]?.id;

  const { data: stats } = useFetch(
    () => (activeSchool ? get(`/api/school-admin/schools/${activeSchool}/dashboard`) : Promise.resolve(null)),
    [activeSchool]);
  const { data: students, reload: reloadStudents } = useFetch(
    () => (activeSchool ? get(`/api/school-admin/schools/${activeSchool}/students`) : Promise.resolve([])),
    [activeSchool]);
  const { data: employers, reload: reloadEmployers } = useFetch(
    () => (activeSchool ? get(`/api/school-admin/schools/${activeSchool}/employers`) : Promise.resolve([])),
    [activeSchool]);

  if (loading) return <Spinner />;
  if (!schools?.length) return <Empty icon="🎓">Your account isn't linked to a school yet — contact Recruit support.</Empty>;

  const school = schools.find((s) => s.id === activeSchool);

  async function setVerified(candidateId, verified) {
    await post(`/api/school-admin/schools/${activeSchool}/students/${candidateId}/verify?verified=${verified}`);
    toast(verified ? 'Student verified' : 'Verification revoked');
    reloadStudents();
  }

  async function revoke(jobId) {
    if (!window.confirm('Revoke this job\'s access to your students? It will no longer be visible to them.')) return;
    await del(`/api/school-admin/schools/${activeSchool}/employers/${jobId}`);
    toast('Access revoked');
    reloadEmployers();
  }

  return (
    <div>
      <div className="row between mb-1" style={{ flexWrap: 'wrap', gap: 10 }}>
        <h1 style={{ margin: 0 }}>🎓 {school?.name}</h1>
        {schools.length > 1 && (
          <select className="input" style={{ width: 'auto' }} value={activeSchool}
            onChange={(e) => setSchoolId(e.target.value)} aria-label="Select school">
            {schools.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
          </select>
        )}
      </div>

      <div className="tabs" role="tablist">
        {['overview', 'students', 'employers'].map((t) => (
          <button key={t} className={`tab ${tab === t ? 'active' : ''}`} onClick={() => setTab(t)}>
            {t[0].toUpperCase() + t.slice(1)}
          </button>
        ))}
      </div>

      {tab === 'overview' && stats && (
        <div className="stat-tiles">
          <div className="stat-tile"><div className="num">{stats.students}</div><div className="lbl">Affiliated students</div></div>
          <div className="stat-tile"><div className="num">{stats.verified_students}</div><div className="lbl">Verified</div></div>
          <div className="stat-tile"><div className="num">{stats.targeted_open_jobs}</div><div className="lbl">Jobs targeting your students</div></div>
          <div className="stat-tile"><div className="num">{stats.applications_30d}</div><div className="lbl">Student applications (30d)</div></div>
          <div className="stat-tile"><div className="num">{stats.upcoming_events}</div><div className="lbl">Upcoming events</div></div>
        </div>
      )}

      {tab === 'students' && (
        <>
          {students?.length === 0 && <Empty icon="🧑‍🎓">No students have claimed affiliation yet.</Empty>}
          {students?.map((s) => (
            <div key={s.id} className="card tight row">
              <Link to={`/profile/${s.id}`}><Avatar name={s.full_name} src={s.avatar_url} /></Link>
              <div className="stack" style={{ flex: 1 }}>
                <Link to={`/profile/${s.id}`} className="strong">{s.full_name}</Link>
                <span className="muted small">
                  {s.email} · {s.application_count} application{s.application_count === 1 ? '' : 's'} · joined {timeAgo(s.affiliated_at)}
                </span>
              </div>
              {s.verified
                ? (
                  <div className="btn-row">
                    <span className="badge green">✓ Verified</span>
                    <button className="btn ghost sm" onClick={() => setVerified(s.id, false)}>Revoke</button>
                  </div>
                )
                : <button className="btn sm" onClick={() => setVerified(s.id, true)}>Verify student</button>}
            </div>
          ))}
        </>
      )}

      {tab === 'employers' && (
        <>
          <p className="muted small">
            Jobs targeting your student pool. Revoking removes the job's visibility to your students.
          </p>
          {employers?.length === 0 && <Empty icon="🏢">No employers are targeting your school yet.</Empty>}
          {employers?.map((e) => (
            <div key={e.job_id} className="card tight row">
              <Avatar name={e.company_name} src={e.logo_url} square />
              <div className="stack" style={{ flex: 1 }}>
                <Link to={`/jobs/${e.job_id}`} className="strong">{e.title}</Link>
                <span className="muted small">
                  {e.company_name}
                  {e.verification_status !== 'verified' && ' · ⚠ unverified employer'}
                  {' · '}{e.applicant_count} applicants · {e.status}
                </span>
              </div>
              <button className="btn danger sm" onClick={() => revoke(e.job_id)}>Revoke access</button>
            </div>
          ))}
        </>
      )}
    </div>
  );
}

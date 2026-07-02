import { Link, useSearchParams } from 'react-router-dom';
import { get } from '../api.js';
import { Avatar, Empty, JobCard, Spinner, useFetch } from '../components.jsx';

export default function SearchResults() {
  const [params] = useSearchParams();
  const q = params.get('q') || '';
  const { data, loading } = useFetch(() => get(`/api/search?q=${encodeURIComponent(q)}`), [q]);

  if (loading) return <Spinner />;
  const total = ['people', 'companies', 'jobs', 'schools'].reduce((n, k) => n + (data?.[k]?.length || 0), 0);

  return (
    <div style={{ maxWidth: 720, margin: '0 auto' }}>
      <h1>Results for “{q}”</h1>
      {total === 0 && <Empty icon="🔍">Nothing found. Try different keywords.</Empty>}

      {data?.jobs?.length > 0 && (
        <>
          <h2>Jobs</h2>
          {data.jobs.map((j) => <JobCard key={j.id} job={{ ...j, company_id: j.company_id ?? j.id }} />)}
        </>
      )}
      {data?.people?.length > 0 && (
        <>
          <h2>People</h2>
          {data.people.map((p) => (
            <Link key={p.id} to={`/profile/${p.id}`} className="card tight row">
              <Avatar name={p.full_name} src={p.avatar_url} />
              <div className="stack">
                <span className="strong">{p.full_name}</span>
                <span className="muted small">{p.headline || p.role}{p.location && ` · ${p.location}`}</span>
              </div>
            </Link>
          ))}
        </>
      )}
      {data?.companies?.length > 0 && (
        <>
          <h2>Companies</h2>
          {data.companies.map((c) => (
            <Link key={c.id} to={`/companies/${c.id}`} className="card tight row">
              <Avatar name={c.name} src={c.logo_url} square />
              <div className="stack">
                <span className="strong">{c.name} {c.verification_status === 'verified' && '✓'}</span>
                <span className="muted small">{c.industry || 'Company'}</span>
              </div>
            </Link>
          ))}
        </>
      )}
      {data?.schools?.length > 0 && (
        <>
          <h2>Schools</h2>
          {data.schools.map((s) => (
            <div key={s.id} className="card tight row">
              <Avatar name={s.name} src={s.logo_url} square />
              <span className="strong">{s.name} {s.verified && '✓'}</span>
            </div>
          ))}
        </>
      )}
    </div>
  );
}

import { useEffect, useState } from 'react';
import { del, get, post } from '../api.js';
import { Empty, JobCard, Spinner, useDebounced, useFetch, useToast } from '../components.jsx';

const FILTER_DEFAULTS = {
  q: '', location: '', work_mode: '', employment_type: '', pay_min: '', posted_within_days: '', sort: 'relevance',
};

export default function Jobs() {
  const toast = useToast();
  const [filters, setFilters] = useState(FILTER_DEFAULTS);
  const [jobs, setJobs] = useState(null);
  const [loading, setLoading] = useState(true);
  const [savedIds, setSavedIds] = useState(new Set());
  const [tab, setTab] = useState('search');
  const debouncedQ = useDebounced(filters.q, 350);

  const { data: saved, reload: reloadSaved } = useFetch(() => get('/api/jobs/saved'), []);
  const { data: savedSearches, reload: reloadSearches } = useFetch(() => get('/api/search/saved'), []);

  useEffect(() => {
    setSavedIds(new Set((saved || []).map((j) => j.id)));
  }, [saved]);

  useEffect(() => {
    const params = new URLSearchParams();
    Object.entries({ ...filters, q: debouncedQ }).forEach(([k, v]) => v && params.set(k, v));
    setLoading(true);
    get(`/api/jobs/search?${params}`)
      .then((d) => setJobs(d.jobs))
      .catch(() => {})
      .finally(() => setLoading(false));
  }, [debouncedQ, filters.location, filters.work_mode, filters.employment_type,
      filters.pay_min, filters.posted_within_days, filters.sort]);

  async function toggleSave(job) {
    try {
      if (savedIds.has(job.id)) { await del(`/api/jobs/${job.id}/save`); }
      else { await post(`/api/jobs/${job.id}/save`); }
      reloadSaved();
    } catch (e) { toast(e.message, 'error'); }
  }

  async function saveThisSearch() {
    const name = window.prompt('Name this search (you\'ll get alerts for new matches):',
      filters.q || 'My job search');
    if (!name) return;
    try {
      await post('/api/search/saved', {
        name,
        query: filters.q,
        filters: {
          location: filters.location || undefined,
          work_mode: filters.work_mode || undefined,
          employment_type: filters.employment_type || undefined,
        },
      });
      toast('Search saved — alerts on');
      reloadSearches();
    } catch (e) { if (e.status !== 402) toast(e.message, 'error'); }
  }

  const set = (k) => (e) => setFilters((f) => ({ ...f, [k]: e.target.value }));

  return (
    <div>
      <div className="tabs" role="tablist">
        <button className={`tab ${tab === 'search' ? 'active' : ''}`} onClick={() => setTab('search')} role="tab">Search</button>
        <button className={`tab ${tab === 'saved' ? 'active' : ''}`} onClick={() => setTab('saved')} role="tab">
          Saved jobs ({saved?.length ?? 0})
        </button>
        <button className={`tab ${tab === 'alerts' ? 'active' : ''}`} onClick={() => setTab('alerts')} role="tab">
          Saved searches ({savedSearches?.length ?? 0})
        </button>
      </div>

      {tab === 'search' && (
        <div className="two-col">
          <aside className="card tight">
            <h3>Filters</h3>
            <div className="field">
              <label htmlFor="jq">Keywords</label>
              <input id="jq" className="input" placeholder="Title, skill, company…" value={filters.q} onChange={set('q')} />
            </div>
            <div className="field">
              <label htmlFor="jloc">Location</label>
              <input id="jloc" className="input" placeholder="City, state…" value={filters.location} onChange={set('location')} />
            </div>
            <div className="field">
              <label htmlFor="jmode">Work mode</label>
              <select id="jmode" className="input" value={filters.work_mode} onChange={set('work_mode')}>
                <option value="">Any</option>
                <option value="remote">Remote</option>
                <option value="hybrid">Hybrid</option>
                <option value="onsite">Onsite</option>
              </select>
            </div>
            <div className="field">
              <label htmlFor="jtype">Job type</label>
              <select id="jtype" className="input" value={filters.employment_type} onChange={set('employment_type')}>
                <option value="">Any</option>
                <option value="internship">Internship / Co-op</option>
                <option value="full_time">Full-time</option>
                <option value="part_time">Part-time</option>
                <option value="contract">Contract</option>
              </select>
            </div>
            <div className="field">
              <label htmlFor="jpay">Minimum pay</label>
              <input id="jpay" className="input" type="number" min="0" placeholder="e.g. 80000"
                value={filters.pay_min} onChange={set('pay_min')} />
            </div>
            <div className="field">
              <label htmlFor="jage">Posted within</label>
              <select id="jage" className="input" value={filters.posted_within_days} onChange={set('posted_within_days')}>
                <option value="">Any time</option>
                <option value="1">24 hours</option>
                <option value="7">Week</option>
                <option value="30">Month</option>
              </select>
            </div>
            <div className="btn-row">
              <button className="btn secondary sm" onClick={saveThisSearch}>🔔 Save search</button>
              <button className="btn ghost sm" onClick={() => setFilters(FILTER_DEFAULTS)}>Reset</button>
            </div>
          </aside>
          <div>
            <div className="row between mb-1">
              <span className="muted">{jobs ? `${jobs.length} open role${jobs.length === 1 ? '' : 's'}` : ''}</span>
              <select className="input" style={{ width: 'auto' }} value={filters.sort} onChange={set('sort')} aria-label="Sort results">
                <option value="relevance">Most relevant</option>
                <option value="newest">Newest</option>
                <option value="pay">Highest pay</option>
              </select>
            </div>
            {loading && <Spinner />}
            {!loading && jobs?.length === 0 && <Empty icon="🔍">No jobs match these filters. Try widening your search.</Empty>}
            {jobs?.map((j) => (
              <JobCard key={j.id} job={j} onSave={toggleSave} saved={savedIds.has(j.id)} />
            ))}
          </div>
        </div>
      )}

      {tab === 'saved' && (
        <div>
          {saved?.length === 0 && <Empty icon="⭐">No saved jobs yet. Star jobs you like to keep them here.</Empty>}
          {saved?.map((j) => <JobCard key={j.id} job={j} onSave={toggleSave} saved />)}
        </div>
      )}

      {tab === 'alerts' && (
        <div>
          {savedSearches?.length === 0 && (
            <Empty icon="🔔">No saved searches. Save one from the Search tab to get alerts when matching jobs are posted.</Empty>
          )}
          {savedSearches?.map((s) => (
            <div key={s.id} className="card tight row between">
              <div className="stack">
                <span className="strong">{s.name}</span>
                <span className="muted small">
                  {s.query ? `"${s.query}"` : 'All jobs'}
                  {Object.entries(s.filters || {}).filter(([, v]) => v).map(([k, v]) => ` · ${v}`).join('')}
                </span>
              </div>
              <div className="btn-row">
                <button className="btn ghost sm" onClick={async () => {
                  await post(`/api/search/saved/${s.id}/alerts?enabled=${!s.alerts_enabled}`);
                  reloadSearches();
                }}>
                  {s.alerts_enabled ? '🔔 Alerts on' : '🔕 Alerts off'}
                </button>
                <button className="btn danger sm" onClick={async () => {
                  await del(`/api/search/saved/${s.id}`); reloadSearches();
                }}>Delete</button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

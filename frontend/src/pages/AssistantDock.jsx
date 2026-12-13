import { useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { post } from '../api.js';
import { useAuth } from '../auth.jsx';
import { Avatar, payRange } from '../components.jsx';

const HISTORY_TURNS = 10;

// Persistent AI assistant surface: floating dock available on every page.
export default function AssistantDock() {
  const { me } = useAuth();
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);
  const [messages, setMessages] = useState([
    { from: 'ai', text: "Hi! I'm Recruit AI. Ask me to find jobs, check your applications, or improve your profile.",
      suggestions: ['Recommend jobs for me', 'Show my applications', 'Find remote internships'] },
  ]);
  const [input, setInput] = useState('');
  const [busy, setBusy] = useState(false);
  const bodyRef = useRef(null);

  useEffect(() => {
    bodyRef.current?.scrollTo({ top: bodyRef.current.scrollHeight, behavior: 'smooth' });
  }, [messages, open]);

  if (!me) return null;

  async function send(text) {
    const message = (text ?? input).trim();
    if (!message || busy) return;
    setInput('');
    // Last few turns give the assistant context for follow-ups ("only the remote ones").
    const history = messages.slice(-HISTORY_TURNS).map((m) => ({
      role: m.from === 'me' ? 'user' : 'assistant',
      content: (m.text + (m.jobs?.length
        ? `\n[Job cards shown: ${m.jobs.map((j) => `${j.title} at ${j.company_name}`).join('; ')}]`
        : '')).slice(0, 4000),
    }));
    setMessages((m) => [...m, { from: 'me', text: message }]);
    setBusy(true);
    try {
      const res = await post('/api/recommendations/assistant/chat', { message, history });
      setMessages((m) => [...m, { from: 'ai', text: res.reply, jobs: res.jobs, suggestions: res.suggestions }]);
    } catch (e) {
      setMessages((m) => [...m, { from: 'ai', text: `Sorry — ${e.message}` }]);
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      {open && (
        <div className="assistant-panel" role="dialog" aria-label="Recruit AI assistant">
          <div className="assistant-head">
            <span className="logo-badge" style={{ width: 26, height: 26, fontSize: '.9rem' }}>R</span>
            <strong>Recruit AI</strong>
            <span className="badge green" style={{ marginLeft: 'auto' }}>beta</span>
          </div>
          <div className="assistant-body" ref={bodyRef}>
            {messages.map((m, i) => (
              <div key={i}>
                <div className={`msg ${m.from === 'me' ? 'mine' : 'theirs'}`}
                  style={{ whiteSpace: 'pre-wrap', maxWidth: '90%' }}>
                  {m.text}
                </div>
                {m.jobs?.map((j) => (
                  <button key={j.id} className="assistant-jobcard row mt-1" style={{ width: '100%', cursor: 'pointer', background: 'none' }}
                    onClick={() => { setOpen(false); navigate(`/jobs/${j.id}`); }}>
                    <Avatar name={j.company_name} src={j.logo_url} size="sm" square />
                    <span className="stack" style={{ textAlign: 'left' }}>
                      <span className="strong">{j.title}</span>
                      <span className="muted small">
                        {j.company_name}{payRange(j) ? ` · ${payRange(j)}` : ''}
                        {j.score != null ? ` · ${Math.round(j.score * 100)}% match` : ''}
                      </span>
                    </span>
                  </button>
                ))}
                {m.suggestions && (
                  <div className="btn-row mt-1">
                    {m.suggestions.map((s) => (
                      <button key={s} className="assistant-suggestion" onClick={() => send(s)}>{s}</button>
                    ))}
                  </div>
                )}
              </div>
            ))}
            {busy && <div className="typing-dots">Recruit AI is thinking…</div>}
          </div>
          <div className="row" style={{ padding: 10, borderTop: '1px solid var(--gray-200)' }}>
            <input className="input" placeholder="Ask about jobs…" value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && send()}
              aria-label="Message Recruit AI" />
            <button className="btn sm" onClick={() => send()} disabled={busy || !input.trim()}>➤</button>
          </div>
        </div>
      )}
      <button className="assistant-fab" onClick={() => setOpen((o) => !o)}
        aria-label={open ? 'Close AI assistant' : 'Open AI assistant'}>
        {open ? '✕' : '✨'}
      </button>
    </>
  );
}

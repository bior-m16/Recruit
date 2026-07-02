import { useEffect, useRef, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { get, post } from '../api.js';
import { useAuth } from '../auth.jsx';
import { Avatar, Empty, Spinner, timeAgo, useFetch } from '../components.jsx';
import { useWs } from '../ws.jsx';

export default function Messages() {
  const { me } = useAuth();
  const ws = useWs();
  const [params, setParams] = useSearchParams();
  const activeId = params.get('c');
  const [tab, setTab] = useState('inbox');
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState('');
  const [typing, setTyping] = useState(false);
  const threadRef = useRef(null);
  const typingTimer = useRef(null);
  const lastTypingSent = useRef(0);

  const { data: convs, loading, reload: reloadConvs } = useFetch(() => get('/api/conversations'), []);

  const allConvs = [...(convs?.inbox || []), ...(convs?.requests || [])];
  const active = allConvs.find((c) => c.id === activeId);

  // Load + mark thread read when selected.
  useEffect(() => {
    if (!activeId) return;
    get(`/api/conversations/${activeId}/messages`).then(setMessages).catch(() => {});
    post(`/api/conversations/${activeId}/read`).catch(() => {});
    ws.setUnread((u) => ({ ...u, messages: 0 }));
  }, [activeId]);

  // Live events.
  useEffect(() => {
    const offNew = ws.subscribe('message.new', (evt) => {
      if (evt.message.conversation_id === activeId) {
        setMessages((m) => (m.some((x) => x.id === evt.message.id) ? m : [...m, evt.message]));
        setTyping(false);
        if (evt.message.sender_id !== me.id) post(`/api/conversations/${activeId}/read`).catch(() => {});
      }
      reloadConvs();
    });
    const offRead = ws.subscribe('message.read', (evt) => {
      if (evt.conversation_id === activeId) {
        setMessages((m) => m.map((x) => (x.sender_id === me.id ? { ...x, read_at: x.read_at || new Date().toISOString() } : x)));
      }
    });
    const offTyping = ws.subscribe('typing', (evt) => {
      if (evt.conversation_id === activeId) {
        setTyping(true);
        clearTimeout(typingTimer.current);
        typingTimer.current = setTimeout(() => setTyping(false), 2500);
      }
    });
    return () => { offNew(); offRead(); offTyping(); };
  }, [activeId, me.id]);

  useEffect(() => {
    threadRef.current?.scrollTo({ top: threadRef.current.scrollHeight });
  }, [messages, typing]);

  function onInputChange(e) {
    setInput(e.target.value);
    const now = Date.now();
    if (activeId && now - lastTypingSent.current > 1500) {
      ws.send({ type: 'typing', conversation_id: activeId });
      lastTypingSent.current = now;
    }
  }

  async function send() {
    if (!input.trim() || !activeId) return;
    const content = input;
    setInput('');
    const msg = await post(`/api/conversations/${activeId}/messages`, { content });
    setMessages((m) => (m.some((x) => x.id === msg.id) ? m : [...m, msg]));
    reloadConvs();
  }

  if (loading) return <Spinner />;

  const list = tab === 'inbox' ? convs.inbox : convs.requests;

  return (
    <div className="two-col">
      <aside className="card tight" style={{ maxHeight: '75vh', overflowY: 'auto' }}>
        <div className="tabs">
          <button className={`tab ${tab === 'inbox' ? 'active' : ''}`} onClick={() => setTab('inbox')}>
            Inbox ({convs.inbox.length})
          </button>
          <button className={`tab ${tab === 'requests' ? 'active' : ''}`} onClick={() => setTab('requests')}>
            Requests ({convs.requests.length})
          </button>
        </div>
        {list.length === 0 && (
          <Empty icon="💬">{tab === 'inbox' ? 'No conversations yet. Message someone from their profile.' : 'No message requests.'}</Empty>
        )}
        {list.map((c) => (
          <button key={c.id} className={`conv-item ${c.id === activeId ? 'active' : ''}`}
            onClick={() => setParams({ c: c.id })}>
            <Avatar name={c.other_name} src={c.other_avatar} />
            <div className="stack" style={{ flex: 1 }}>
              <span className="row between">
                <span className="strong">{c.other_name}</span>
                <span className="muted small">{timeAgo(c.last_message_at)}</span>
              </span>
              <span className="muted small clamp-2">
                {String(c.last_sender_id) === String(me.id) ? 'You: ' : ''}{c.last_message}
              </span>
            </div>
            {Number(c.unread_count) > 0 && <span className="nav-badge" style={{ position: 'static' }}>{c.unread_count}</span>}
          </button>
        ))}
      </aside>

      <section className="card" aria-live="polite">
        {!active && <Empty icon="✉️">Select a conversation.</Empty>}
        {active && (
          <>
            <div className="row" style={{ borderBottom: '1px solid var(--gray-200)', paddingBottom: 10 }}>
              <Avatar name={active.other_name} src={active.other_avatar} />
              <div className="stack">
                <span className="strong">{active.other_name}</span>
                <span className="muted small">{active.other_headline || active.other_role}</span>
              </div>
              {!active.connected && <span className="badge amber" style={{ marginLeft: 'auto' }}>Not connected</span>}
            </div>
            <div className="msg-thread" ref={threadRef}>
              {messages.map((m) => (
                <div key={m.id} className={`msg ${String(m.sender_id) === String(me.id) ? 'mine' : 'theirs'}`}>
                  {m.content}
                  <div className="meta">
                    {new Date(m.sent_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                    {String(m.sender_id) === String(me.id) && (m.read_at ? ' · ✓✓ read' : ' · ✓ sent')}
                  </div>
                </div>
              ))}
              {typing && <div className="typing-dots">{active.other_name} is typing…</div>}
            </div>
            <div className="row">
              <input className="input" placeholder="Write a message…" value={input}
                onChange={onInputChange}
                onKeyDown={(e) => e.key === 'Enter' && send()}
                aria-label="Message text" />
              <button className="btn" onClick={send} disabled={!input.trim()}>Send</button>
            </div>
          </>
        )}
      </section>
    </div>
  );
}

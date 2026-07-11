import { createContext, useContext, useEffect, useRef, useState } from 'react';
import { API_BASE, getTokens } from './api.js';
import { useAuth } from './auth.jsx';

// One WebSocket for the whole app (messages, read receipts, typing,
// notifications). Components subscribe to event types; reconnects with
// backoff when the connection drops.
const WsContext = createContext(null);

export function WsProvider({ children }) {
  const { me } = useAuth();
  const listenersRef = useRef(new Map()); // type -> Set<fn>
  const wsRef = useRef(null);
  const [unread, setUnread] = useState({ notifications: 0, messages: 0 });

  useEffect(() => {
    if (!me) return undefined;
    let closed = false;
    let retryMs = 1000;

    function connect() {
      const { access_token } = getTokens();
      if (!access_token || closed) return;
      // Same-origin in dev (Vite proxies /ws); cross-origin to the deployed
      // backend when VITE_API_BASE is set.
      const wsBase = API_BASE
        ? API_BASE.replace(/^http/, 'ws')
        : `${window.location.protocol === 'https:' ? 'wss' : 'ws'}://${window.location.host}`;
      const ws = new WebSocket(`${wsBase}/ws?token=${access_token}`);
      wsRef.current = ws;
      ws.onopen = () => { retryMs = 1000; };
      ws.onmessage = (evt) => {
        let event;
        try { event = JSON.parse(evt.data); } catch { return; }
        if (event.type === 'notification.new') {
          setUnread((u) => ({ ...u, notifications: u.notifications + 1 }));
        }
        if (event.type === 'message.new' && event.message?.sender_id !== me.id) {
          setUnread((u) => ({ ...u, messages: u.messages + 1 }));
        }
        (listenersRef.current.get(event.type) || []).forEach((fn) => fn(event));
      };
      ws.onclose = () => {
        if (!closed) {
          setTimeout(connect, retryMs);
          retryMs = Math.min(retryMs * 2, 15000);
        }
      };
    }
    connect();
    return () => { closed = true; wsRef.current?.close(); };
  }, [me?.id]);

  const value = {
    unread,
    setUnread,
    send: (frame) => {
      if (wsRef.current?.readyState === WebSocket.OPEN) {
        wsRef.current.send(JSON.stringify(frame));
      }
    },
    subscribe: (type, fn) => {
      if (!listenersRef.current.has(type)) listenersRef.current.set(type, new Set());
      listenersRef.current.get(type).add(fn);
      return () => listenersRef.current.get(type)?.delete(fn);
    },
  };

  return <WsContext.Provider value={value}>{children}</WsContext.Provider>;
}

export function useWs() {
  return useContext(WsContext);
}

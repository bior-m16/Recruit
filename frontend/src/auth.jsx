import { createContext, useCallback, useContext, useEffect, useState } from 'react';
import { api, clearTokens, getTokens, post, setTokens } from './api.js';

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [me, setMe] = useState(null);
  const [loading, setLoading] = useState(true);

  const refreshMe = useCallback(async () => {
    if (!getTokens().access_token) { setMe(null); setLoading(false); return; }
    try { setMe(await api('/api/auth/me')); }
    catch { setMe(null); clearTokens(); }
    finally { setLoading(false); }
  }, []);

  useEffect(() => { refreshMe(); }, [refreshMe]);

  const login = useCallback(async (email, password) => {
    const tokens = await post('/api/auth/login', { email, password });
    setTokens(tokens);
    await refreshMe();
  }, [refreshMe]);

  const logout = useCallback(() => {
    clearTokens();
    setMe(null);
  }, []);

  return (
    <AuthContext.Provider value={{ me, loading, login, logout, refreshMe }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  return useContext(AuthContext);
}

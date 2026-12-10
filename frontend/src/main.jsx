import React from 'react';
import { createRoot } from 'react-dom/client';
import { BrowserRouter } from 'react-router-dom';
import App from './App.jsx';
import { AuthProvider } from './auth.jsx';
import { ToastProvider } from './components.jsx';
import { WsProvider } from './ws.jsx';
import '@fontsource-variable/inter';
import './styles.css';

createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <BrowserRouter>
      <AuthProvider>
        <WsProvider>
          <ToastProvider>
            <App />
          </ToastProvider>
        </WsProvider>
      </AuthProvider>
    </BrowserRouter>
  </React.StrictMode>,
);

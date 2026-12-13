import { useEffect, useState } from 'react';
import { Navigate, Route, Routes, useNavigate } from 'react-router-dom';
import { setUpgradeHandler } from './api.js';
import { useAuth } from './auth.jsx';
import { Modal, Spinner } from './components.jsx';
import Layout from './Layout.jsx';

import Login from './pages/Login.jsx';
import Signup from './pages/Signup.jsx';
import VerifyEmail from './pages/VerifyEmail.jsx';
import ForgotPassword from './pages/ForgotPassword.jsx';
import ResetPassword from './pages/ResetPassword.jsx';
import Feed from './pages/Feed.jsx';
import PostDetail from './pages/PostDetail.jsx';
import Jobs from './pages/Jobs.jsx';
import JobDetail from './pages/JobDetail.jsx';
import Applications from './pages/Applications.jsx';
import Profile from './pages/Profile.jsx';
import Network from './pages/Network.jsx';
import Messages from './pages/Messages.jsx';
import Events from './pages/Events.jsx';
import EventDetail from './pages/EventDetail.jsx';
import Notifications from './pages/Notifications.jsx';
import CompanyPage from './pages/CompanyPage.jsx';
import EmployerDashboard from './pages/EmployerDashboard.jsx';
import SchoolAdmin from './pages/SchoolAdmin.jsx';
import Admin from './pages/Admin.jsx';
import SearchResults from './pages/SearchResults.jsx';
import Settings from './pages/Settings.jsx';
import Upgrade from './pages/Upgrade.jsx';

function UpgradeInterceptor() {
  const [prompt, setPrompt] = useState(null);
  const navigate = useNavigate();
  useEffect(() => {
    setUpgradeHandler((detail) => setPrompt(detail?.message || 'This feature requires Premium.'));
    return () => setUpgradeHandler(null);
  }, []);
  if (!prompt) return null;
  return (
    <Modal title="Premium feature" onClose={() => setPrompt(null)}>
      <p>{prompt}</p>
      <div className="btn-row mt-2">
        <button className="btn" onClick={() => { setPrompt(null); navigate('/upgrade'); }}>
          See Premium plans
        </button>
        <button className="btn ghost" onClick={() => setPrompt(null)}>Not now</button>
      </div>
    </Modal>
  );
}

function Protected({ children, roles }) {
  const { me, loading } = useAuth();
  if (loading) return <Spinner />;
  if (!me) return <Navigate to="/login" replace />;
  if (roles && !roles.includes(me.role)) return <Navigate to="/" replace />;
  return <Layout>{children}</Layout>;
}

export default function App() {
  return (
    <>
      <UpgradeInterceptor />
      <Routes>
        <Route path="/login" element={<Login />} />
        <Route path="/signup" element={<Signup />} />
        <Route path="/verify-email" element={<VerifyEmail />} />
        <Route path="/forgot-password" element={<ForgotPassword />} />
        <Route path="/reset-password" element={<ResetPassword />} />

        <Route path="/" element={<Protected><Feed /></Protected>} />
        <Route path="/posts/:id" element={<Protected><PostDetail /></Protected>} />
        <Route path="/jobs" element={<Protected><Jobs /></Protected>} />
        <Route path="/jobs/:id" element={<Protected><JobDetail /></Protected>} />
        <Route path="/applications" element={<Protected><Applications /></Protected>} />
        <Route path="/profile/:id" element={<Protected><Profile /></Protected>} />
        <Route path="/network" element={<Protected><Network /></Protected>} />
        <Route path="/messages" element={<Protected><Messages /></Protected>} />
        <Route path="/events" element={<Protected><Events /></Protected>} />
        <Route path="/events/:id" element={<Protected><EventDetail /></Protected>} />
        <Route path="/notifications" element={<Protected><Notifications /></Protected>} />
        <Route path="/companies/:id" element={<Protected><CompanyPage /></Protected>} />
        <Route path="/search" element={<Protected><SearchResults /></Protected>} />
        <Route path="/settings" element={<Protected><Settings /></Protected>} />
        <Route path="/upgrade" element={<Protected><Upgrade /></Protected>} />
        <Route path="/employer" element={
          <Protected roles={['employer', 'platform_admin']}><EmployerDashboard /></Protected>} />
        <Route path="/school" element={
          <Protected roles={['school_admin', 'platform_admin']}><SchoolAdmin /></Protected>} />
        <Route path="/admin" element={
          <Protected roles={['platform_admin']}><Admin /></Protected>} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </>
  );
}

import { BrowserRouter as Router, Routes, Route, Navigate } from 'react-router-dom';

import Login      from './pages/login';
import Dashboard  from './pages/dashboard';
import Monitoring from './pages/monitoring';
import Control    from './pages/control';
import Alerts     from './pages/alerts';
import History    from './pages/history';
import Admin      from './pages/admin';
import Logs       from './pages/logs';

import Sidebar from './components/layout/sidebar';
import Header  from './components/layout/header';

import { AuthProvider, useAuth } from './context/AuthContext';
import { AppProvider  } from './context/AppContext';
import { ToastProvider } from './context/ToastContext';
import { I18nProvider, useI18n } from './context/I18nContext';

import bgMap from './assets/land2.jpg';

function AppLayout() {
  return (
    <div className="agri-shell flex min-h-screen text-slate-900 antialiased font-sans bg-[#f2f1ea]">
      <Sidebar />
      <div 
        className="flex-1 flex flex-col min-w-0 overflow-hidden relative"
      >
        <div
          className="absolute inset-0 -z-10"
          style={{
            backgroundImage: `radial-gradient(1100px 700px at 18% 4%, rgba(16,185,129,0.30), transparent 58%),
                              radial-gradient(900px 620px at 82% 20%, rgba(45,212,191,0.18), transparent 54%),
                              radial-gradient(900px 720px at 48% 98%, rgba(245,158,11,0.16), transparent 60%),
                              linear-gradient(135deg, rgba(255,255,255,0.72), rgba(236,253,245,0.30)),
                              url(${bgMap})`,
            backgroundSize: 'cover',
            backgroundPosition: 'center',
          }}
        />
        <div className="premium-noise absolute inset-0 -z-10" />
        <Header />
        <main className="flex-1 p-5 lg:p-8 w-full mx-auto">
          <Routes>
            <Route path="dashboard"  element={<Dashboard />}  />
            <Route path="monitoring" element={<Monitoring />} />
            <Route path="control"    element={<Control />}    />
            <Route path="alerts"     element={<Alerts />}     />
            <Route path="history"    element={<History />}    />
            <Route path="admin"      element={<Admin />}      />
            <Route path="logs"       element={<Logs />}       />
          </Routes>
        </main>
      </div>
    </div>
  );
}

function ProtectedRoute({ children }) {
  const { isAuthenticated, loading } = useAuth();
  const { t } = useI18n();

  if (loading) {
    return (
      <div className="flex items-center justify-center h-screen bg-slate-50">
        <div className="h-10 w-10 border-[3px] border-emerald-600 border-t-transparent rounded-full animate-spin" />
        <span className="sr-only">{t('app.loading')}</span>
      </div>
    );
  }

  if (!isAuthenticated) {
    return <Navigate to="/" replace />;
  }

  return children;
}

function AppRoutes() {
  const { loading } = useAuth();
  const { t } = useI18n();

  if (loading) {
    return (
      <div className="flex items-center justify-center h-screen bg-slate-50">
        <div className="h-10 w-10 border-[3px] border-emerald-600 border-t-transparent rounded-full animate-spin" />
        <span className="sr-only">{t('app.loading')}</span>
      </div>
    );
  }

  return (
    <Routes>
      <Route path="/"   element={<Login />}     />
      <Route path="/*"  element={
        <ProtectedRoute>
          <AppLayout />
        </ProtectedRoute>
      } />
    </Routes>
  );
}

export default function App() {
  return (
    <Router>
      <I18nProvider>
        <AuthProvider>
          <AppProvider>
            <ToastProvider>
              <AppRoutes />
            </ToastProvider>
          </AppProvider>
        </AuthProvider>
      </I18nProvider>
    </Router>
  );
}

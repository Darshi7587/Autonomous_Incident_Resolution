import React, { useState } from 'react';
import { NavLink, Outlet } from 'react-router-dom';
import {
  LayoutDashboard,
  Server,
  AlertOctagon,
  Cpu,
  Bot,
  Network,
  ShieldCheck,
  BookOpen,
  FileText,
  Layers,
  Radio,
  Flame,
  CheckCircle2,
  AlertTriangle,
  LogIn,
  LogOut,
  Lock,
  BrainCircuit,
  Activity
} from 'lucide-react';
import { useApp } from '../context/AppContext';

const NAV_SECTIONS = [
  {
    title: 'Operations Core',
    items: [
      { path: '/', label: 'Command Center', icon: LayoutDashboard },
      { path: '/topology', label: 'Infrastructure Twin', icon: Network },
      { path: '/service-intelligence', label: 'Service Intelligence', icon: Layers },
      { path: '/predictive', label: 'Predictive Intelligence', icon: BrainCircuit }
    ]
  },
  {
    title: 'Incident & Recovery',
    items: [
      { path: '/incidents', label: 'Incident Operations', icon: AlertOctagon },
      { path: '/intelligence', label: 'Recovery Loop & RCA', icon: Cpu },
      { path: '/remediation', label: 'Autonomous Recovery', icon: ShieldCheck },
      { path: '/agents', label: 'Multi-Agent Graph', icon: Bot }
    ]
  },
  {
    title: 'Observability & Fleet',
    items: [
      { path: '/observability', label: 'Observability Explorer', icon: Activity },
      { path: '/infrastructure', label: 'Infrastructure Discovery', icon: Server },
      { path: '/knowledge', label: 'Knowledge & Learning', icon: BookOpen },
      { path: '/chaos', label: 'Failure Lab (Demo)', icon: Flame }
    ]
  },
  {
    title: 'Administration',
    items: [
      { path: '/audit', label: 'Audit Trail', icon: FileText },
      { path: '/integrations', label: 'Admin & Integrations', icon: Lock }
    ]
  }
];

export default function MainLayout() {
  const {
    wsConnected,
    notifications,
    integrationsHealth,
    currentUser,
    loginUser,
    logoutUser
  } = useApp();

  const [showLoginModal, setShowLoginModal] = useState(false);
  const [username, setUsername] = useState('admin');
  const [password, setPassword] = useState('');
  const [authError, setAuthError] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const handleLogin = async (e) => {
    e.preventDefault();
    setAuthError('');
    setSubmitting(true);
    try {
      await loginUser(username, password);
      setShowLoginModal(false);
      setPassword('');
    } catch (err) {
      setAuthError(err.response?.data?.detail || 'Authentication failed');
    } finally {
      setSubmitting(false);
    }
  };

  const getHealthDot = (id) => {
    const item = integrationsHealth.find((i) => i.id === id);
    if (!item) return 'bg-slate-500';
    return item.connected ? 'bg-emerald-400' : 'bg-amber-400';
  };

  const getHealthText = (id) => {
    const item = integrationsHealth.find((i) => i.id === id);
    if (!item) return 'Checking';
    return item.status;
  };

  const initials = (currentUser?.username || 'OP').slice(0, 2).toUpperCase();

  return (
    <div className="flex h-screen bg-[#0B0F19] text-slate-100 overflow-hidden font-sans">
      {/* Sidebar Navigation */}
      <aside className="w-64 bg-[#0E1322] border-r border-slate-800/80 flex flex-col z-20 select-none">
        <div className="h-16 flex items-center px-6 border-b border-slate-800/80 gap-3">
          <div className="w-9 h-9 rounded-lg bg-gradient-to-br from-blue-600 via-indigo-600 to-cyan-500 flex items-center justify-center shadow-lg shadow-blue-500/20">
            <Radio className="w-5 h-5 text-white animate-pulse" />
          </div>
          <div>
            <span className="font-bold text-lg tracking-wider bg-gradient-to-r from-blue-400 via-cyan-300 to-indigo-300 bg-clip-text text-transparent">
              NEXUS AI
            </span>
            <div className="text-[10px] tracking-widest text-slate-400 font-mono">AUTONOMOUS AIOPS</div>
          </div>
        </div>

        <nav className="flex-1 overflow-y-auto py-3 px-3 space-y-4">
          {NAV_SECTIONS.map((sec) => (
            <div key={sec.title} className="space-y-1">
              <div className="px-3 text-[10px] font-mono uppercase tracking-widest text-slate-500">
                {sec.title}
              </div>
              {sec.items.map((item) => {
                const Icon = item.icon;
                return (
                  <NavLink
                    key={item.path}
                    to={item.path}
                    end={item.path === '/'}
                    className={({ isActive }) =>
                      `flex items-center gap-3 px-3 py-2 rounded-lg text-xs font-medium transition-all duration-150 ${
                        isActive
                          ? 'bg-blue-600/15 text-blue-400 border border-blue-500/30 shadow-sm shadow-blue-500/10'
                          : 'text-slate-400 hover:text-slate-200 hover:bg-slate-800/50'
                      }`
                    }
                  >
                    <Icon className="w-4 h-4 flex-shrink-0" />
                    <span className="truncate">{item.label}</span>
                  </NavLink>
                );
              })}
            </div>
          ))}
        </nav>

        <div className="p-4 border-t border-slate-800/80 bg-slate-900/40">
          <div className="flex items-center justify-between text-xs mb-2">
            <span className="text-slate-400">WebSocket Stream</span>
            <span className="flex items-center gap-1.5 font-mono text-[11px]">
              <span
                className={`w-2 h-2 rounded-full ${
                  wsConnected ? 'bg-emerald-400 animate-pulse' : 'bg-rose-500'
                }`}
              />
              <span className={wsConnected ? 'text-emerald-400' : 'text-rose-400'}>
                {wsConnected ? 'LIVE' : 'RECONNECTING'}
              </span>
            </span>
          </div>
          <div className="text-[11px] text-slate-500 font-mono truncate">
            RIO Engine: 19 Stages Active
          </div>
        </div>
      </aside>

      {/* Main Content Area */}
      <div className="flex-1 flex flex-col min-w-0 overflow-hidden">
        <header className="h-16 bg-[#0E1322]/80 backdrop-blur-md border-b border-slate-800/80 px-8 flex items-center justify-between z-10">
          <div className="flex items-center gap-4">
            <div className="flex items-center gap-2 px-3 py-1 bg-slate-800/60 rounded-full border border-slate-700/60 text-xs font-mono text-slate-300">
              <span className={`w-2 h-2 rounded-full ${wsConnected ? 'bg-cyan-400 animate-ping' : 'bg-amber-400'}`} />
              <span>Real-Time Observability Engine</span>
            </div>
            <div className="hidden lg:flex items-center gap-3 text-xs text-slate-400 font-mono">
              <span className="flex items-center gap-1.5">
                <span className={`w-1.5 h-1.5 rounded-full ${getHealthDot('prometheus')}`} />
                Prometheus: {getHealthText('prometheus')}
              </span>
              <span className="flex items-center gap-1.5">
                <span className={`w-1.5 h-1.5 rounded-full ${getHealthDot('loki')}`} />
                Loki: {getHealthText('loki')}
              </span>
              <span className="flex items-center gap-1.5">
                <span className={`w-1.5 h-1.5 rounded-full ${getHealthDot('docker')}`} />
                Docker: {getHealthText('docker')}
              </span>
            </div>
          </div>

          <div className="flex items-center gap-3">
            <div className="text-right">
              <div className="text-sm font-semibold text-slate-200">{currentUser.username}</div>
              <div className="text-[11px] text-blue-400 font-mono uppercase">
                {currentUser.role} {currentUser.authenticated ? '• JWT' : '• Dev Session'}
              </div>
            </div>
            <div className="w-9 h-9 rounded-full bg-gradient-to-tr from-blue-600 to-indigo-600 flex items-center justify-center font-bold text-sm text-white shadow-md border border-slate-700">
              {initials}
            </div>
            {currentUser.authenticated ? (
              <button
                onClick={logoutUser}
                title="Sign Out"
                className="p-2 rounded-lg bg-slate-800/80 hover:bg-slate-700 border border-slate-700 text-slate-300 text-xs"
              >
                <LogOut className="w-4 h-4" />
              </button>
            ) : (
              <button
                onClick={() => setShowLoginModal(true)}
                className="px-3 py-1.5 rounded-lg bg-blue-600/20 hover:bg-blue-600/30 border border-blue-500/30 text-blue-300 text-xs font-medium flex items-center gap-1.5"
              >
                <LogIn className="w-3.5 h-3.5" /> Sign In
              </button>
            )}
          </div>
        </header>

        <main className="flex-1 overflow-y-auto p-8 relative">
          <Outlet />

          <div className="fixed bottom-6 right-6 z-50 flex flex-col gap-2 max-w-sm pointer-events-none">
            {notifications.map((notif) => (
              <div
                key={notif.id}
                className={`pointer-events-auto p-4 rounded-xl border backdrop-blur-lg shadow-xl transition-all duration-300 flex items-start gap-3 ${
                  notif.type === 'danger'
                    ? 'bg-rose-950/80 border-rose-800/80 text-rose-200'
                    : notif.type === 'success'
                    ? 'bg-emerald-950/80 border-emerald-800/80 text-emerald-200'
                    : 'bg-slate-900/90 border-slate-700 text-slate-200'
                }`}
              >
                {notif.type === 'danger' ? (
                  <AlertTriangle className="w-5 h-5 text-rose-400 flex-shrink-0 mt-0.5" />
                ) : notif.type === 'success' ? (
                  <CheckCircle2 className="w-5 h-5 text-emerald-400 flex-shrink-0 mt-0.5" />
                ) : (
                  <Radio className="w-5 h-5 text-blue-400 flex-shrink-0 mt-0.5" />
                )}
                <div>
                  <div className="font-semibold text-xs tracking-wide">{notif.title}</div>
                  <div className="text-xs text-slate-300 mt-0.5">{notif.message}</div>
                  <div className="text-[10px] text-slate-400 mt-1 font-mono">{notif.timestamp}</div>
                </div>
              </div>
            ))}
          </div>
        </main>
      </div>

      {/* JWT Login Modal */}
      {showLoginModal && (
        <div className="fixed inset-0 z-50 bg-black/70 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="nexus-card p-6 max-w-sm w-full space-y-4">
            <div className="flex items-center justify-between pb-3 border-b border-slate-800">
              <h3 className="text-sm font-bold text-slate-100 flex items-center gap-2">
                <Lock className="w-4 h-4 text-blue-400" /> Operator Authentication (JWT)
              </h3>
              <button
                onClick={() => setShowLoginModal(false)}
                className="text-slate-400 hover:text-white text-xs px-2 py-1 rounded bg-slate-800"
              >
                ✕
              </button>
            </div>
            <form onSubmit={handleLogin} className="space-y-3 text-xs">
              <div>
                <label className="text-slate-400 block mb-1">Username</label>
                <input
                  type="text"
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  className="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-slate-200 focus:outline-none focus:border-blue-500"
                  required
                />
              </div>
              <div>
                <label className="text-slate-400 block mb-1">Password</label>
                <input
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Default: nexus_admin_2026"
                  className="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-slate-200 focus:outline-none focus:border-blue-500"
                  required
                />
              </div>
              {authError && (
                <div className="p-2 rounded bg-rose-500/10 border border-rose-500/30 text-rose-300">
                  {authError}
                </div>
              )}
              <button
                type="submit"
                disabled={submitting}
                className="w-full py-2 rounded-lg bg-blue-600 hover:bg-blue-500 text-white font-semibold transition-all disabled:opacity-50"
              >
                {submitting ? 'Authenticating...' : 'Authenticate & Issue JWT'}
              </button>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}

import React, { useState, useEffect } from 'react';
import {
  Cpu,
  Activity,
  RefreshCw,
  ShieldAlert,
  Plus,
  Trash2,
  Terminal,
  Clock
} from 'lucide-react';
import {
  ResponsiveContainer,
  AreaChart,
  Area,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid
} from 'recharts';
import { nexusApi } from '../services/api';
import { useApp } from '../context/AppContext';

export default function ApplicationExplorer() {
  const [processes, setProcesses] = useState([]);
  const [services, setServices] = useState([]);
  const [watched, setWatched] = useState([]);
  const [selectedProcess, setSelectedProcess] = useState(null);
  const [history, setHistory] = useState([]);
  const [sortBy, setSortBy] = useState('cpu_percent');
  const [loading, setLoading] = useState(true);
  const [newAppName, setNewAppName] = useState('');
  const [newHostName, setNewHostName] = useState('');
  const { addNotification } = useApp();

  const fetchAll = async () => {
    try {
      const [pRes, sRes, wRes] = await Promise.all([
        nexusApi.getProcesses(40, sortBy),
        nexusApi.getServices(50),
        nexusApi.getWatchedApps()
      ]);
      const plist = pRes.data?.processes || [];
      setProcesses(plist);
      setServices(sRes.data?.services || []);
      setWatched(wRes.data?.watched_applications || []);
      if (!selectedProcess && plist.length > 0) {
        setSelectedProcess(plist[0].name);
      }
    } catch (err) {
      console.error('Failed to load application telemetry:', err);
    } finally {
      setLoading(false);
    }
  };

  const fetchProcessHistory = async (procName) => {
    if (!procName) return;
    try {
      const res = await nexusApi.getProcessHistory(procName);
      const samples = (res.data?.history || []).map((pt) => ({
        time: new Date(pt.timestamp).toLocaleTimeString(),
        cpu: pt.cpu_percent,
        memory: pt.memory_mb
      }));
      setHistory(samples);
    } catch (err) {
      console.error(err);
    }
  };

  useEffect(() => {
    fetchAll();
    const timer = setInterval(fetchAll, 6000);
    return () => clearInterval(timer);
  }, [sortBy]);

  useEffect(() => {
    if (selectedProcess) {
      fetchProcessHistory(selectedProcess);
    }
  }, [selectedProcess]);

  const handleAddWatched = async (e) => {
    e.preventDefault();
    if (!newAppName.trim()) return;
    try {
      await nexusApi.addWatchedApp({
        process_name: newAppName.trim(),
        node_name: newHostName.trim() || undefined
      });
      setNewAppName('');
      addNotification({
        type: 'success',
        title: 'Watchlist Updated',
        message: `Monitoring '${newAppName.trim()}' for unexpected exit/crashes.`,
        timestamp: new Date().toLocaleTimeString()
      });
      await fetchAll();
    } catch (err) {
      addNotification({
        type: 'danger',
        title: 'Watchlist Failed',
        message: err.response?.data?.detail || err.message,
        timestamp: new Date().toLocaleTimeString()
      });
    }
  };

  const handleDeleteWatched = async (id) => {
    try {
      await nexusApi.deleteWatchedApp(id);
      await fetchAll();
    } catch (err) {
      console.error(err);
    }
  };

  return (
    <div className="space-y-8 max-w-7xl mx-auto">
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-100 flex items-center gap-2.5">
            Application & Process Explorer
            <span className="text-xs px-2.5 py-0.5 rounded-full font-mono bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
              LIVE OS TELEMETRY
            </span>
          </h1>
          <p className="text-sm text-slate-400 mt-1">
            Real OS-level process CPU/memory attribution, background service states, and non-intrusive crash watchlists (no personal/surveillance data collected).
          </p>
        </div>

        <div className="flex items-center gap-2">
          <select
            value={sortBy}
            onChange={(e) => setSortBy(e.target.value)}
            className="px-3 py-2 rounded-lg bg-slate-900 border border-slate-700 text-xs text-slate-200 font-mono"
          >
            <option value="cpu_percent">Sort: Top CPU</option>
            <option value="memory_mb">Sort: Top Memory</option>
          </select>
          <button
            onClick={fetchAll}
            className="px-3.5 py-2 rounded-lg bg-slate-800/80 hover:bg-slate-700/80 border border-slate-700/80 text-xs font-medium text-slate-300 flex items-center gap-2"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
            Refresh
          </button>
        </div>
      </div>

      {/* Selected Process Resource History Chart */}
      <div className="nexus-card p-6">
        <div className="flex items-center justify-between mb-4">
          <div>
            <h2 className="text-sm font-semibold text-slate-200 flex items-center gap-2">
              <Activity className="w-4 h-4 text-cyan-400" />
              Resource Consumption History: <span className="font-mono text-cyan-300">{selectedProcess || 'None Selected'}</span>
            </h2>
            <p className="text-xs text-slate-400 mt-0.5">Select any running process row below to inspect its rolling CPU (%) and Memory (MB) trend.</p>
          </div>
          <span className="text-[11px] font-mono text-slate-500">{history.length} sample(s)</span>
        </div>

        <div className="h-56">
          {history.length > 0 ? (
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={history}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                <XAxis dataKey="time" stroke="#64748B" fontSize={11} />
                <YAxis stroke="#64748B" fontSize={11} />
                <Tooltip contentStyle={{ backgroundColor: '#0F172A', borderColor: '#334155', fontSize: '12px' }} />
                <Area type="monotone" dataKey="cpu" name="CPU %" stroke="#3B82F6" fill="#3B82F6" fillOpacity={0.18} />
                <Area type="monotone" dataKey="memory" name="Memory (MB)" stroke="#10B981" fill="#10B981" fillOpacity={0.15} />
              </AreaChart>
            </ResponsiveContainer>
          ) : (
            <div className="h-full flex items-center justify-center text-xs font-mono text-slate-500">
              Collecting rolling samples for {selectedProcess || 'process'} — check again in a few seconds.
            </div>
          )}
        </div>
      </div>

      {/* Live Processes Table + Crash Watchlist */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 nexus-card overflow-hidden">
          <div className="px-5 py-4 border-b border-slate-800 flex items-center justify-between">
            <h3 className="text-sm font-semibold text-slate-200 flex items-center gap-2">
              <Cpu className="w-4 h-4 text-blue-400" /> Running Processes ({processes.length})
            </h3>
          </div>
          <div className="overflow-x-auto max-h-[420px]">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-900/90 text-slate-400 font-mono uppercase text-[11px] sticky top-0">
                <tr>
                  <th className="py-2.5 px-4">PID</th>
                  <th className="py-2.5 px-4">Application</th>
                  <th className="py-2.5 px-4">CPU %</th>
                  <th className="py-2.5 px-4">Memory (MB)</th>
                  <th className="py-2.5 px-4">Status</th>
                  <th className="py-2.5 px-4">Uptime</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {processes.map((p) => (
                  <tr
                    key={`${p.pid}-${p.name}`}
                    onClick={() => setSelectedProcess(p.name)}
                    className={`cursor-pointer hover:bg-slate-800/40 transition-colors ${
                      selectedProcess === p.name ? 'bg-blue-950/30 border-l-2 border-blue-400' : ''
                    }`}
                  >
                    <td className="py-2.5 px-4 font-mono text-slate-400">{p.pid}</td>
                    <td className="py-2.5 px-4 font-mono font-medium text-slate-200">{p.name}</td>
                    <td className="py-2.5 px-4 font-mono text-cyan-300">{p.cpu_percent}%</td>
                    <td className="py-2.5 px-4 font-mono text-emerald-300">{p.memory_mb} MB</td>
                    <td className="py-2.5 px-4 font-mono text-slate-300">{p.status}</td>
                    <td className="py-2.5 px-4 font-mono text-slate-400 flex items-center gap-1">
                      <Clock className="w-3 h-3" /> {Math.round((p.uptime_seconds || 0) / 60)}m
                    </td>
                  </tr>
                ))}
                {processes.length === 0 && (
                  <tr>
                    <td colSpan="6" className="py-8 text-center font-mono text-slate-500">
                      {loading ? 'Collecting OS process inventory...' : 'No process telemetry available.'}
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>

        {/* Watched Critical Applications + Background Services */}
        <div className="space-y-6">
          <div className="nexus-card p-5 space-y-4">
            <h3 className="text-sm font-semibold text-slate-200 flex items-center gap-2">
              <ShieldAlert className="w-4 h-4 text-amber-400" /> Critical App Crash Watchlist
            </h3>
            <form onSubmit={handleAddWatched} className="space-y-2.5">
              <input
                type="text"
                placeholder="Process name (e.g. python.exe, postgres)"
                value={newAppName}
                onChange={(e) => setNewAppName(e.target.value)}
                className="w-full px-3 py-2 rounded-lg bg-slate-900 border border-slate-700 text-xs text-slate-100"
              />
              <div className="flex gap-2">
                <input
                  type="text"
                  placeholder="Host (optional)"
                  value={newHostName}
                  onChange={(e) => setNewHostName(e.target.value)}
                  className="flex-1 px-3 py-2 rounded-lg bg-slate-900 border border-slate-700 text-xs text-slate-100"
                />
                <button
                  type="submit"
                  className="px-3 py-2 rounded-lg bg-blue-600 hover:bg-blue-500 text-xs font-medium text-white flex items-center gap-1"
                >
                  <Plus className="w-3.5 h-3.5" /> Watch
                </button>
              </div>
            </form>

            <div className="divide-y divide-slate-800/60 text-xs font-mono">
              {watched.map((w) => (
                <div key={w.id} className="py-2 flex items-center justify-between gap-2">
                  <div>
                    <div className="text-slate-200 font-semibold">{w.process_name}</div>
                    <div className="text-[10px] text-slate-400">{w.node_name} • {w.last_status}</div>
                  </div>
                  <button onClick={() => handleDeleteWatched(w.id)} className="text-slate-500 hover:text-rose-400">
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>
              ))}
              {watched.length === 0 && (
                <div className="py-3 text-slate-500 text-center">No applications registered on crash watchlist yet.</div>
              )}
            </div>
          </div>

          <div className="nexus-card p-5">
            <h3 className="text-sm font-semibold text-slate-200 mb-3 flex items-center gap-2">
              <Terminal className="w-4 h-4 text-indigo-400" /> OS Services ({services.length})
            </h3>
            <div className="max-h-56 overflow-y-auto divide-y divide-slate-800/60 text-xs font-mono">
              {services.map((s, idx) => (
                <div key={`${s.name}-${idx}`} className="py-2 flex justify-between gap-2">
                  <span className="text-slate-300 truncate">{s.display_name || s.name}</span>
                  <span className={s.status === 'running' || s.status === 'active' ? 'text-emerald-400' : 'text-slate-500'}>
                    {s.status}
                  </span>
                </div>
              ))}
              {services.length === 0 && (
                <div className="py-4 text-center text-slate-500">No system services listed.</div>
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

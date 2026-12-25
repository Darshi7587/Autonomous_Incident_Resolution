import React, { useState, useEffect } from 'react';
import {
  Database,
  RefreshCw,
  Plus,
  Trash2,
  Play,
  ShieldCheck,
  AlertTriangle
} from 'lucide-react';
import { nexusApi } from '../services/api';
import { useApp } from '../context/AppContext';

export default function DatabaseExplorer() {
  const [targets, setTargets] = useState([]);
  const [loading, setLoading] = useState(true);
  const [probingId, setProbingId] = useState(null);
  const [form, setForm] = useState({
    name: '',
    db_type: 'postgresql',
    host: '127.0.0.1',
    port: '5432',
    db_name: 'postgres',
    username: 'readonly_monitor',
    password_env_var: '',
    file_path: ''
  });
  const { addNotification } = useApp();

  const fetchDatabases = async () => {
    try {
      const res = await nexusApi.getDatabases();
      setTargets(Array.isArray(res.data) ? res.data : (res.data?.databases || []));
    } catch (err) {
      console.error('Failed to fetch database targets:', err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchDatabases();
    const timer = setInterval(fetchDatabases, 10000);
    return () => clearInterval(timer);
  }, []);

  const handleAdd = async (e) => {
    e.preventDefault();
    if (!form.name.trim()) return;
    try {
      await nexusApi.addDatabase({
        ...form,
        port: form.port ? parseInt(form.port, 10) : null,
        password_env_var: form.password_env_var.trim() || null,
        file_path: form.file_path.trim() || null
      });
      setForm({ ...form, name: '', file_path: '' });
      addNotification({
        type: 'success',
        title: 'Database Target Registered',
        message: `Added read-only monitoring target '${form.name}'.`,
        timestamp: new Date().toLocaleTimeString()
      });
      await fetchDatabases();
    } catch (err) {
      addNotification({
        type: 'danger',
        title: 'Registration Failed',
        message: err.response?.data?.detail || err.message,
        timestamp: new Date().toLocaleTimeString()
      });
    }
  };

  const handleProbe = async (dbId) => {
    setProbingId(dbId);
    try {
      const res = await nexusApi.probeDatabase(dbId);
      addNotification({
        type: res.data?.status === 'HEALTHY' ? 'success' : 'warning',
        title: 'Database Probe Completed',
        message: `Status: ${res.data?.status} • Latency: ${res.data?.latency_ms ?? 'N/A'}ms`,
        timestamp: new Date().toLocaleTimeString()
      });
      await fetchDatabases();
    } catch (err) {
      addNotification({
        type: 'danger',
        title: 'Probe Error',
        message: err.response?.data?.detail || err.message,
        timestamp: new Date().toLocaleTimeString()
      });
    } finally {
      setProbingId(null);
    }
  };

  const handleDelete = async (dbId) => {
    try {
      await nexusApi.deleteDatabase(dbId);
      await fetchDatabases();
    } catch (err) {
      console.error(err);
    }
  };

  return (
    <div className="space-y-8 max-w-7xl mx-auto">
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-100 flex items-center gap-2.5">
            Database & Storage Explorer
            <span className="text-xs px-2.5 py-0.5 rounded-full font-mono bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
              READ-ONLY MONITORING
            </span>
          </h1>
          <p className="text-sm text-slate-400 mt-1">
            Live read-only connectivity, query latency, active connections, and storage monitoring for SQLite, PostgreSQL, Redis, MySQL, and MongoDB.
          </p>
        </div>
        <button
          onClick={fetchDatabases}
          className="px-3.5 py-2 rounded-lg bg-slate-800/80 hover:bg-slate-700/80 border border-slate-700/80 text-xs font-medium text-slate-300 flex items-center gap-2"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
          Refresh Targets
        </button>
      </div>

      {/* Configured Database Targets */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
        {targets.map((db) => (
          <div key={db.id} className="nexus-card p-5 space-y-4">
            <div className="flex items-start justify-between gap-2">
              <div className="flex items-center gap-2.5">
                <div className="w-9 h-9 rounded-lg bg-indigo-500/10 text-indigo-400 flex items-center justify-center">
                  <Database className="w-4 h-4" />
                </div>
                <div>
                  <h3 className="text-sm font-bold text-slate-100">{db.name}</h3>
                  <div className="text-[11px] font-mono text-slate-400">
                    {db.db_type?.toUpperCase()} • {db.db_type === 'sqlite' ? db.file_path : `${db.host}:${db.port}/${db.db_name}`}
                  </div>
                </div>
              </div>
              <span className={`text-[10px] font-mono px-2 py-0.5 rounded-full border ${
                db.status === 'HEALTHY'
                  ? 'bg-emerald-500/10 text-emerald-400 border-emerald-500/20'
                  : 'bg-rose-500/10 text-rose-400 border-rose-500/20'
              }`}>
                {db.status}
              </span>
            </div>

            <div className="grid grid-cols-3 gap-2 text-xs font-mono bg-slate-900/60 p-3 rounded-lg border border-slate-800/80">
              <div>
                <div className="text-[10px] text-slate-500">Latency</div>
                <div className="text-cyan-300">{db.latency_ms ?? 'N/A'} ms</div>
              </div>
              <div>
                <div className="text-[10px] text-slate-500">Conns</div>
                <div className="text-slate-200">{db.active_connections ?? 'N/A'}</div>
              </div>
              <div>
                <div className="text-[10px] text-slate-500">Size</div>
                <div className="text-slate-200">{db.storage_mb != null ? `${db.storage_mb} MB` : 'N/A'}</div>
              </div>
            </div>

            {(db.error_message || db.details?.error) && (
              <div className="text-[11px] font-mono text-rose-300 bg-rose-950/30 border border-rose-800/50 rounded p-2 flex items-start gap-2">
                <AlertTriangle className="w-3.5 h-3.5 shrink-0 mt-0.5" />
                <span className="break-all">{db.error_message || db.details?.error}</span>
              </div>
            )}

            <div className="flex items-center justify-between pt-2 border-t border-slate-800/80">
              <button
                onClick={() => handleProbe(db.id)}
                disabled={probingId === db.id}
                className="px-3 py-1.5 rounded bg-blue-600/20 hover:bg-blue-600/30 border border-blue-500/30 text-blue-300 text-xs font-medium flex items-center gap-1.5"
              >
                <Play className="w-3 h-3" /> {probingId === db.id ? 'Probing...' : 'Probe Now'}
              </button>
              <button onClick={() => handleDelete(db.id)} className="text-slate-500 hover:text-rose-400 p-1">
                <Trash2 className="w-4 h-4" />
              </button>
            </div>
          </div>
        ))}
        {targets.length === 0 && !loading && (
          <div className="col-span-full nexus-card p-8 text-center text-xs font-mono text-slate-500">
            No database targets configured yet. Register a target below.
          </div>
        )}
      </div>

      {/* Add Read-Only Database Target Form */}
      <div className="nexus-card p-6 space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-semibold text-slate-200 flex items-center gap-2">
            <Plus className="w-4 h-4 text-cyan-400" /> Register Database Monitoring Target
          </h2>
          <span className="text-[11px] font-mono text-emerald-400 flex items-center gap-1">
            <ShieldCheck className="w-3.5 h-3.5" /> Passwords resolved server-side from Env Vars only
          </span>
        </div>

        <form onSubmit={handleAdd} className="grid grid-cols-1 md:grid-cols-4 gap-3 text-xs">
          <input
            type="text"
            required
            placeholder="Target Name (e.g. prod-postgres)"
            value={form.name}
            onChange={(e) => setForm({ ...form, name: e.target.value })}
            className="px-3 py-2 rounded-lg bg-slate-900 border border-slate-700 text-slate-100"
          />
          <select
            value={form.db_type}
            onChange={(e) => setForm({ ...form, db_type: e.target.value })}
            className="px-3 py-2 rounded-lg bg-slate-900 border border-slate-700 text-slate-100 font-mono"
          >
            <option value="postgresql">PostgreSQL</option>
            <option value="mysql">MySQL / MariaDB</option>
            <option value="redis">Redis</option>
            <option value="mongodb">MongoDB</option>
            <option value="sqlite">SQLite</option>
          </select>
          {form.db_type === 'sqlite' ? (
            <input
              type="text"
              placeholder="SQLite file path (e.g. ./data/app.db)"
              value={form.file_path}
              onChange={(e) => setForm({ ...form, file_path: e.target.value })}
              className="md:col-span-2 px-3 py-2 rounded-lg bg-slate-900 border border-slate-700 text-slate-100"
            />
          ) : (
            <>
              <input
                type="text"
                placeholder="Host"
                value={form.host}
                onChange={(e) => setForm({ ...form, host: e.target.value })}
                className="px-3 py-2 rounded-lg bg-slate-900 border border-slate-700 text-slate-100"
              />
              <input
                type="number"
                placeholder="Port"
                value={form.port}
                onChange={(e) => setForm({ ...form, port: e.target.value })}
                className="px-3 py-2 rounded-lg bg-slate-900 border border-slate-700 text-slate-100"
              />
              <input
                type="text"
                placeholder="Database Name"
                value={form.db_name}
                onChange={(e) => setForm({ ...form, db_name: e.target.value })}
                className="px-3 py-2 rounded-lg bg-slate-900 border border-slate-700 text-slate-100"
              />
              <input
                type="text"
                placeholder="Read-Only Username"
                value={form.username}
                onChange={(e) => setForm({ ...form, username: e.target.value })}
                className="px-3 py-2 rounded-lg bg-slate-900 border border-slate-700 text-slate-100"
              />
              <input
                type="text"
                placeholder="Password Env Var (e.g. DB_MON_PWD)"
                value={form.password_env_var}
                onChange={(e) => setForm({ ...form, password_env_var: e.target.value })}
                className="px-3 py-2 rounded-lg bg-slate-900 border border-slate-700 text-slate-100"
              />
            </>
          )}
          <button
            type="submit"
            className="px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-500 text-white font-medium"
          >
            Add & Probe Target
          </button>
        </form>
      </div>
    </div>
  );
}

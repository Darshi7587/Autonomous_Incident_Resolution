import React, { useState, useEffect } from 'react';
import {
  Activity,
  RefreshCw,
  Save
} from 'lucide-react';
import { nexusApi } from '../services/api';
import { useApp } from '../context/AppContext';

export default function IntegrationsConfig() {
  const [integrations, setIntegrations] = useState([]);
  const [plugins, setPlugins] = useState([]);
  const [editedUrls, setEditedUrls] = useState({});
  const [loading, setLoading] = useState(true);
  const [testingId, setTestingId] = useState(null);
  const [savingId, setSavingId] = useState(null);
  const { addNotification, refreshIntegrations } = useApp();

  const fetchIntegrations = async () => {
    try {
      const [res, pRes] = await Promise.allSettled([
        nexusApi.getIntegrationsStatus(),
        nexusApi.getCollectorPlugins()
      ]);
      const items = res.status === 'fulfilled' ? (res.value.data || []) : [];
      setIntegrations(items);
      if (pRes.status === 'fulfilled') setPlugins(pRes.value.data?.plugins || []);
      const map = {};
      items.forEach((it) => { map[it.id] = it.endpoint; });
      setEditedUrls(map);
      return items;
    } catch (e) {
      console.error(e);
      return [];
    } finally {
      setLoading(false);
    }
  };

  const handleTogglePlugin = async (p) => {
    try {
      await nexusApi.toggleCollectorPlugin(p.id, !p.enabled);
      await fetchIntegrations();
    } catch (err) {
      console.error(err);
    }
  };

  const handleTestPlugin = async (p) => {
    try {
      const res = await nexusApi.testCollectorPlugin(p.id);
      addNotification({
        type: res.data?.connected ? 'success' : 'warning',
        title: `Plugin: ${p.name}`,
        message: `Status: ${res.data?.status}${res.data?.error ? ` — ${res.data.error}` : ''}`,
        timestamp: new Date().toLocaleTimeString()
      });
      await fetchIntegrations();
    } catch (err) {
      console.error(err);
    }
  };

  useEffect(() => {
    fetchIntegrations();
  }, []);

  const handleSaveEndpoint = async (item) => {
    const newUrl = editedUrls[item.id];
    if (!newUrl) return;
    setSavingId(item.id);
    try {
      await nexusApi.updateIntegration(item.id, newUrl);
      const updated = await fetchIntegrations();
      refreshIntegrations();
      const fresh = updated.find((x) => x.id === item.id);
      addNotification({
        type: fresh?.connected ? 'success' : 'danger',
        title: `${item.name} Endpoint Saved`,
        message: `Updated endpoint to ${newUrl}. Status: ${fresh?.status || 'CHECKED'}.`,
        timestamp: new Date().toLocaleTimeString()
      });
    } catch (err) {
      addNotification({
        type: 'danger',
        title: 'Save Failed',
        message: err.response?.data?.detail || err.message,
        timestamp: new Date().toLocaleTimeString()
      });
    } finally {
      setSavingId(null);
    }
  };

  const handleTestConnection = async (item) => {
    setTestingId(item.id);
    try {
      const updated = await fetchIntegrations();
      refreshIntegrations();
      const fresh = updated.find((x) => x.id === item.id) || item;
      addNotification({
        type: fresh.connected ? 'success' : 'danger',
        title: `${fresh.name} Probe`,
        message: `Status: ${fresh.status} (${fresh.endpoint})`,
        timestamp: new Date().toLocaleTimeString()
      });
    } finally {
      setTestingId(null);
    }
  };

  return (
    <div className="space-y-6 max-w-7xl mx-auto">
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-100 flex items-center gap-2.5">
            Observability & Infrastructure Integrations
            <span className="text-xs px-2.5 py-0.5 rounded-full font-mono bg-blue-500/10 text-blue-400 border border-blue-500/20">
              LIVE PROBES & CONFIG
            </span>
          </h1>
          <p className="text-sm text-slate-400 mt-1">
            Configure and verify real connections to Prometheus, Grafana Loki, Docker, OpenTelemetry, Blackbox, Kubernetes, and Ollama.
          </p>
        </div>

        <button
          onClick={fetchIntegrations}
          className="px-3.5 py-2 rounded-lg bg-slate-800/80 hover:bg-slate-700/80 border border-slate-700/80 text-xs font-medium text-slate-300 transition-all flex items-center gap-2"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
          Run All Probes
        </button>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
        {integrations.map((item) => (
          <div key={item.id} className="nexus-card p-6 flex flex-col justify-between">
            <div className="space-y-3">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-3">
                  <div className="w-9 h-9 rounded-lg bg-slate-800 border border-slate-700 flex items-center justify-center font-bold text-xs text-blue-400">
                    {item.type.slice(0, 3)}
                  </div>
                  <div>
                    <h3 className="text-sm font-bold text-slate-100">{item.name}</h3>
                    <div className="text-[11px] text-slate-400 font-mono">{item.type}</div>
                  </div>
                </div>

                <span className={`text-[10px] font-mono px-2 py-0.5 rounded font-semibold border ${
                  item.connected
                    ? 'bg-emerald-500/10 text-emerald-400 border-emerald-500/20'
                    : 'bg-amber-500/10 text-amber-400 border-amber-500/20'
                }`}>
                  {item.status}
                </span>
              </div>

              <p className="text-xs text-slate-400">{item.description}</p>

              <div className="space-y-1.5">
                <label className="text-[10px] text-slate-500 uppercase font-mono block">Endpoint URL / Target</label>
                <div className="flex gap-2">
                  <input
                    type="text"
                    value={editedUrls[item.id] ?? item.endpoint}
                    onChange={(e) => setEditedUrls({ ...editedUrls, [item.id]: e.target.value })}
                    className="flex-1 bg-slate-900/80 border border-slate-700 rounded-lg px-3 py-1.5 text-xs font-mono text-slate-200 focus:outline-none focus:border-blue-500"
                  />
                  <button
                    onClick={() => handleSaveEndpoint(item)}
                    disabled={savingId === item.id}
                    className="px-3 py-1.5 rounded-lg bg-blue-600/20 hover:bg-blue-600/30 border border-blue-500/30 text-blue-300 text-xs font-medium flex items-center gap-1"
                  >
                    <Save className="w-3.5 h-3.5" /> {savingId === item.id ? 'Saving...' : 'Save'}
                  </button>
                </div>
              </div>
            </div>

            <div className="mt-5 pt-4 border-t border-slate-800/80 flex items-center justify-between">
              <span className="text-[11px] text-slate-500 font-mono">
                {item.connected ? 'Live Connection Verified' : 'Disconnected / Configure Endpoint'}
              </span>

              <button
                onClick={() => handleTestConnection(item)}
                disabled={testingId === item.id}
                className="px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 border border-slate-700 text-xs font-medium text-slate-200 transition-all flex items-center gap-1.5 disabled:opacity-50"
              >
                <Activity className={`w-3.5 h-3.5 ${testingId === item.id ? 'animate-spin' : ''}`} />
                {testingId === item.id ? 'Probing...' : 'Test Connection'}
              </button>
            </div>
          </div>
        ))}
      </div>

      {/* Modular Universal Collector Plugins */}
      {plugins.length > 0 && (
        <div className="nexus-card p-6 space-y-4">
          <div>
            <h2 className="text-base font-bold text-slate-100">Universal Infrastructure Collector Plugins ({plugins.length})</h2>
            <p className="text-xs text-slate-400">Enable, disable, and validate modular OS, Web Runtime, Database, Optional Cloud, and Security collectors.</p>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {plugins.map((p) => (
              <div key={p.id} className="p-4 rounded-xl bg-slate-900/60 border border-slate-800 flex flex-col justify-between gap-3">
                <div>
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-bold text-slate-100">{p.name}</span>
                    <span className={`text-[10px] font-mono px-2 py-0.5 rounded border ${
                      p.connected ? 'bg-emerald-500/10 text-emerald-400 border-emerald-500/20' : 'bg-amber-500/10 text-amber-300 border-amber-500/20'
                    }`}>
                      {p.status}
                    </span>
                  </div>
                  <p className="text-[11px] text-slate-400 mt-1.5">{p.description}</p>
                  {p.last_error && <div className="text-[10px] font-mono text-amber-300 mt-1">{p.last_error}</div>}
                </div>
                <div className="flex items-center justify-between pt-2 border-t border-slate-800 text-xs">
                  <button
                    onClick={() => handleTogglePlugin(p)}
                    className={`px-2.5 py-1 rounded border font-mono text-[11px] ${
                      p.enabled ? 'bg-slate-800 text-slate-200 border-slate-700' : 'bg-rose-950/30 text-rose-300 border-rose-800/40'
                    }`}
                  >
                    {p.enabled ? 'Enabled' : 'Disabled'}
                  </button>
                  <button
                    onClick={() => handleTestPlugin(p)}
                    className="px-2.5 py-1 rounded bg-blue-600/20 hover:bg-blue-600/30 border border-blue-500/30 text-blue-300 text-[11px]"
                  >
                    Validate
                  </button>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

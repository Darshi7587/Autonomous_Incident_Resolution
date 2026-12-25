import React, { useState, useEffect } from 'react';
import {
  Activity,
  Terminal,
  GitCommit,
  Box,
  RefreshCw,
  Search,
  Play,
  Globe
} from 'lucide-react';
import { nexusApi } from '../services/api';

const SAMPLE_PROMQL = [
  { label: 'Targets Up (up)', query: 'up' },
  { label: 'Host CPU % (RIO)', query: 'nexus_host_cpu_percent' },
  { label: 'Host Mem % (RIO)', query: 'nexus_host_memory_percent' },
  { label: 'HTTP P95 Latency (ms)', query: 'nexus_http_latency_p95_ms' },
  { label: 'Active Incidents', query: 'nexus_active_incidents' }
];

export default function ObservabilityExplorer() {
  const [summary, setSummary] = useState(null);
  const [promql, setPromql] = useState('up');
  const [promResult, setPromResult] = useState(null);
  const [logql, setLogql] = useState('{job=~".+"}');
  const [logsData, setLogsData] = useState({ loki_logs: [], runtime_logs: [] });
  const [traces, setTraces] = useState([]);
  const [activeTab, setActiveTab] = useState('metrics');
  const [loading, setLoading] = useState(true);
  const [querying, setQuerying] = useState(false);

  const loadAll = async () => {
    try {
      const [sRes, pRes, lRes, tRes] = await Promise.allSettled([
        nexusApi.getObservabilitySummary(),
        nexusApi.runPromqlQuery(promql),
        nexusApi.searchObservabilityLogs(logql, 50),
        nexusApi.getObservabilityTraces('', 35)
      ]);
      if (sRes.status === 'fulfilled') setSummary(sRes.value.data);
      if (pRes.status === 'fulfilled') setPromResult(pRes.value.data);
      if (lRes.status === 'fulfilled') setLogsData(lRes.value.data);
      if (tRes.status === 'fulfilled') setTraces(tRes.value.data?.spans || []);
    } catch (err) {
      console.error('Observability load failed:', err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAll();
  }, []);

  const handleRunPromql = async (e, qOverride) => {
    if (e) e.preventDefault();
    const targetQ = qOverride || promql;
    if (qOverride) setPromql(qOverride);
    setQuerying(true);
    try {
      const res = await nexusApi.runPromqlQuery(targetQ);
      setPromResult(res.data);
    } finally {
      setQuerying(false);
    }
  };

  const handleSearchLogs = async (e) => {
    if (e) e.preventDefault();
    setQuerying(true);
    try {
      const res = await nexusApi.searchObservabilityLogs(logql, 60);
      setLogsData(res.data);
    } finally {
      setQuerying(false);
    }
  };

  const prom = summary?.prometheus || {};
  const loki = summary?.loki || {};
  const containers = summary?.containers || [];
  const endpoints = summary?.endpoints || [];
  const series = promResult?.data?.result || [];

  return (
    <div className="space-y-6 max-w-7xl mx-auto">
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 border-b border-slate-800/80 pb-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-100 flex items-center gap-2.5">
            <Activity className="w-6 h-6 text-emerald-400" />
            Observability Explorer
            <span className="text-xs px-2.5 py-0.5 rounded-full font-mono bg-emerald-500/10 text-emerald-300 border border-emerald-500/20">
              METRICS • LOGS • TRACES • CONTAINERS
            </span>
          </h1>
          <p className="text-sm text-slate-400 mt-1">
            Query PromQL metrics, search Grafana Loki LogQL &amp; runtime logs, inspect W3C distributed spans, and audit container/endpoint telemetry.
          </p>
        </div>

        <button
          onClick={loadAll}
          className="px-3.5 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 border border-slate-700 text-xs text-slate-200 flex items-center gap-2"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} /> Refresh Telemetry
        </button>
      </div>

      {/* Honest Observability Signal Bar */}
      <div className="grid grid-cols-1 md:grid-cols-4 gap-4 text-xs font-mono">
        <div className="nexus-card p-4">
          <div className="text-slate-400">PROMETHEUS</div>
          <div className={`text-sm font-bold mt-1 ${prom.connected ? 'text-emerald-400' : 'text-amber-300'}`}>
            {prom.status || 'Checking'} ({prom.targets_up ?? 0}/{prom.targets_total ?? 0} targets UP)
          </div>
        </div>
        <div className="nexus-card p-4">
          <div className="text-slate-400">GRAFANA LOKI</div>
          <div className={`text-sm font-bold mt-1 ${loki.connected ? 'text-emerald-400' : 'text-amber-300'}`}>
            {loki.status || 'Checking'} ({(loki.labels || []).length} label keys)
          </div>
        </div>
        <div className="nexus-card p-4">
          <div className="text-slate-400">OPENTELEMETRY SPANS</div>
          <div className="text-sm font-bold mt-1 text-cyan-300">
            {traces.length} recent span(s) • RPS {summary?.otel?.snapshot?.request_rate_rps ?? 0}
          </div>
        </div>
        <div className="nexus-card p-4">
          <div className="text-slate-400">CONTAINERS / PROBES</div>
          <div className="text-sm font-bold mt-1 text-slate-100">
            {containers.length} container(s) • {endpoints.length} endpoint(s)
          </div>
        </div>
      </div>

      {/* Explorer Mode Switcher */}
      <div className="flex flex-wrap gap-2">
        {[
          { id: 'metrics', label: 'Metrics & PromQL Targets', icon: Activity },
          { id: 'logs', label: 'LogQL & Runtime Log Stream', icon: Terminal },
          { id: 'traces', label: `Distributed Traces (${traces.length})`, icon: GitCommit },
          { id: 'runtime', label: `Containers & Synthetics (${containers.length + endpoints.length})`, icon: Box }
        ].map((t) => {
          const Icon = t.icon;
          return (
            <button
              key={t.id}
              onClick={() => setActiveTab(t.id)}
              className={`px-3.5 py-2 rounded-lg text-xs font-medium flex items-center gap-2 border ${
                activeTab === t.id
                  ? 'bg-emerald-600/20 text-emerald-300 border-emerald-500/40'
                  : 'bg-slate-900/70 text-slate-400 border-slate-800 hover:text-slate-200'
              }`}
            >
              <Icon className="w-3.5 h-3.5" /> {t.label}
            </button>
          );
        })}
      </div>

      {activeTab === 'metrics' && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
          <div className="nexus-card p-5 space-y-4">
            <h2 className="text-sm font-bold text-slate-100">Interactive PromQL Console</h2>
            <div className="flex flex-wrap gap-1.5">
              {SAMPLE_PROMQL.map((p) => (
                <button
                  key={p.query}
                  onClick={() => handleRunPromql(null, p.query)}
                  className="px-2 py-1 rounded bg-slate-800 hover:bg-slate-700 text-[10px] font-mono text-cyan-300 border border-slate-700"
                >
                  {p.label}
                </button>
              ))}
            </div>
            <form onSubmit={handleRunPromql} className="flex gap-2">
              <input
                type="text"
                value={promql}
                onChange={(e) => setPromql(e.target.value)}
                className="flex-1 bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-xs font-mono text-slate-100"
              />
              <button
                type="submit"
                disabled={querying}
                className="px-3.5 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-medium flex items-center gap-1.5"
              >
                <Play className="w-3.5 h-3.5" /> Query
              </button>
            </form>
            <div className="space-y-2 max-h-72 overflow-y-auto text-xs font-mono">
              {series.map((s, idx) => (
                <div key={idx} className="p-2.5 rounded bg-slate-950/70 border border-slate-800 flex justify-between gap-2">
                  <span className="text-slate-300 truncate">{JSON.stringify(s.metric)}</span>
                  <span className="text-emerald-400 font-bold flex-shrink-0">{s.value?.[1]}</span>
                </div>
              ))}
              {series.length === 0 && (
                <div className="text-slate-500 text-center py-6">No time-series returned for query "{promql}".</div>
              )}
            </div>
          </div>

          <div className="nexus-card p-5 space-y-3">
            <h2 className="text-sm font-bold text-slate-100">Prometheus Scrape Targets ({(prom.targets || []).length})</h2>
            <div className="space-y-2 max-h-96 overflow-y-auto text-xs font-mono">
              {(prom.targets || []).map((t, i) => (
                <div key={i} className="p-2.5 rounded bg-slate-900/60 border border-slate-800 flex justify-between gap-2">
                  <div className="min-w-0">
                    <div className="text-slate-200 font-semibold truncate">{t.job} — {t.instance}</div>
                    {t.last_error && <div className="text-[10px] text-amber-300 truncate">{t.last_error}</div>}
                  </div>
                  <span className={`px-2 py-0.5 rounded text-[10px] uppercase border flex-shrink-0 ${
                    t.health === 'up' ? 'bg-emerald-500/10 text-emerald-400 border-emerald-500/20' : 'bg-rose-500/10 text-rose-400 border-rose-500/20'
                  }`}>
                    {t.health}
                  </span>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {activeTab === 'logs' && (
        <div className="nexus-card p-5 space-y-4">
          <form onSubmit={handleSearchLogs} className="flex gap-2">
            <div className="relative flex-1">
              <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                value={logql}
                onChange={(e) => setLogql(e.target.value)}
                placeholder='LogQL query e.g. {job="rio_selfcheck"} or {job=~".+"} |= "ERROR"'
                className="w-full bg-slate-900 border border-slate-700 rounded-lg pl-9 pr-3 py-2 text-xs font-mono text-slate-100"
              />
            </div>
            <button type="submit" disabled={querying} className="px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-500 text-white text-xs font-medium">
              Search Loki
            </button>
          </form>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <div className="space-y-2">
              <h3 className="text-xs font-bold text-indigo-300 uppercase font-mono">Grafana Loki Streams ({(logsData.loki_logs || []).length})</h3>
              <div className="space-y-1.5 max-h-80 overflow-y-auto font-mono text-[11px]">
                {(logsData.loki_logs || []).map((l, idx) => (
                  <div key={idx} className="p-2 rounded bg-slate-950/70 border border-slate-800 text-slate-300 break-all">
                    <span className="text-indigo-400 mr-1.5">[{l.labels?.job || l.labels?.service || 'loki'}]</span>
                    {l.line}
                  </div>
                ))}
                {(logsData.loki_logs || []).length === 0 && <div className="text-slate-500 py-6 text-center">No Loki log entries match query.</div>}
              </div>
            </div>

            <div className="space-y-2">
              <h3 className="text-xs font-bold text-cyan-300 uppercase font-mono">Backend Runtime Log Buffer ({(logsData.runtime_logs || []).length})</h3>
              <div className="space-y-1.5 max-h-80 overflow-y-auto font-mono text-[11px]">
                {(logsData.runtime_logs || []).map((l, idx) => (
                  <div key={idx} className="p-2 rounded bg-slate-950/70 border border-slate-800 text-slate-300 break-all">
                    <span className={`mr-1.5 font-semibold ${l.level === 'ERROR' ? 'text-rose-400' : l.level === 'WARNING' ? 'text-amber-300' : 'text-cyan-400'}`}>
                      [{l.level}]
                    </span>
                    {l.line}
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      )}

      {activeTab === 'traces' && (
        <div className="nexus-card p-5 space-y-3">
          <h2 className="text-sm font-bold text-slate-100">Distributed Request Traces (W3C TraceContext)</h2>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs font-mono">
              <thead>
                <tr className="border-b border-slate-800 text-slate-400 text-[11px] uppercase">
                  <th className="py-2 px-3">Trace ID</th>
                  <th className="py-2 px-3">Operation</th>
                  <th className="py-2 px-3">Status</th>
                  <th className="py-2 px-3">Duration</th>
                  <th className="py-2 px-3">Timestamp</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {traces.map((tr, i) => (
                  <tr key={i} className="hover:bg-slate-800/30">
                    <td className="py-2 px-3 text-cyan-300">{(tr.trace_id || '').slice(0, 16)}...</td>
                    <td className="py-2 px-3 text-slate-200">{tr.operation}</td>
                    <td className="py-2 px-3">
                      <span className={tr.status_code >= 500 ? 'text-rose-400' : 'text-emerald-400'}>{tr.status_code}</span>
                    </td>
                    <td className="py-2 px-3 text-slate-300">{tr.duration_ms}ms</td>
                    <td className="py-2 px-3 text-slate-500">{tr.timestamp ? new Date(tr.timestamp).toLocaleTimeString() : 'N/A'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {activeTab === 'runtime' && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
          <div className="nexus-card p-5 space-y-3">
            <h2 className="text-sm font-bold text-slate-100 flex items-center gap-2"><Box className="w-4 h-4 text-blue-400" /> Container Activity ({containers.length})</h2>
            <div className="space-y-2 max-h-80 overflow-y-auto text-xs font-mono">
              {containers.map((c) => (
                <div key={c.id} className="p-2.5 rounded bg-slate-900/60 border border-slate-800 flex justify-between gap-2">
                  <span className="text-slate-200 truncate">{c.name} ({c.image})</span>
                  <span className={String(c.status).includes('running') || String(c.status).includes('up') ? 'text-emerald-400' : 'text-rose-400'}>
                    {c.status} • r:{c.restart_count}
                  </span>
                </div>
              ))}
            </div>
          </div>

          <div className="nexus-card p-5 space-y-3">
            <h2 className="text-sm font-bold text-slate-100 flex items-center gap-2"><Globe className="w-4 h-4 text-cyan-400" /> Endpoint Availability &amp; SSL ({endpoints.length})</h2>
            <div className="space-y-2 max-h-80 overflow-y-auto text-xs font-mono">
              {endpoints.map((ep) => (
                <div key={ep.id} className="p-2.5 rounded bg-slate-900/60 border border-slate-800 space-y-1">
                  <div className="flex justify-between">
                    <span className="text-slate-200 font-semibold">{ep.name}</span>
                    <span className={ep.is_healthy ? 'text-emerald-400' : 'text-rose-400'}>
                      {ep.is_healthy ? `HTTP ${ep.status_code} (${ep.latency_ms}ms)` : 'UNHEALTHY'}
                    </span>
                  </div>
                  <div className="text-[10px] text-slate-400 truncate">{ep.url}</div>
                  {ep.error && <div className="text-[10px] text-amber-300">{ep.error}</div>}
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

import React, { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  ArrowUpRight,
  RefreshCw,
  Zap,
  Play,
  Cpu,
  HardDrive
} from 'lucide-react';
import {
  ResponsiveContainer,
  AreaChart,
  Area,
  LineChart,
  Line,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid
} from 'recharts';
import { nexusApi } from '../services/api';
import { useApp } from '../context/AppContext';

export default function CommandCenter() {
  const [data, setData] = useState(null);
  const [telemetryHistory, setTelemetryHistory] = useState([]);
  const [loading, setLoading] = useState(true);
  const [simulating, setSimulating] = useState(false);
  const [chaosType, setChaosType] = useState('cpu_saturation');
  const navigate = useNavigate();
  const { addNotification, latestTelemetry, lastIncidentEvent } = useApp();

  const fetchAll = async () => {
    try {
      const results = await Promise.allSettled([
        nexusApi.getOverview(),
        nexusApi.getMetricsHistory(60)
      ]);
      if (results[0].status === 'fulfilled') setData(results[0].value.data);
      if (results[1].status === 'fulfilled') setTelemetryHistory(results[1].value.data || []);
    } catch (e) {
      console.error('Error fetching Command Center telemetry:', e);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    let active = true;
    let timerId = null;
    const poll = async () => {
      await fetchAll();
      if (active) {
        timerId = setTimeout(poll, 8000);
      }
    };
    poll();
    return () => {
      active = false;
      if (timerId) clearTimeout(timerId);
    };
  }, []);

  // Append real-time WebSocket telemetry ticks directly into chart series
  useEffect(() => {
    if (latestTelemetry) {
      setTelemetryHistory((prev) => {
        const next = [...prev, latestTelemetry];
        return next.slice(-60);
      });
    }
  }, [latestTelemetry]);

  // Refresh KPIs on incident lifecycle WebSocket events
  useEffect(() => {
    if (lastIncidentEvent) {
      fetchAll();
    }
  }, [lastIncidentEvent]);

  const triggerChaosTest = async () => {
    setSimulating(true);
    try {
      const res = await nexusApi.simulateIncident({ incident_type: chaosType });
      addNotification({
        type: 'danger',
        title: 'Chaos Stress & Investigation Complete',
        message: `Incident ${res.data.incident_id?.slice(0, 8)}... (${res.data.status}) analyzed by 13-agent pipeline.`,
        timestamp: new Date().toLocaleTimeString()
      });
      await fetchAll();
    } catch (e) {
      console.error(e);
      addNotification({
        type: 'danger',
        title: 'Simulation Failed',
        message: e.response?.data?.detail || e.message,
        timestamp: new Date().toLocaleTimeString()
      });
    } finally {
      setSimulating(false);
    }
  };

  if (loading && !data) {
    return (
      <div className="flex h-96 items-center justify-center">
        <RefreshCw className="w-8 h-8 text-blue-500 animate-spin" />
      </div>
    );
  }

  const live = latestTelemetry || data?.live_telemetry || {};

  return (
    <div className="space-y-8 max-w-7xl mx-auto">
      {/* Header */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-100 flex items-center gap-2.5">
            Command Center
            <span className="text-xs px-2.5 py-0.5 rounded-full font-mono bg-blue-500/10 text-blue-400 border border-blue-500/20">
              {live.source || 'REAL TELEMETRY'}
            </span>
          </h1>
          <p className="text-sm text-slate-400 mt-1">
            Continuous real-time host, container, and PromQL telemetry with dynamic IQR/MAD & Isolation Forest detection.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <select
            value={chaosType}
            onChange={(e) => setChaosType(e.target.value)}
            className="px-3 py-2 rounded-lg bg-slate-900 border border-slate-700 text-xs font-mono text-slate-200 focus:outline-none focus:border-blue-500"
          >
            <option value="cpu_saturation">Chaos: CPU Saturation</option>
            <option value="memory_leak">Chaos: Memory Pressure</option>
          </select>
          <button
            onClick={fetchAll}
            className="px-3.5 py-2 rounded-lg bg-slate-800/80 hover:bg-slate-700/80 border border-slate-700/80 text-xs font-medium text-slate-300 transition-all flex items-center gap-2"
          >
            <RefreshCw className="w-3.5 h-3.5" />
            Refresh
          </button>
          <button
            onClick={triggerChaosTest}
            disabled={simulating}
            className="px-4 py-2 rounded-lg bg-gradient-to-r from-red-600 to-rose-600 hover:from-red-500 hover:to-rose-500 text-white font-medium text-xs shadow-lg shadow-red-500/20 transition-all flex items-center gap-2 disabled:opacity-50"
          >
            <Play className={`w-3.5 h-3.5 ${simulating ? 'animate-spin' : ''}`} />
            {simulating ? 'Investigating...' : 'Inject Real Chaos Test'}
          </button>
        </div>
      </div>

      {/* KPI Tiles Grid */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5">
        <div className="nexus-card p-5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-slate-400 uppercase tracking-wider">Active Incidents</span>
            <div className="w-8 h-8 rounded-lg bg-amber-500/10 text-amber-400 flex items-center justify-center">
              <AlertTriangle className="w-4 h-4" />
            </div>
          </div>
          <div className="mt-3 flex items-baseline gap-2">
            <span className="text-3xl font-bold text-slate-100 font-mono">
              {data?.active_incidents ?? 0}
            </span>
            <span className="text-xs text-amber-400 font-mono">
              of {data?.total_incidents ?? 0} total
            </span>
          </div>
          <div className="mt-2 text-xs text-slate-500">
            Critical Severity: <span className="text-red-400 font-semibold">{data?.critical_incidents ?? 0}</span>
          </div>
        </div>

        <div className="nexus-card p-5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-slate-400 uppercase tracking-wider">Infrastructure Health</span>
            <div className="w-8 h-8 rounded-lg bg-emerald-500/10 text-emerald-400 flex items-center justify-center">
              <CheckCircle2 className="w-4 h-4" />
            </div>
          </div>
          <div className="mt-3 flex items-baseline gap-2">
            <span className="text-3xl font-bold text-slate-100 font-mono">
              {data?.infrastructure_availability ?? 0}%
            </span>
            <span className="text-xs text-emerald-400 font-mono">
              {data?.online_nodes ?? 0}/{data?.total_nodes ?? 0} Online
            </span>
          </div>
          <div className="mt-2 text-xs text-slate-500">
            Resolved Incidents: <span className="text-slate-300 font-semibold">{data?.resolved_incidents ?? 0}</span>
          </div>
        </div>

        <div className="nexus-card p-5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-slate-400 uppercase tracking-wider">Live Host Load</span>
            <div className="w-8 h-8 rounded-lg bg-cyan-500/10 text-cyan-400 flex items-center justify-center">
              <Cpu className="w-4 h-4" />
            </div>
          </div>
          <div className="mt-3 flex items-baseline gap-2">
            <span className="text-3xl font-bold text-slate-100 font-mono">
              {live.cpu ?? 0}%
            </span>
            <span className="text-xs text-cyan-400 font-mono">CPU</span>
          </div>
          <div className="mt-2 text-xs text-slate-500 font-mono">
            Mem: {live.memory ?? 0}% • Disk: {live.disk ?? 0}%
          </div>
        </div>

        <div className="nexus-card p-5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-slate-400 uppercase tracking-wider">Measured MTTR / MTTD</span>
            <div className="w-8 h-8 rounded-lg bg-blue-500/10 text-blue-400 flex items-center justify-center">
              <Clock className="w-4 h-4" />
            </div>
          </div>
          <div className="mt-3 flex items-baseline gap-2">
            <span className="text-3xl font-bold text-slate-100 font-mono">
              {data?.mttr_minutes ?? 0}m
            </span>
            <span className="text-xs text-blue-400 font-mono">
              MTTD: {data?.mttd_minutes ?? 0}m
            </span>
          </div>
          <div className="mt-2 text-xs text-slate-500">
            Auto-Resolution: <span className="text-blue-400 font-semibold">{data?.autonomous_resolution_rate ?? 0}%</span>
          </div>
        </div>
      </div>

      {/* Live Telemetry Charts */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="nexus-card p-6">
          <div className="flex items-center justify-between mb-4">
            <div>
              <h3 className="text-sm font-semibold text-slate-200">Real-Time CPU & Memory Telemetry</h3>
              <p className="text-xs text-slate-400">Live 5s samples via {live.source || 'HostOS+OTel'}</p>
            </div>
            <div className="flex items-center gap-3 text-xs font-mono">
              <span className="flex items-center gap-1 text-blue-400">
                <span className="w-2 h-2 rounded-full bg-blue-500" /> CPU ({live.cpu ?? 0}%)
              </span>
              <span className="flex items-center gap-1 text-indigo-400">
                <span className="w-2 h-2 rounded-full bg-indigo-500" /> Mem ({live.memory ?? 0}%)
              </span>
            </div>
          </div>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={telemetryHistory}>
                <defs>
                  <linearGradient id="cpuGradient" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#3B82F6" stopOpacity={0.4} />
                    <stop offset="95%" stopColor="#3B82F6" stopOpacity={0.0} />
                  </linearGradient>
                  <linearGradient id="memGradient" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#6366F1" stopOpacity={0.3} />
                    <stop offset="95%" stopColor="#6366F1" stopOpacity={0.0} />
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke="#1F2937" />
                <XAxis dataKey="time" stroke="#64748B" fontSize={11} />
                <YAxis stroke="#64748B" fontSize={11} domain={[0, 100]} />
                <Tooltip contentStyle={{ backgroundColor: '#111827', borderColor: '#374151', fontSize: '12px' }} />
                <Area type="monotone" dataKey="cpu" stroke="#3B82F6" fillOpacity={1} fill="url(#cpuGradient)" isAnimationActive={false} />
                <Area type="monotone" dataKey="memory" stroke="#6366F1" fillOpacity={1} fill="url(#memGradient)" isAnimationActive={false} />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="nexus-card p-6">
          <div className="flex items-center justify-between mb-4">
            <div>
              <h3 className="text-sm font-semibold text-slate-200">API P95 Response Latency & Error Rate</h3>
              <p className="text-xs text-slate-400">
                Measured OpenTelemetry W3C spans • Error Rate: {live.error_rate_pct ?? 0}% • RPS: {live.request_rate_rps ?? 0}
              </p>
            </div>
            <span className="text-xs font-mono text-cyan-400 px-2 py-0.5 rounded bg-cyan-500/10 border border-cyan-500/20">
              Median: {live.latency_median_ms ?? 0}ms
            </span>
          </div>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={telemetryHistory}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1F2937" />
                <XAxis dataKey="time" stroke="#64748B" fontSize={11} />
                <YAxis stroke="#64748B" fontSize={11} />
                <Tooltip contentStyle={{ backgroundColor: '#111827', borderColor: '#374151', fontSize: '12px' }} />
                <Line type="monotone" dataKey="latency" name="P95 Latency (ms)" stroke="#06B6D4" strokeWidth={2} dot={false} isAnimationActive={false} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Recent Audit Activities */}
      <div className="nexus-card p-6">
        <div className="flex items-center justify-between mb-4">
          <div>
            <h3 className="text-sm font-semibold text-slate-200">Recent Autonomous & Operator Activities</h3>
            <p className="text-xs text-slate-400">Chronological tamper-evident audit trail ({data?.total_agent_executions ?? 0} total agent runs logged)</p>
          </div>
          <button
            onClick={() => navigate('/audit')}
            className="text-xs text-blue-400 hover:text-blue-300 font-medium flex items-center gap-1"
          >
            View Full Audit Trail <ArrowUpRight className="w-3.5 h-3.5" />
          </button>
        </div>

        <div className="divide-y divide-slate-800/80">
          {(data?.recent_activities ?? []).slice(0, 6).map((act) => (
            <div key={act.id} className="py-3 flex items-center justify-between gap-4 text-xs">
              <div className="flex items-center gap-3">
                <div className="w-2 h-2 rounded-full bg-blue-500" />
                <div>
                  <span className="font-semibold text-slate-200">{act.actor}</span>
                  <span className="text-slate-400 mx-1.5">performed</span>
                  <span className="font-mono text-blue-400">{act.action}</span>
                  <span className="text-slate-500 ml-1.5">on {act.target}</span>
                </div>
              </div>
              <span className="text-slate-500 font-mono text-[11px] flex-shrink-0">
                {act.timestamp ? new Date(act.timestamp).toLocaleTimeString() : 'N/A'}
              </span>
            </div>
          ))}
          {(!data?.recent_activities || data.recent_activities.length === 0) && (
            <div className="py-8 text-center text-slate-500 text-xs">
              No audit events recorded yet. Continuous monitoring is active.
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

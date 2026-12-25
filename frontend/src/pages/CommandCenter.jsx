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
  const cond = data?.condition_summary || {};
  const broken = cond.broken || [];
  const degraded = cond.degraded || [];
  const atRisk = cond.at_risk || [];
  const attention = cond.requires_attention || {};
  const opsTimeline = data?.operations_timeline || [];

  return (
    <div className="space-y-7 max-w-7xl mx-auto">
      {/* Operational Header */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 border-b border-slate-800/80 pb-4">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-2xl font-bold tracking-tight text-slate-100">
              Operations Command Center
            </h1>
            <span className="text-[11px] px-2.5 py-0.5 rounded-full font-mono bg-emerald-500/10 text-emerald-300 border border-emerald-500/20">
              {live.source || 'LIVE TELEMETRY'} • {data?.live_vs_demo?.live_incidents ?? 0} Live / {data?.live_vs_demo?.demo_incidents ?? 0} Demo
            </span>
          </div>
          <p className="text-sm text-slate-400 mt-1">
            Real-time condition summary across hosts ({data?.online_nodes ?? 0}/{data?.total_nodes ?? 0}), {data?.active_applications ?? 0} active processes, and {data?.services_monitored ?? 0} monitored services.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            value={chaosType}
            onChange={(e) => setChaosType(e.target.value)}
            className="px-3 py-2 rounded-lg bg-slate-900 border border-slate-700 text-xs font-mono text-slate-200 focus:outline-none focus:border-blue-500"
          >
            <option value="cpu_saturation">Demo Fault: CPU Saturation</option>
            <option value="memory_leak">Demo Fault: Memory Pressure</option>
          </select>
          <button
            onClick={fetchAll}
            className="px-3 py-2 rounded-lg bg-slate-800/80 hover:bg-slate-700/80 border border-slate-700/80 text-xs font-medium text-slate-300 flex items-center gap-1.5"
          >
            <RefreshCw className="w-3.5 h-3.5" /> Refresh
          </button>
          <button
            onClick={triggerChaosTest}
            disabled={simulating}
            className="px-3.5 py-2 rounded-lg bg-amber-600/20 hover:bg-amber-600/30 border border-amber-500/40 text-amber-200 font-medium text-xs flex items-center gap-1.5 disabled:opacity-50"
          >
            <Play className={`w-3.5 h-3.5 ${simulating ? 'animate-spin' : ''}`} />
            {simulating ? 'Executing Recovery Loop...' : 'Run Controlled Recovery Demo'}
          </button>
        </div>
      </div>

      {/* 6 SRE Operational Questions Grid */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
        <div onClick={() => navigate('/incidents')} className="nexus-card p-4 cursor-pointer hover:border-rose-500/40 transition-colors border-l-4 border-l-rose-500">
          <div className="flex items-center justify-between text-xs font-mono text-slate-400">
            <span>WHAT IS BROKEN?</span>
            <span className="text-rose-400 font-bold">{broken.length} issue(s)</span>
          </div>
          <div className="mt-2 space-y-1">
            {broken.slice(0, 2).map((b, i) => (
              <div key={i} className="text-xs text-slate-200 truncate font-medium">• {b.title}</div>
            ))}
            {broken.length === 0 && <div className="text-xs text-emerald-400 font-mono">No critical failures active.</div>}
          </div>
        </div>

        <div onClick={() => navigate('/service-intelligence')} className="nexus-card p-4 cursor-pointer hover:border-amber-500/40 transition-colors border-l-4 border-l-amber-500">
          <div className="flex items-center justify-between text-xs font-mono text-slate-400">
            <span>WHAT IS DEGRADED?</span>
            <span className="text-amber-400 font-bold">{degraded.length} signal(s)</span>
          </div>
          <div className="mt-2 space-y-1">
            {degraded.slice(0, 2).map((d, i) => (
              <div key={i} className="text-xs text-slate-200 truncate font-medium">• {d.title}</div>
            ))}
            {degraded.length === 0 && <div className="text-xs text-emerald-400 font-mono">All monitored endpoints &amp; hosts nominal.</div>}
          </div>
        </div>

        <div onClick={() => navigate('/predictive')} className="nexus-card p-4 cursor-pointer hover:border-indigo-500/40 transition-colors border-l-4 border-l-indigo-500">
          <div className="flex items-center justify-between text-xs font-mono text-slate-400">
            <span>WHAT IS AT RISK?</span>
            <span className="text-indigo-300 font-bold">{atRisk.length} forecast(s)</span>
          </div>
          <div className="mt-2 space-y-1">
            {atRisk.slice(0, 2).map((r, i) => (
              <div key={i} className="text-xs text-slate-200 truncate font-mono">• {r.component}: score {r.risk_score} ({r.severity})</div>
            ))}
            {atRisk.length === 0 && <div className="text-xs text-slate-300 font-mono">Telemetry within adaptive dynamic baseline.</div>}
          </div>
        </div>

        <div onClick={() => navigate('/remediation')} className="nexus-card p-4 cursor-pointer hover:border-cyan-500/40 transition-colors border-l-4 border-l-cyan-500">
          <div className="flex items-center justify-between text-xs font-mono text-slate-400">
            <span>REQUIRES ATTENTION</span>
            <span className="text-cyan-300 font-bold">{attention.pending_approvals ?? 0} approval(s)</span>
          </div>
          <div className="mt-2 text-xs text-slate-300 font-mono">
            Pending approvals: {attention.pending_approvals ?? 0} • Offline hosts: {attention.offline_nodes ?? 0} • Escalated: {attention.escalated_incidents ?? 0}
          </div>
        </div>

        <div onClick={() => navigate('/intelligence')} className="nexus-card p-4 cursor-pointer hover:border-blue-500/40 transition-colors border-l-4 border-l-blue-500">
          <div className="flex items-center justify-between text-xs font-mono text-slate-400">
            <span>RIO INVESTIGATING</span>
            <span className="text-blue-300 font-bold">{data?.investigating_incidents ?? 0} active</span>
          </div>
          <div className="mt-2 text-xs text-slate-300 font-mono">
            Active investigations: {data?.investigating_incidents ?? 0} • Remediating: {data?.remediating_count ?? 0} • {data?.total_agent_executions ?? 0} agent runs
          </div>
        </div>

        <div onClick={() => navigate('/incidents')} className="nexus-card p-4 cursor-pointer hover:border-emerald-500/40 transition-colors border-l-4 border-l-emerald-500">
          <div className="flex items-center justify-between text-xs font-mono text-slate-400">
            <span>VERIFIED RECOVERIES</span>
            <span className="text-emerald-400 font-bold">{data?.resolved_incidents ?? 0} resolved</span>
          </div>
          <div className="mt-2 text-xs text-slate-300 font-mono">
            Verified Execs: {data?.verified_recoveries ?? 0} • MTTR: {data?.mttr_minutes ?? 0}m • MTTD: {data?.mttd_minutes ?? 0}m
          </div>
        </div>
      </div>

      {/* Prominent Live Operations Timeline */}
      <div className="nexus-card p-5 space-y-3">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-sm font-bold text-slate-100 uppercase tracking-wider">Live Autonomous Operations Timeline</h2>
            <p className="text-xs text-slate-400">Real-time feed linking incident investigations, RCA findings, remediation executions, and verifications.</p>
          </div>
          <button
            onClick={() => navigate('/intelligence')}
            className="text-xs text-blue-400 hover:text-blue-300 font-medium flex items-center gap-1"
          >
            Inspect Recovery Loop <ArrowUpRight className="w-3.5 h-3.5" />
          </button>
        </div>

        <div className="divide-y divide-slate-800/70 max-h-60 overflow-y-auto text-xs font-mono">
          {opsTimeline.slice(0, 8).map((ev, idx) => (
            <div
              key={idx}
              onClick={() => ev.incident_id && navigate(`/intelligence?id=${ev.incident_id}`)}
              className="py-2.5 flex items-center justify-between gap-4 hover:bg-slate-800/30 px-2 rounded cursor-pointer"
            >
              <div className="min-w-0">
                <span className={`px-1.5 py-0.5 rounded text-[10px] mr-2 ${
                  ev.category === 'RECOVERY' ? 'bg-emerald-500/15 text-emerald-300' :
                  ev.category === 'ROLLBACK' ? 'bg-rose-500/15 text-rose-300' :
                  'bg-indigo-500/15 text-indigo-300'
                }`}>{ev.category}</span>
                <span className="text-slate-100 font-semibold">{ev.title}</span>
                <span className="text-slate-400 ml-2 truncate">{ev.detail}</span>
              </div>
              <span className="text-slate-500 flex-shrink-0">
                {ev.timestamp ? new Date(ev.timestamp).toLocaleTimeString() : 'N/A'}
              </span>
            </div>
          ))}
          {opsTimeline.length === 0 && (
            <div className="py-6 text-center text-slate-500">No investigation or recovery events yet.</div>
          )}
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

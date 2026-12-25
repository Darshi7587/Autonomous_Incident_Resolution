import React, { useState, useEffect } from 'react';
import {
  BarChart3,
  Clock,
  ShieldCheck,
  Zap,
  RefreshCw,
  PieChart as PieIcon
} from 'lucide-react';
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
  PieChart,
  Pie,
  Cell
} from 'recharts';
import { nexusApi } from '../services/api';

const SEVERITY_COLORS = {
  CRITICAL: '#EF4444',
  HIGH: '#F59E0B',
  MEDIUM: '#3B82F6',
  LOW: '#64748B'
};

export default function AnalyticsDashboard() {
  const [data, setData] = useState(null);
  const [benchmark, setBenchmark] = useState(null);
  const [rioMap, setRioMap] = useState(null);
  const [bi, setBi] = useState(null);
  const [loading, setLoading] = useState(true);

  const fetchAnalytics = async () => {
    try {
      const [res, bRes, rRes, biRes] = await Promise.allSettled([
        nexusApi.getAnalytics(),
        nexusApi.getResearchBenchmark(),
        nexusApi.getRioMapPredictions(),
        nexusApi.getBusinessIntelligence()
      ]);
      if (res.status === 'fulfilled') setData(res.value.data);
      if (bRes.status === 'fulfilled') setBenchmark(bRes.value.data);
      if (rRes.status === 'fulfilled') setRioMap(rRes.value.data?.prediction || null);
      if (biRes.status === 'fulfilled') setBi(biRes.value.data || null);
    } catch (e) {
      console.error(e);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchAnalytics();
  }, []);

  const pieData = Object.entries(data?.severity_distribution || {}).map(
    ([key, value]) => ({ name: key, value })
  );

  const history = data?.incident_frequency_history || [];

  return (
    <div className="space-y-8 max-w-7xl mx-auto">
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-100 flex items-center gap-2.5">
            AIOps Analytics & Performance
            <span className="text-xs px-2.5 py-0.5 rounded-full font-mono bg-cyan-500/10 text-cyan-400 border border-cyan-500/20">
              REAL DB METRICS
            </span>
          </h1>
          <p className="text-sm text-slate-400 mt-1">
            Empirical MTTD, MTTR, incident frequency, agent execution latencies, and remediation effectiveness computed from live records.
          </p>
        </div>

        <button
          onClick={fetchAnalytics}
          className="px-3.5 py-2 rounded-lg bg-slate-800/80 hover:bg-slate-700/80 border border-slate-700/80 text-xs font-medium text-slate-300 transition-all flex items-center gap-2"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
          Refresh Metrics
        </button>
      </div>

      {/* KPI Row */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5">
        <div className="nexus-card p-5">
          <div className="flex items-center justify-between text-xs text-slate-400 uppercase tracking-wider">
            <span>Mean Time to Detect</span>
            <Zap className="w-4 h-4 text-cyan-400" />
          </div>
          <div className="mt-3 flex items-baseline gap-2">
            <span className="text-3xl font-bold text-slate-100 font-mono">
              {data ? `${Math.round((data.mttd_seconds / 60) * 10) / 10}m` : '0m'}
            </span>
            <span className="text-xs text-cyan-400 font-mono">({data?.mttd_seconds ?? 0}s)</span>
          </div>
          <div className="mt-2 text-xs text-slate-500 font-mono">
            Measured across {data?.total_incidents_handled ?? 0} incident(s)
          </div>
        </div>

        <div className="nexus-card p-5">
          <div className="flex items-center justify-between text-xs text-slate-400 uppercase tracking-wider">
            <span>Mean Time to Resolve</span>
            <Clock className="w-4 h-4 text-blue-400" />
          </div>
          <div className="mt-3 flex items-baseline gap-2">
            <span className="text-3xl font-bold text-slate-100 font-mono">
              {data ? `${Math.round((data.mttr_seconds / 60) * 10) / 10}m` : '0m'}
            </span>
            <span className="text-xs text-blue-400 font-mono">({data?.mttr_seconds ?? 0}s)</span>
          </div>
          <div className="mt-2 text-xs text-slate-500 font-mono">
            Resolved: {data?.resolved_incidents ?? 0}
          </div>
        </div>

        <div className="nexus-card p-5">
          <div className="flex items-center justify-between text-xs text-slate-400 uppercase tracking-wider">
            <span>Remediation Success Rate</span>
            <ShieldCheck className="w-4 h-4 text-emerald-400" />
          </div>
          <div className="mt-3 flex items-baseline gap-2">
            <span className="text-3xl font-bold text-slate-100 font-mono">
              {data?.resolution_success_rate ?? 0}%
            </span>
            <span className="text-xs text-emerald-400 font-mono">Verified</span>
          </div>
          <div className="mt-2 text-xs text-slate-500 font-mono">
            Total Executions: {data?.total_executions ?? 0}
          </div>
        </div>

        <div className="nexus-card p-5">
          <div className="flex items-center justify-between text-xs text-slate-400 uppercase tracking-wider">
            <span>Autonomous Ratio</span>
            <BarChart3 className="w-4 h-4 text-purple-400" />
          </div>
          <div className="mt-3 flex items-baseline gap-2">
            <span className="text-3xl font-bold text-slate-100 font-mono">
              {data?.autonomous_resolution_rate ?? 0}%
            </span>
            <span className="text-xs text-purple-400 font-mono">Auto-Policy</span>
          </div>
          <div className="mt-2 text-xs text-slate-500 font-mono">
            Availability: {data?.infrastructure_availability ?? 0}%
          </div>
        </div>
      </div>

      {/* Charts */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="nexus-card p-6 lg:col-span-2">
          <div className="flex items-center justify-between mb-4">
            <div>
              <h3 className="text-sm font-semibold text-slate-200">Daily Incident Frequency</h3>
              <p className="text-xs text-slate-400">Aggregated from real Incident detection timestamps</p>
            </div>
            <span className="text-xs font-mono text-slate-400">Total: {data?.total_incidents_handled ?? 0}</span>
          </div>
          <div className="h-72">
            {history.length > 0 ? (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={history}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1F2937" />
                  <XAxis dataKey="date" stroke="#64748B" fontSize={11} />
                  <YAxis stroke="#64748B" fontSize={11} allowDecimals={false} />
                  <Tooltip contentStyle={{ backgroundColor: '#111827', borderColor: '#374151', fontSize: '12px' }} />
                  <Bar dataKey="incidents" fill="#3B82F6" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            ) : (
              <div className="h-full flex items-center justify-center text-xs text-slate-500 font-mono">
                No historical incident records yet.
              </div>
            )}
          </div>
        </div>

        <div className="nexus-card p-6">
          <div className="flex items-center justify-between mb-4">
            <div>
              <h3 className="text-sm font-semibold text-slate-200">Severity Distribution</h3>
              <p className="text-xs text-slate-400">Real Incident Breakdown</p>
            </div>
            <PieIcon className="w-4 h-4 text-slate-400" />
          </div>
          <div className="h-72 flex items-center justify-center">
            {pieData.length > 0 ? (
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie data={pieData} cx="50%" cy="50%" innerRadius={60} outerRadius={90} paddingAngle={5} dataKey="value">
                    {pieData.map((entry, index) => (
                      <Cell key={`cell-${index}`} fill={SEVERITY_COLORS[entry.name] || '#3B82F6'} />
                    ))}
                  </Pie>
                  <Tooltip contentStyle={{ backgroundColor: '#111827', borderColor: '#374151', fontSize: '12px' }} />
                </PieChart>
              </ResponsiveContainer>
            ) : (
              <div className="text-xs text-slate-500 font-mono">No severity records yet.</div>
            )}
          </div>
        </div>
      </div>

      {/* Real Agent Performance & Recurring Resources */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="nexus-card p-6">
          <h3 className="text-sm font-semibold text-slate-200 mb-3">Agent Performance Telemetry</h3>
          <div className="divide-y divide-slate-800/60 text-xs font-mono">
            {(data?.agent_performance || []).map((ap) => (
              <div key={ap.agent_name} className="py-2.5 flex justify-between">
                <span className="text-slate-200">{ap.agent_name}</span>
                <span className="text-cyan-400">{ap.executions} runs • {ap.avg_duration_ms}ms avg</span>
              </div>
            ))}
            {(!data?.agent_performance || data.agent_performance.length === 0) && (
              <div className="py-6 text-center text-slate-500">No agent execution telemetry recorded yet.</div>
            )}
          </div>
        </div>

        <div className="nexus-card p-6">
          <h3 className="text-sm font-semibold text-slate-200 mb-3">Recurring Affected Resources</h3>
          <div className="divide-y divide-slate-800/60 text-xs font-mono">
            {(data?.recurring_resources || []).map((rr) => (
              <div key={rr.resource} className="py-2.5 flex justify-between">
                <span className="text-slate-200">{rr.resource}</span>
                <span className="text-amber-400">{rr.incident_count} incident(s)</span>
              </div>
            ))}
            {(!data?.recurring_resources || data.recurring_resources.length === 0) && (
              <div className="py-6 text-center text-slate-500">No recurring affected resources recorded yet.</div>
            )}
          </div>
        </div>
      </div>

      {/* Research Evaluation Matrix (Clearly Distinguished Benchmark Dataset) */}
      {benchmark && (
        <div className="nexus-card p-6 space-y-4">
          <div className="flex flex-col md:flex-row md:items-center justify-between gap-2">
            <div>
              <h3 className="text-sm font-semibold text-slate-200">
                Research Evaluation Matrix (Labeled Telemetry Benchmark)
              </h3>
              <p className="text-xs text-slate-400">
                Empirical comparison across {benchmark.total_samples} labeled test samples ({benchmark.positive_anomaly_samples} anomalies).
              </p>
            </div>
            <span className="text-[10px] px-2.5 py-0.5 rounded-full font-mono bg-amber-500/10 text-amber-300 border border-amber-500/30">
              {benchmark.source_type}
            </span>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs font-mono">
              <thead className="bg-slate-900/80 text-slate-400">
                <tr>
                  <th className="py-2 px-3">Configuration</th>
                  <th className="py-2 px-3">Precision</th>
                  <th className="py-2 px-3">Recall</th>
                  <th className="py-2 px-3">F1-Score</th>
                  <th className="py-2 px-3">FPR</th>
                  <th className="py-2 px-3">RCA Top-1 Accuracy</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {(benchmark.configurations || []).map((cfg) => (
                  <tr key={cfg.configuration}>
                    <td className="py-2 px-3 text-slate-200">{cfg.configuration}</td>
                    <td className="py-2 px-3 text-cyan-300">{cfg.precision}</td>
                    <td className="py-2 px-3 text-emerald-300">{cfg.recall}</td>
                    <td className="py-2 px-3 text-blue-300">{cfg.f1_score}</td>
                    <td className="py-2 px-3 text-slate-400">{cfg.false_positive_rate}</td>
                    <td className="py-2 px-3 text-amber-300">{cfg.rca_top1_accuracy_pct}%</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* RIO-MAP Predictive Risk & Business Reliability Intelligence */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {rioMap && (
          <div className="nexus-card p-6 space-y-3">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-semibold text-slate-200">RIO-MAP Live Risk Prediction ({rioMap.host})</h3>
              <span className="text-[10px] px-2 py-0.5 rounded font-mono bg-blue-500/10 text-blue-300 border border-blue-500/30">
                RISK {rioMap.risk_score}/100 ({rioMap.severity})
              </span>
            </div>
            <p className="text-xs text-slate-400">{rioMap.recommended_investigation}</p>
            <div className="text-xs font-mono text-slate-300 space-y-1">
              <div>IsolationForest Index: {rioMap.iforest_score} • LOF Index: {rioMap.lof_score}</div>
              {(rioMap.exhaustion_predictions || []).map((ex) => (
                <div key={ex.metric} className="text-amber-300">
                  Forecast: {ex.metric} ({ex.current_pct}%) projected to reach {ex.predicted_threshold_pct}% in ~{ex.estimated_minutes_to_threshold}m
                </div>
              ))}
            </div>
          </div>
        )}

        {bi && (
          <div className="nexus-card p-6 space-y-3">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-semibold text-slate-200">Reliability & Utilization Intelligence</h3>
              <span className="text-[10px] px-2 py-0.5 rounded font-mono bg-emerald-500/10 text-emerald-300 border border-emerald-500/30">
                HEALTH {bi.reliability?.executive_health_score}/100
              </span>
            </div>
            <div className="grid grid-cols-2 gap-2 text-xs font-mono">
              <div>Node SLI: <span className="text-cyan-300">{bi.reliability?.node_availability_sli_pct}%</span></div>
              <div>Endpoint SLI: <span className="text-cyan-300">{bi.reliability?.endpoint_availability_sli_pct}%</span></div>
              <div>SLO Target: <span className="text-slate-300">{bi.reliability?.slo_target_pct}%</span></div>
              <div>Error Budget Left: <span className="text-emerald-300">{bi.reliability?.error_budget_remaining_pct}%</span></div>
            </div>
            <div className="text-[11px] text-slate-400">
              {bi.utilization_and_cost?.cloud_cost_note}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

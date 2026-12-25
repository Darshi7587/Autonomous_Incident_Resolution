import React, { useState, useEffect } from 'react';
import {
  Activity,
  AlertTriangle,
  BrainCircuit,
  RefreshCw,
  TrendingUp,
  BarChart3
} from 'lucide-react';
import { nexusApi } from '../services/api';
import AnalyticsDashboard from './AnalyticsDashboard';

export default function PredictiveIntelligence() {
  const [rioMap, setRioMap] = useState(null);
  const [showMetricsTab, setShowMetricsTab] = useState('anomalies');
  const [loading, setLoading] = useState(true);

  const loadPredictive = async () => {
    try {
      const res = await nexusApi.getRioMapPredictions();
      setRioMap(res.data);
    } catch (err) {
      console.error('Failed loading predictive intelligence:', err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadPredictive();
  }, []);

  const pred = rioMap?.prediction || {};
  const detailed = rioMap?.anomalies_detailed || [];

  return (
    <div className="space-y-6 max-w-7xl mx-auto">
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 border-b border-slate-800/80 pb-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-100 flex items-center gap-2.5">
            <BrainCircuit className="w-6 h-6 text-indigo-400" />
            Predictive Failure Intelligence
            <span className="text-xs px-2.5 py-0.5 rounded-full font-mono bg-indigo-500/10 text-indigo-300 border border-indigo-500/20">
              RIO-MAP 5-LAYER ENGINE
            </span>
          </h1>
          <p className="text-sm text-slate-400 mt-1">
            Dynamic baselines (IQR/MAD), EWMA, CUSUM change-points, Isolation Forest, Local Outlier Factor, and temporal exhaustion forecasting.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <button
            onClick={() => setShowMetricsTab('anomalies')}
            className={`px-3.5 py-2 rounded-lg text-xs font-medium border ${
              showMetricsTab === 'anomalies'
                ? 'bg-indigo-600/20 text-indigo-300 border-indigo-500/40'
                : 'bg-slate-900/70 text-slate-400 border-slate-800'
            }`}
          >
            Anomaly Narratives &amp; Forecasts
          </button>
          <button
            onClick={() => setShowMetricsTab('evaluation')}
            className={`px-3.5 py-2 rounded-lg text-xs font-medium border flex items-center gap-1.5 ${
              showMetricsTab === 'evaluation'
                ? 'bg-indigo-600/20 text-indigo-300 border-indigo-500/40'
                : 'bg-slate-900/70 text-slate-400 border-slate-800'
            }`}
          >
            <BarChart3 className="w-3.5 h-3.5" /> SRE Analytics &amp; Benchmarks
          </button>
          <button
            onClick={loadPredictive}
            className="px-3 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 border border-slate-700 text-xs text-slate-200 flex items-center gap-1.5"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} /> Refresh
          </button>
        </div>
      </div>

      {showMetricsTab === 'evaluation' ? (
        <AnalyticsDashboard />
      ) : (
        <div className="space-y-6">
          {/* Live RIO-MAP Risk Assessment */}
          <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
            <div className="nexus-card p-5">
              <span className="text-[11px] font-mono uppercase text-slate-400">Live Host Risk Envelope</span>
              <div className="mt-2 flex items-baseline gap-2">
                <span className="text-3xl font-bold font-mono text-slate-100">{pred.risk_score ?? 0}</span>
                <span className={`text-xs font-mono px-2 py-0.5 rounded border ${
                  pred.severity === 'CRITICAL' || pred.severity === 'HIGH'
                    ? 'bg-rose-500/10 text-rose-400 border-rose-500/30'
                    : 'bg-emerald-500/10 text-emerald-400 border-emerald-500/30'
                }`}>
                  {pred.severity || 'LOW'}
                </span>
              </div>
              <div className="mt-2 text-xs text-slate-400 font-mono">
                Window observations: {rioMap?.samples_in_window ?? 0}
                {rioMap?.insufficient_history ? ' (warming dynamic baseline < 10 samples)' : ' (calibrated)'}
              </div>
            </div>

            <div className="nexus-card p-5 md:col-span-2">
              <span className="text-[11px] font-mono uppercase text-slate-400 flex items-center gap-1.5">
                <TrendingUp className="w-3.5 h-3.5 text-amber-400" /> Temporal Resource Exhaustion Forecasts
              </span>
              {(pred.exhaustion_predictions || []).length > 0 ? (
                <div className="mt-3 grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs font-mono">
                  {pred.exhaustion_predictions.map((f, idx) => (
                    <div key={idx} className="p-3 rounded-lg bg-amber-950/20 border border-amber-700/40">
                      <div className="text-amber-300 font-bold">{f.metric}</div>
                      <div className="text-slate-300 mt-1">
                        Current {f.current_pct}% • Slope +{f.slope_per_sample}/sample
                      </div>
                      <div className="text-amber-200 mt-0.5">
                        Est. {f.estimated_minutes_to_threshold} min to {f.predicted_threshold_pct}%
                      </div>
                    </div>
                  ))}
                </div>
              ) : (
                <div className="mt-3 p-3 rounded-lg bg-slate-900/50 border border-slate-800 text-xs text-slate-400 font-mono">
                  No positive CPU/Memory/Disk exhaustion trajectory detected above slope threshold.
                </div>
              )}
            </div>
          </div>

          {/* Structured Anomaly Explanations */}
          <div className="nexus-card p-6 space-y-4">
            <div className="flex items-center justify-between">
              <div>
                <h2 className="text-sm font-bold text-slate-100 uppercase tracking-wider flex items-center gap-2">
                  <AlertTriangle className="w-4 h-4 text-amber-400" />
                  Detected Anomalies &amp; Evidence Breakdown ({detailed.length})
                </h2>
                <p className="text-xs text-slate-400 mt-0.5">
                  Every detection records what changed, where, when it started, historical baseline, supporting metrics, logs, severity, and next step.
                </p>
              </div>
            </div>

            <div className="space-y-3">
              {detailed.map((a) => (
                <div key={a.id} className="p-4 rounded-xl bg-slate-900/60 border border-slate-800 space-y-2 text-xs">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-mono font-bold text-slate-100">{a.what_changed}</span>
                    <div className="flex items-center gap-2 font-mono text-[11px]">
                      <span className="px-2 py-0.5 rounded bg-slate-800 text-cyan-300">Confidence: {Math.round((a.confidence || 0) * 100)}%</span>
                      <span className="px-2 py-0.5 rounded bg-amber-500/10 text-amber-300 border border-amber-500/20">{a.severity}</span>
                    </div>
                  </div>
                  <div className="grid grid-cols-1 md:grid-cols-3 gap-2 text-[11px] font-mono text-slate-400">
                    <div><span className="text-slate-500">Where:</span> {a.where}</div>
                    <div><span className="text-slate-500">Started:</span> {a.started_at ? new Date(a.started_at).toLocaleString() : 'N/A'}</div>
                    <div><span className="text-slate-500">Source:</span> {a.supporting_metrics?.source}</div>
                  </div>
                  {a.related_logs && a.related_logs.length > 0 && (
                    <div className="p-2 rounded bg-slate-950/70 border border-slate-800 font-mono text-[10px] text-rose-300 truncate">
                      Correlated Log: {a.related_logs[0]}
                    </div>
                  )}
                  <div className="text-indigo-300 text-[11px]">
                    <span className="font-semibold">Recommended Investigation:</span> {a.recommended_investigation}
                  </div>
                </div>
              ))}
              {detailed.length === 0 && (
                <div className="py-10 text-center text-xs font-mono text-slate-500">
                  No anomaly alerts recorded yet. Baselines are actively observing real-time telemetry.
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

import React, { useState, useEffect } from 'react';
import { useSearchParams, useNavigate } from 'react-router-dom';
import {
  Clock,
  CheckCircle2,
  FileText,
  Activity,
  ShieldCheck,
  Terminal,
  ArrowLeft,
  RefreshCw,
  Sparkles,
  Play,
  GitBranch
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

export default function IncidentIntelligence() {
  const [searchParams] = useSearchParams();
  const incidentId = searchParams.get('id');
  const [incident, setIncident] = useState(null);
  const [loading, setLoading] = useState(true);
  const [actionLoading, setActionLoading] = useState(false);
  const [activeTab, setActiveTab] = useState('evidence');
  const navigate = useNavigate();
  const { addNotification } = useApp();

  const fetchIncidentDetails = async () => {
    try {
      if (!incidentId) {
        const all = await nexusApi.getIncidents({ limit: 1 });
        if (all.data && all.data.length > 0) {
          const detail = await nexusApi.getIncident(all.data[0].id);
          setIncident(detail.data);
        } else {
          setIncident(null);
        }
      } else {
        const detail = await nexusApi.getIncident(incidentId);
        setIncident(detail.data);
      }
    } catch (e) {
      console.error('Error fetching incident deep dive:', e);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    let active = true;
    let timerId = null;
    const poll = async () => {
      await fetchIncidentDetails();
      if (active) {
        timerId = setTimeout(poll, 8000);
      }
    };
    poll();
    return () => {
      active = false;
      if (timerId) clearTimeout(timerId);
    };
  }, [incidentId]);

  const handleRunInvestigation = async () => {
    if (!incident) return;
    setActionLoading(true);
    try {
      const res = await nexusApi.triggerInvestigation(incident.id);
      addNotification({
        type: 'success',
        title: 'Investigation Complete',
        message: `Executed ${res.data.agents_executed} agents. Status: ${res.data.status}.`,
        timestamp: new Date().toLocaleTimeString()
      });
      await fetchIncidentDetails();
    } catch (e) {
      addNotification({
        type: 'danger',
        title: 'Investigation Failed',
        message: e.response?.data?.detail || e.message,
        timestamp: new Date().toLocaleTimeString()
      });
    } finally {
      setActionLoading(false);
    }
  };

  const handleApprove = async () => {
    if (!incident?.remediation_plan) return;
    setActionLoading(true);
    try {
      const res = await nexusApi.approvePlan(
        incident.remediation_plan.id,
        'operator_admin',
        'Authorized execution from Incident Intelligence Console'
      );
      addNotification({
        type: res.data.status === 'EXECUTED_AND_VERIFIED' ? 'success' : 'danger',
        title: res.data.status === 'EXECUTED_AND_VERIFIED' ? 'Recovery Verified' : 'Rollback Triggered',
        message: `Plan ${incident.remediation_plan.action} -> ${res.data.status}.`,
        timestamp: new Date().toLocaleTimeString()
      });
      await fetchIncidentDetails();
    } catch (e) {
      addNotification({
        type: 'danger',
        title: 'Execution Failed',
        message: e.response?.data?.detail || e.message,
        timestamp: new Date().toLocaleTimeString()
      });
    } finally {
      setActionLoading(false);
    }
  };

  const handleReject = async () => {
    if (!incident?.remediation_plan) return;
    setActionLoading(true);
    try {
      await nexusApi.rejectPlan(incident.remediation_plan.id, 'operator_admin', 'Rejected by operator.');
      addNotification({
        type: 'danger',
        title: 'Remediation Rejected',
        message: 'Plan rejected. Incident escalated.',
        timestamp: new Date().toLocaleTimeString()
      });
      await fetchIncidentDetails();
    } catch (e) {
      console.error(e);
    } finally {
      setActionLoading(false);
    }
  };

  if (loading && !incident) {
    return (
      <div className="flex h-96 items-center justify-center">
        <RefreshCw className="w-8 h-8 text-blue-500 animate-spin" />
      </div>
    );
  }

  if (!incident) {
    return (
      <div className="nexus-card p-12 text-center space-y-3 max-w-xl mx-auto mt-10">
        <p className="text-slate-300 font-medium">No incidents recorded yet.</p>
        <p className="text-xs text-slate-500">
          Trigger a real chaos stress test from the Command Center or wait for the continuous detector to flag a statistical anomaly.
        </p>
        <button
          onClick={() => navigate('/')}
          className="px-4 py-2 rounded-lg bg-blue-600 text-white text-xs font-medium"
        >
          Go to Command Center
        </button>
      </div>
    );
  }

  const evidenceList = incident.rca?.supporting_evidence || [];

  return (
    <div className="space-y-6 max-w-7xl mx-auto">
      <div className="flex items-center justify-between">
        <button
          onClick={() => navigate('/incidents')}
          className="text-xs text-slate-400 hover:text-slate-200 flex items-center gap-1.5 transition-colors"
        >
          <ArrowLeft className="w-3.5 h-3.5" /> Back to Incidents
        </button>

        <div className="flex items-center gap-2">
          {!incident.rca && (
            <button
              onClick={handleRunInvestigation}
              disabled={actionLoading}
              className="px-3.5 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-medium flex items-center gap-1.5 disabled:opacity-50"
            >
              <Play className="w-3.5 h-3.5" />
              {actionLoading ? 'Running 13 Agents...' : 'Run 13-Agent Investigation'}
            </button>
          )}
          <button
            onClick={fetchIncidentDetails}
            className="px-3 py-1.5 rounded-lg bg-slate-800 border border-slate-700 text-xs text-slate-300 hover:text-white flex items-center gap-1.5"
          >
            <RefreshCw className="w-3.5 h-3.5" /> Refresh
          </button>
        </div>
      </div>

      {/* Incident Header Banner */}
      <div className="nexus-card p-6 relative overflow-hidden border-l-4 border-l-blue-500">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
          <div className="space-y-1.5">
            <div className="flex items-center gap-2 font-mono text-xs text-slate-400">
              <span>ID: {incident.id}</span>
              <span>•</span>
              <span>Detected: {incident.detection_time ? new Date(incident.detection_time).toLocaleString() : 'N/A'}</span>
            </div>
            <h1 className="text-xl font-bold text-slate-100">{incident.title}</h1>
            <p className="text-xs text-slate-400 max-w-3xl">{incident.description}</p>
          </div>

          <div className="flex items-center gap-3">
            <div className="text-right">
              <span className="text-[10px] text-slate-500 uppercase font-mono block">Severity</span>
              <span className="text-xs font-mono font-bold text-red-400 px-2.5 py-0.5 rounded bg-red-500/10 border border-red-500/20">
                {incident.severity}
              </span>
            </div>
            <div className="text-right">
              <span className="text-[10px] text-slate-500 uppercase font-mono block">Status</span>
              <span className="text-xs font-mono font-bold text-cyan-400 px-2.5 py-0.5 rounded bg-cyan-500/10 border border-cyan-500/20">
                {incident.status}
              </span>
            </div>
          </div>
        </div>

        <div className="mt-4 pt-4 border-t border-slate-800/80 flex flex-wrap items-center gap-2 text-xs">
          <span className="text-slate-400 font-mono">Affected Resources:</span>
          {(incident.affected_resources || []).map((r) => (
            <span key={r} className="px-2 py-0.5 rounded bg-slate-800 font-mono text-[11px] text-slate-200 border border-slate-700">
              {r}
            </span>
          ))}
        </div>
      </div>

      {/* Signature 11-Stage Evidence-Driven Autonomous Recovery Loop */}
      {(incident.recovery_loop_stages || []).length > 0 && (
        <div className="nexus-card p-5 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-xs font-bold uppercase tracking-wider text-cyan-300">
              Evidence-Driven Autonomous Recovery Loop (Traceable Stage Progression)
            </h2>
            <span className="text-[11px] font-mono text-slate-400">
              {incident.recovery_loop_stages.filter((s) => s.status === 'COMPLETED').length}/{incident.recovery_loop_stages.length} stages completed
            </span>
          </div>
          <div className="grid grid-cols-2 md:grid-cols-4 lg:grid-cols-6 gap-2 text-[11px] font-mono">
            {incident.recovery_loop_stages.map((st) => (
              <div
                key={st.stage}
                className={`p-2.5 rounded-lg border ${
                  st.status === 'COMPLETED'
                    ? 'bg-emerald-950/20 border-emerald-700/40 text-emerald-200'
                    : st.status === 'AWAITING_APPROVAL'
                      ? 'bg-amber-950/20 border-amber-700/40 text-amber-200'
                      : st.status === 'FAILED'
                        ? 'bg-rose-950/20 border-rose-700/40 text-rose-200'
                        : 'bg-slate-900/50 border-slate-800 text-slate-400'
                }`}
              >
                <div className="flex items-center justify-between text-[10px]">
                  <span>#{st.stage}</span>
                  <span className="font-bold">{st.status}</span>
                </div>
                <div className="font-semibold mt-1 text-slate-100">{st.name}</div>
                <div className="text-[10px] text-slate-400 mt-0.5 line-clamp-2">{st.detail}</div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Main Split Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 space-y-6">
          {/* RCA Card */}
          <div className="nexus-card p-6">
            <div className="flex items-center justify-between mb-4">
              <div className="flex items-center gap-2">
                <Sparkles className="w-5 h-5 text-indigo-400" />
                <h2 className="text-sm font-bold text-slate-100">Evidence-Backed Root Cause Analysis (RCA)</h2>
              </div>
              {incident.rca ? (
                <div className="flex items-center gap-2">
                  <span className="text-[10px] font-mono text-slate-400">{incident.rca.llm_model_used || 'evidence-synthesizer'}</span>
                  <span className="text-xs font-mono px-2 py-0.5 rounded bg-indigo-500/10 text-indigo-400 border border-indigo-500/20">
                    Confidence: {Math.round(incident.rca.confidence_score * 100)}%
                  </span>
                </div>
              ) : (
                <span className="text-xs font-mono text-slate-500">Pending RCA</span>
              )}
            </div>

            {incident.rca ? (
              <>
                <div className="p-4 rounded-lg bg-slate-900/60 border border-slate-800 text-xs text-slate-200 leading-relaxed font-mono">
                  {incident.rca.hypothesis}
                </div>
                <div className="mt-4 text-xs">
                  <span className="text-slate-400 font-semibold uppercase tracking-wider block mb-1">Blast Radius & Impact Assessment</span>
                  <p className="text-slate-300">{incident.rca.impact_assessment}</p>
                </div>
                {incident.rca.structured_rca && Object.keys(incident.rca.structured_rca).length > 0 && (
                  <div className="mt-4 pt-4 border-t border-slate-800/80 grid grid-cols-1 md:grid-cols-2 gap-3 text-[11px]">
                    {[
                      ['1. What Happened', incident.rca.structured_rca.what_happened],
                      ['2. Affected Components', (incident.rca.structured_rca.affected_components || []).join(', ')],
                      ['3. Started At', incident.rca.structured_rca.started_at],
                      ['4. What Changed', incident.rca.structured_rca.what_changed],
                      ['6. Likely Root Cause', incident.rca.structured_rca.likely_root_cause],
                      ['7. Cascade Impact', incident.rca.structured_rca.cascade_impact],
                      ['8. Recommended Action', incident.rca.structured_rca.recommended_action],
                      ['9. Confidence Rationale', incident.rca.structured_rca.confidence_explanation],
                      ['10. Verification Criteria', incident.rca.structured_rca.verification_criteria]
                    ].map(([label, val]) => val ? (
                      <div key={label} className="p-2.5 rounded bg-slate-900/50 border border-slate-800">
                        <span className="text-indigo-300 font-semibold block">{label}</span>
                        <span className="text-slate-300 font-mono">{val}</span>
                      </div>
                    ) : null)}
                  </div>
                )}
                {(incident.rca.alternative_hypotheses || []).length > 0 && (
                  <div className="mt-4 pt-3 border-t border-slate-800/80 text-[11px] space-y-1.5">
                    <span className="text-slate-400 font-semibold uppercase tracking-wider block">Alternative Possible Causes</span>
                    {incident.rca.alternative_hypotheses.map((alt, idx) => (
                      <div key={idx} className="p-2 rounded bg-slate-900/40 border border-slate-800/80 flex justify-between gap-2 font-mono">
                        <span className="text-amber-300">{alt.component}</span>
                        <span className="text-slate-400 flex-1">{alt.rationale}</span>
                        {alt.score != null && <span className="text-slate-300">score={alt.score}</span>}
                      </div>
                    ))}
                  </div>
                )}
              </>
            ) : (
              <div className="p-4 rounded-lg bg-slate-900/40 border border-slate-800 text-xs text-slate-400">
                RCA has not been completed yet. Click "Run 13-Agent Investigation" above to synthesize evidence.
              </div>
            )}
          </div>

          {/* Multi-Modal Telemetry Tabs: Evidence / Logs / Metrics / Traces / Agent Runs */}
          <div className="nexus-card p-6">
            <div className="flex flex-wrap items-center gap-2 border-b border-slate-800 pb-3 mb-4">
              {[
                { key: 'evidence', label: `Verified Evidence (${evidenceList.length})` },
                { key: 'logs', label: `Real Logs (${incident.logs?.length || 0})` },
                { key: 'metrics', label: `Metrics (${incident.metrics_history?.length || 0})` },
                { key: 'traces', label: `OTel Traces (${incident.traces?.length || 0})` },
                { key: 'agents', label: `Agent Runs (${incident.agent_executions?.length || 0})` }
              ].map((t) => (
                <button
                  key={t.key}
                  onClick={() => setActiveTab(t.key)}
                  className={`px-3 py-1.5 rounded-lg text-xs font-medium transition-all ${
                    activeTab === t.key
                      ? 'bg-blue-600/20 text-blue-300 border border-blue-500/30'
                      : 'text-slate-400 hover:text-slate-200 hover:bg-slate-800/60'
                  }`}
                >
                  {t.label}
                </button>
              ))}
            </div>

            {activeTab === 'evidence' && (
              <div className="space-y-3">
                {evidenceList.map((ev, idx) => (
                  <div key={idx} className="p-3.5 rounded-lg bg-slate-900/40 border border-slate-800/80 text-xs font-mono space-y-1">
                    <div className="flex items-center justify-between text-[11px]">
                      <span className="text-cyan-400 font-semibold">{ev.type}</span>
                      <span className="text-emerald-400">Observed Telemetry</span>
                    </div>
                    <div className="text-slate-300">{ev.evidence}</div>
                  </div>
                ))}
                {evidenceList.length === 0 && (
                  <div className="py-8 text-center text-xs text-slate-500 font-mono">No RCA evidence items recorded yet.</div>
                )}
              </div>
            )}

            {activeTab === 'logs' && (
              <div className="space-y-2 max-h-80 overflow-y-auto font-mono text-[11px]">
                {(incident.logs || []).map((l, idx) => (
                  <div key={idx} className="p-2.5 rounded bg-slate-950/70 border border-slate-800/80 text-slate-300">
                    <span className="text-indigo-400 mr-2">[{l.source}]</span>
                    {l.line}
                  </div>
                ))}
                {(!incident.logs || incident.logs.length === 0) && (
                  <div className="py-8 text-center text-slate-500">No error logs captured in window.</div>
                )}
              </div>
            )}

            {activeTab === 'metrics' && (
              <div className="h-64">
                {incident.metrics_history?.length > 0 ? (
                  <ResponsiveContainer width="100%" height="100%">
                    <AreaChart data={incident.metrics_history}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#1F2937" />
                      <XAxis dataKey="time" stroke="#64748B" fontSize={11} />
                      <YAxis stroke="#64748B" fontSize={11} domain={[0, 100]} />
                      <Tooltip contentStyle={{ backgroundColor: '#111827', borderColor: '#374151', fontSize: '12px' }} />
                      <Area type="monotone" dataKey="cpu" name="CPU %" stroke="#3B82F6" fill="#3B82F6" fillOpacity={0.2} isAnimationActive={false} />
                      <Area type="monotone" dataKey="memory" name="Memory %" stroke="#6366F1" fill="#6366F1" fillOpacity={0.15} isAnimationActive={false} />
                    </AreaChart>
                  </ResponsiveContainer>
                ) : (
                  <div className="h-full flex items-center justify-center text-xs text-slate-500 font-mono">
                    No metric history samples buffered yet.
                  </div>
                )}
              </div>
            )}

            {activeTab === 'traces' && (
              <div className="space-y-2 max-h-80 overflow-y-auto font-mono text-[11px]">
                {(incident.traces || []).map((tr, idx) => (
                  <div key={idx} className="p-2.5 rounded bg-slate-900/60 border border-slate-800 flex items-center justify-between">
                    <div>
                      <span className="text-cyan-400">{tr.operation}</span>
                      <span className="text-slate-500 ml-2">trace={tr.trace_id?.slice(0, 12)}</span>
                    </div>
                    <div className="flex items-center gap-3">
                      <span className={tr.status_code >= 500 ? 'text-rose-400' : 'text-emerald-400'}>HTTP {tr.status_code}</span>
                      <span className="text-slate-300">{tr.duration_ms}ms</span>
                    </div>
                  </div>
                ))}
                {(!incident.traces || incident.traces.length === 0) && (
                  <div className="py-8 text-center text-slate-500">No OpenTelemetry spans recorded yet.</div>
                )}
              </div>
            )}

            {activeTab === 'agents' && (
              <div className="space-y-2 max-h-80 overflow-y-auto text-xs">
                {(incident.agent_executions || []).map((ar) => (
                  <div key={ar.id} className="p-3 rounded bg-slate-900/60 border border-slate-800 flex items-start justify-between gap-3">
                    <div>
                      <div className="font-semibold text-indigo-300">{ar.agent_name}</div>
                      <div className="text-[11px] text-slate-400 mt-0.5">{ar.output_summary}</div>
                    </div>
                    <div className="text-right font-mono text-[11px] flex-shrink-0">
                      <div className="text-emerald-400">{ar.status}</div>
                      <div className="text-slate-500">{ar.duration_ms}ms</div>
                    </div>
                  </div>
                ))}
                {(!incident.agent_executions || incident.agent_executions.length === 0) && (
                  <div className="py-8 text-center text-slate-500 font-mono">No agent executions recorded for this incident yet.</div>
                )}
              </div>
            )}
          </div>

          {/* Correlated Alerts */}
          <div className="nexus-card p-6">
            <h2 className="text-sm font-bold text-slate-100 mb-3 flex items-center gap-2">
              <Activity className="w-4 h-4 text-amber-400" />
              Correlated Anomaly Alerts ({incident.alerts?.length || 0})
            </h2>
            <div className="divide-y divide-slate-800/60">
              {(incident.alerts || []).map((alert) => (
                <div key={alert.id} className="py-3 flex items-center justify-between text-xs">
                  <div>
                    <div className="font-semibold text-slate-200">{alert.title}</div>
                    <div className="text-[11px] text-slate-400 font-mono mt-0.5">
                      Metric: {alert.metric_name} • Observed: <span className="text-amber-400">{alert.current_value}</span>
                      {alert.baseline_value != null ? ` (Baseline: ${alert.baseline_value})` : ''}
                    </div>
                  </div>
                  <span className="font-mono text-xs px-2 py-0.5 rounded bg-amber-500/10 text-amber-400 border border-amber-500/20">
                    {alert.severity}
                  </span>
                </div>
              ))}
            </div>
          </div>
        </div>

        {/* Right Column: Remediation, Approvals & Timeline */}
        <div className="space-y-6">
          <div className="nexus-card p-6 border-t-2 border-t-emerald-500">
            <div className="flex items-center justify-between mb-3">
              <h2 className="text-sm font-bold text-slate-100 flex items-center gap-2">
                <ShieldCheck className="w-4 h-4 text-emerald-400" />
                Remediation Plan
              </h2>
              {incident.remediation_plan && (
                <span className={`text-[10px] font-mono px-2 py-0.5 rounded uppercase font-semibold ${
                  incident.remediation_plan.risk_level === 'HIGH' ? 'bg-red-500/10 text-red-400' : 'bg-amber-500/10 text-amber-400'
                }`}>
                  Risk: {incident.remediation_plan.risk_level}
                </span>
              )}
            </div>

            {incident.remediation_plan ? (
              <div className="space-y-4 text-xs">
                <div>
                  <span className="text-slate-500 text-[11px] uppercase tracking-wider block">Allowlisted Action</span>
                  <div className="font-mono text-emerald-400 font-semibold text-sm mt-0.5">
                    {incident.remediation_plan.action}
                  </div>
                  <div className="text-slate-400 font-mono text-[11px]">
                    Target: {incident.remediation_plan.target}
                  </div>
                </div>

                <div>
                  <span className="text-slate-500 text-[11px] uppercase tracking-wider block">Verification Criteria</span>
                  <div className="text-slate-300 mt-0.5">{incident.remediation_plan.verification_criteria}</div>
                </div>

                <div>
                  <span className="text-slate-500 text-[11px] uppercase tracking-wider block">Rollback Strategy</span>
                  <div className="text-slate-400 font-mono text-[11px] mt-0.5">{incident.remediation_plan.rollback_procedure}</div>
                </div>

                {incident.status === 'AWAITING_APPROVAL' && (
                  <div className="pt-3 border-t border-slate-800 flex items-center gap-2">
                    <button
                      onClick={handleApprove}
                      disabled={actionLoading}
                      className="flex-1 py-2 px-3 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white font-medium text-xs transition-all disabled:opacity-50"
                    >
                      {actionLoading ? 'Executing...' : 'Approve & Execute'}
                    </button>
                    <button
                      onClick={handleReject}
                      disabled={actionLoading}
                      className="py-2 px-3 rounded-lg bg-rose-600/20 hover:bg-rose-600/30 text-rose-300 border border-rose-500/30 font-medium text-xs transition-all disabled:opacity-50"
                    >
                      Reject
                    </button>
                  </div>
                )}

                {incident.status === 'RESOLVED' && (
                  <div className="p-3 rounded-lg bg-emerald-950/40 border border-emerald-800/80 text-emerald-300 text-xs font-mono flex items-center gap-2">
                    <CheckCircle2 className="w-4 h-4 text-emerald-400 flex-shrink-0" />
                    Independent recovery verification passed.
                  </div>
                )}
              </div>
            ) : (
              <div className="py-6 text-center text-slate-500 text-xs">No remediation plan generated yet.</div>
            )}
          </div>

          {/* Real Execution & Verification Output */}
          {incident.executions?.length > 0 && (
            <div className="nexus-card p-6 space-y-3">
              <h2 className="text-sm font-bold text-slate-100 flex items-center gap-2">
                <Terminal className="w-4 h-4 text-cyan-400" />
                Execution & Verification Logs
              </h2>
              {incident.executions.map((ex) => (
                <div key={ex.id} className="p-3 rounded-lg bg-slate-950/80 border border-slate-800 text-[11px] font-mono space-y-1.5">
                  <div className="flex justify-between">
                    <span className="text-emerald-400">{ex.action} ({ex.status})</span>
                    <span className="text-slate-500">{ex.duration_ms}ms • exit={ex.exit_code}</span>
                  </div>
                  {ex.stdout && <div className="text-slate-300">{ex.stdout}</div>}
                  {ex.stderr && <div className="text-rose-400">{ex.stderr}</div>}
                </div>
              ))}
            </div>
          )}

          {/* Timeline */}
          <div className="nexus-card p-6">
            <h2 className="text-sm font-bold text-slate-100 mb-4 flex items-center gap-2">
              <Clock className="w-4 h-4 text-blue-400" />
              Investigation Timeline
            </h2>
            <div className="relative pl-6 space-y-4 border-l border-slate-800">
              {(incident.events || []).map((ev) => (
                <div key={ev.id} className="relative text-xs">
                  <div className="absolute -left-[31px] top-1 w-2.5 h-2.5 rounded-full bg-blue-500 ring-4 ring-[#111827]" />
                  <div className="font-semibold text-slate-200">{ev.type}</div>
                  <div className="text-slate-400 mt-0.5">{ev.message}</div>
                  <div className="text-[10px] text-slate-500 font-mono mt-1">
                    {ev.created_at ? new Date(ev.created_at).toLocaleTimeString() : 'N/A'} • {ev.agent || 'Orchestrator'}
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

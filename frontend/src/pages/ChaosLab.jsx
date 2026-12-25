import React, { useState, useEffect } from 'react';
import {
  Flame,
  Play,
  RefreshCw,
  CheckCircle2,
  XCircle,
  FlaskConical,
  AlertTriangle
} from 'lucide-react';
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
  Legend
} from 'recharts';
import { nexusApi } from '../services/api';
import { useApp } from '../context/AppContext';

export default function ChaosLab() {
  const [scenarios, setScenarios] = useState([]);
  const [experiments, setExperiments] = useState([]);
  const [benchmark, setBenchmark] = useState(null);
  const [lastRunResult, setLastRunResult] = useState(null);
  const [runningScenario, setRunningScenario] = useState(null);
  const [runningBench, setRunningBench] = useState(false);
  const { addNotification } = useApp();

  const loadData = async () => {
    try {
      const [sRes, eRes, bRes] = await Promise.allSettled([
        nexusApi.getChaosLabScenarios(),
        nexusApi.getChaosExperiments(25),
        nexusApi.getResearchBenchmark()
      ]);
      if (sRes.status === 'fulfilled') setScenarios(sRes.value.data?.scenarios || []);
      if (eRes.status === 'fulfilled') setExperiments(eRes.value.data?.experiments || []);
      if (bRes.status === 'fulfilled') setBenchmark(bRes.value.data || null);
    } catch (err) {
      console.error('Failed loading Chaos Lab:', err);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const handleRunScenario = async (scenarioId) => {
    setRunningScenario(scenarioId);
    try {
      const res = await nexusApi.runChaosExperiment(scenarioId, 'isolated-chaos-lab');
      setLastRunResult(res.data);
      addNotification({
        type: res.data?.recovery_verified ? 'success' : 'warning',
        title: `Experiment: ${scenarioId}`,
        message: `Status=${res.data?.status} • MTTD=${res.data?.mttd_seconds}s • MTTR=${res.data?.mttr_seconds}s`,
        timestamp: new Date().toLocaleTimeString()
      });
      await loadData();
    } catch (err) {
      addNotification({
        type: 'danger',
        title: 'Experiment Error',
        message: err.response?.data?.detail || err.message,
        timestamp: new Date().toLocaleTimeString()
      });
    } finally {
      setRunningScenario(null);
    }
  };

  const handleRunBenchmark = async () => {
    setRunningBench(true);
    try {
      const res = await nexusApi.runResearchBenchmark();
      setBenchmark(res.data);
      addNotification({
        type: 'success',
        title: 'Research Benchmark Completed',
        message: 'Updated docs/RESEARCH_RESULTS.md with empirical measurements.',
        timestamp: new Date().toLocaleTimeString()
      });
    } catch (err) {
      addNotification({
        type: 'danger',
        title: 'Benchmark Failed',
        message: err.response?.data?.detail || err.message,
        timestamp: new Date().toLocaleTimeString()
      });
    } finally {
      setRunningBench(false);
    }
  };

  const benchChartData = (benchmark?.configurations || []).map((c) => ({
    name: c.configuration.split('.')[0],
    full: c.configuration,
    F1: Math.round((c.f1_score || 0) * 100),
    Recall: Math.round((c.recall || 0) * 100),
    RCA_Top1: c.rca_top1_accuracy_pct
  }));

  return (
    <div className="space-y-8 max-w-7xl mx-auto">
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-100 flex items-center gap-2.5">
            Isolated Chaos Engineering & Research Lab
            <span className="text-xs px-2.5 py-0.5 rounded-full font-mono bg-amber-500/10 text-amber-300 border border-amber-500/30">
              CONTROLLED TEST ENVIRONMENT
            </span>
          </h1>
          <p className="text-sm text-slate-400 mt-1">
            Reproducible failure injection restricted to isolated test targets plus comparative 4-stage AIOps research benchmark.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <button
            onClick={async () => {
              const res = await nexusApi.stopChaosExperiments();
              addNotification({ type: 'info', title: 'Chaos Stopped', message: `Halted ${res.data?.count ?? 0} active test task(s).`, timestamp: new Date().toLocaleTimeString() });
            }}
            className="px-3.5 py-2 rounded-lg bg-rose-600/20 hover:bg-rose-600/30 border border-rose-500/30 text-xs font-medium text-rose-200 flex items-center gap-1.5"
          >
            <XCircle className="w-3.5 h-3.5" /> Stop Active Chaos
          </button>
          <button
            onClick={loadData}
            className="px-3.5 py-2 rounded-lg bg-slate-800/80 hover:bg-slate-700/80 border border-slate-700/80 text-xs font-medium text-slate-300 flex items-center gap-2"
          >
            <RefreshCw className="w-3.5 h-3.5" /> Refresh Lab
          </button>
        </div>
      </div>

      {/* Explicit Isolation Banner */}
      <div className="p-4 rounded-xl bg-amber-950/20 border border-amber-700/40 flex items-start gap-3 text-xs text-amber-200">
        <AlertTriangle className="w-4 h-4 text-amber-400 shrink-0 mt-0.5" />
        <div>
          <span className="font-bold">DataProvenance Notice:</span> Scenarios and benchmark scores on this page come from{' '}
          <span className="font-mono underline">CONTROLLED_TEST_ENVIRONMENT</span> /{' '}
          <span className="font-mono underline">CONTROLLED_LABELED_BENCHMARK</span>, completely separate from live production infrastructure telemetry.
        </div>
      </div>

      {lastRunResult && (
        <div className="nexus-card p-5 space-y-3 border-l-4 border-l-amber-400">
          <div className="flex items-center justify-between text-xs">
            <span className="font-bold text-amber-200 uppercase font-mono">
              Live Scenario Trace: {lastRunResult.scenario} ({lastRunResult.id})
            </span>
            <button onClick={() => setLastRunResult(null)} className="text-slate-400 hover:text-white">Dismiss</button>
          </div>
          <div className="grid grid-cols-2 md:grid-cols-6 gap-2 text-[11px] font-mono">
            {[
              ['1. Inject Fault', lastRunResult.scenario, true],
              ['2. Detect (MTTD)', `${lastRunResult.mttd_seconds}s`, true],
              ['3. RCA Synthesis', lastRunResult.rca_summary, true],
              ['4. Remediate (MTTR)', `${lastRunResult.mttr_seconds}s`, lastRunResult.status === 'COMPLETED'],
              ['5. Verification', lastRunResult.recovery_verified ? 'VERIFIED' : 'ESCALATED', lastRunResult.recovery_verified],
              ['6. Final Outcome', lastRunResult.status, lastRunResult.status === 'COMPLETED']
            ].map(([label, detail, ok]) => (
              <div key={label} className={`p-2.5 rounded border ${ok ? 'bg-emerald-950/20 border-emerald-700/40 text-emerald-200' : 'bg-amber-950/20 border-amber-700/40 text-amber-200'}`}>
                <div className="font-bold text-[10px]">{label}</div>
                <div className="text-slate-200 mt-0.5 line-clamp-2">{detail}</div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Fault Injection Cards */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
        {scenarios.map((sc) => (
          <div key={sc.id} className="nexus-card p-5 flex flex-col justify-between gap-4">
            <div>
              <div className="flex items-center gap-2 text-sm font-bold text-slate-100">
                <Flame className="w-4 h-4 text-amber-400" /> {sc.id}
              </div>
              <p className="text-xs text-slate-400 mt-2 leading-relaxed">{sc.description}</p>
            </div>
            <button
              onClick={() => handleRunScenario(sc.id)}
              disabled={runningScenario === sc.id}
              className="w-full py-2 rounded-lg bg-amber-600/20 hover:bg-amber-600/30 border border-amber-500/30 text-amber-200 text-xs font-medium flex items-center justify-center gap-2 disabled:opacity-50"
            >
              <Play className="w-3.5 h-3.5" />
              {runningScenario === sc.id ? 'Running Experiment...' : 'Run Isolated Experiment'}
            </button>
          </div>
        ))}
      </div>

      {/* Comparative Research Benchmark Matrix */}
      <div className="nexus-card p-6 space-y-5">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-3">
          <div>
            <h2 className="text-base font-bold text-slate-100 flex items-center gap-2">
              <FlaskConical className="w-4 h-4 text-cyan-400" />
              4-Stage Comparative Research Benchmark
            </h2>
            <p className="text-xs text-slate-400 mt-0.5">
              Static Threshold vs Statistical/ML (IQR+CUSUM+IForest) vs Dependency-Aware RCA vs Complete RIO Workflow
            </p>
          </div>
          <button
            onClick={handleRunBenchmark}
            disabled={runningBench}
            className="px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-500 text-xs font-medium text-white disabled:opacity-50"
          >
            {runningBench ? 'Evaluating...' : 'Re-Run Research Benchmark'}
          </button>
        </div>

        {benchmark && (
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 items-center">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs font-mono">
                <thead className="bg-slate-900/90 text-slate-400">
                  <tr>
                    <th className="py-2 px-3">Config</th>
                    <th className="py-2 px-3">Prec</th>
                    <th className="py-2 px-3">Recall</th>
                    <th className="py-2 px-3">F1</th>
                    <th className="py-2 px-3">FPR</th>
                    <th className="py-2 px-3">RCA Top-1</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/60">
                  {benchmark.configurations.map((c) => (
                    <tr key={c.configuration}>
                      <td className="py-2.5 px-3 text-slate-200">{c.configuration}</td>
                      <td className="py-2.5 px-3 text-cyan-300">{c.precision}</td>
                      <td className="py-2.5 px-3 text-emerald-300">{c.recall}</td>
                      <td className="py-2.5 px-3 text-blue-300">{c.f1_score}</td>
                      <td className="py-2.5 px-3 text-slate-400">{c.false_positive_rate}</td>
                      <td className="py-2.5 px-3 text-amber-300">{c.rca_top1_accuracy_pct}%</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="h-60">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={benchChartData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                  <XAxis dataKey="name" stroke="#94A3B8" fontSize={11} />
                  <YAxis stroke="#94A3B8" fontSize={11} domain={[0, 100]} />
                  <Tooltip contentStyle={{ backgroundColor: '#0F172A', borderColor: '#334155', fontSize: '12px' }} />
                  <Legend />
                  <Bar dataKey="Recall" name="Recall (%)" fill="#10B981" radius={[3, 3, 0, 0]} />
                  <Bar dataKey="F1" name="F1 (%)" fill="#3B82F6" radius={[3, 3, 0, 0]} />
                  <Bar dataKey="RCA_Top1" name="RCA Top-1 (%)" fill="#F59E0B" radius={[3, 3, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
        )}
      </div>

      {/* Executed Chaos Experiments History */}
      <div className="nexus-card overflow-hidden">
        <div className="px-5 py-4 border-b border-slate-800">
          <h3 className="text-sm font-semibold text-slate-200">Experiment Audit History ({experiments.length})</h3>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-900/90 text-slate-400 font-mono uppercase text-[11px]">
              <tr>
                <th className="py-2.5 px-4">ID</th>
                <th className="py-2.5 px-4">Scenario</th>
                <th className="py-2.5 px-4">Status</th>
                <th className="py-2.5 px-4">MTTD</th>
                <th className="py-2.5 px-4">MTTR</th>
                <th className="py-2.5 px-4">Verified</th>
                <th className="py-2.5 px-4">Summary</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60 font-mono">
              {experiments.map((exp) => (
                <tr key={exp.id}>
                  <td className="py-2.5 px-4 text-slate-400">{exp.id}</td>
                  <td className="py-2.5 px-4 text-slate-200">{exp.scenario}</td>
                  <td className="py-2.5 px-4">{exp.status}</td>
                  <td className="py-2.5 px-4 text-cyan-300">{exp.mttd_seconds}s</td>
                  <td className="py-2.5 px-4 text-indigo-300">{exp.mttr_seconds}s</td>
                  <td className="py-2.5 px-4">
                    {exp.recovery_verified ? (
                      <CheckCircle2 className="w-4 h-4 text-emerald-400" />
                    ) : (
                      <XCircle className="w-4 h-4 text-amber-400" />
                    )}
                  </td>
                  <td className="py-2.5 px-4 text-slate-400 max-w-md truncate">{exp.rca_summary}</td>
                </tr>
              ))}
              {experiments.length === 0 && (
                <tr>
                  <td colSpan="7" className="py-8 text-center text-slate-500">
                    No chaos experiments recorded yet. Run any scenario above to measure MTTD & MTTR.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

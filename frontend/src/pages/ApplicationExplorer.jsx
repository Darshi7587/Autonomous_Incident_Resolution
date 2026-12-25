import React, { useState, useEffect, useRef } from 'react';
import {
  Cpu,
  Activity,
  RefreshCw,
  ShieldAlert,
  Plus,
  Trash2,
  Terminal,
  Clock,
  Search,
  AlertCircle,
  Server,
  Layers,
  GitBranch,
  X,
  Eye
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

function formatUptime(seconds) {
  const sec = Math.max(0, Math.floor(seconds || 0));
  if (sec < 60) return `${sec}s`;
  const mins = Math.floor(sec / 60);
  if (mins < 60) return `${mins}m ${sec % 60}s`;
  const hrs = Math.floor(mins / 60);
  if (hrs < 24) return `${hrs}h ${mins % 60}m`;
  const days = Math.floor(hrs / 24);
  return `${days}d ${hrs % 24}h`;
}

export default function ApplicationExplorer() {
  const [processes, setProcesses] = useState([]);
  const [groupedApps, setGroupedApps] = useState([]);
  const [processTree, setProcessTree] = useState([]);
  const [services, setServices] = useState([]);
  const [watched, setWatched] = useState([]);
  const [activeTab, setActiveTab] = useState('processes');
  const [selectedProcess, setSelectedProcess] = useState(null);
  const [selectedNode, setSelectedNode] = useState(null);
  const [detailModal, setDetailModal] = useState(null);
  const [history, setHistory] = useState([]);
  const [sortBy, setSortBy] = useState('cpu_percent');
  const [statusFilter, setStatusFilter] = useState('ALL');
  const [minMemFilter, setMinMemFilter] = useState('0');
  const [searchQuery, setSearchQuery] = useState('');
  const [page, setPage] = useState(1);
  const pageSize = 25;
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState(null);
  const [newAppName, setNewAppName] = useState('');
  const [newHostName, setNewHostName] = useState('');
  const { addNotification } = useApp();

  const selectedRef = useRef({ process: null, node: null });
  selectedRef.current = { process: selectedProcess, node: selectedNode };

  const fetchProcessHistory = async (procName, nodeName) => {
    if (!procName) return;
    try {
      const res = await nexusApi.getProcessHistory(procName, nodeName);
      const rawHist = Array.isArray(res.data) ? res.data : (res.data?.history || []);
      setHistory(rawHist.map((pt) => ({
        time: pt.time || (pt.timestamp ? new Date(pt.timestamp).toLocaleTimeString() : ''),
        cpu: pt.cpu_percent ?? 0,
        memory: pt.memory_mb ?? 0
      })));
    } catch (err) {
      console.error('Failed loading process history:', err);
    }
  };

  const fetchAll = async () => {
    try {
      setErrorMsg(null);
      const minMb = parseFloat(minMemFilter) || 0;
      const [pRes, gRes, tRes, sRes, wRes] = await Promise.allSettled([
        nexusApi.getProcesses(500, sortBy, searchQuery, false, statusFilter, minMb),
        nexusApi.getGroupedApps(searchQuery),
        nexusApi.getProcessTree(),
        nexusApi.getServices(50),
        nexusApi.getWatchedApps()
      ]);

      const plist = pRes.status === 'fulfilled' && Array.isArray(pRes.value.data) ? pRes.value.data : [];
      if (pRes.status === 'rejected') {
        setErrorMsg(pRes.reason?.response?.data?.detail || pRes.reason?.message || 'Failed to fetch OS process telemetry');
      }
      setProcesses(plist);
      if (gRes.status === 'fulfilled' && Array.isArray(gRes.value.data)) setGroupedApps(gRes.value.data);
      if (tRes.status === 'fulfilled' && Array.isArray(tRes.value.data)) setProcessTree(tRes.value.data);
      if (sRes.status === 'fulfilled' && Array.isArray(sRes.value.data)) setServices(sRes.value.data);
      if (wRes.status === 'fulfilled' && Array.isArray(wRes.value.data)) setWatched(wRes.value.data);

      let activeProc = selectedRef.current.process;
      let activeNode = selectedRef.current.node;

      if (!activeProc && plist.length > 0) {
        activeProc = plist[0].process_name;
        activeNode = plist[0].node_name;
        setSelectedProcess(activeProc);
        setSelectedNode(activeNode);
      }

      if (activeProc) {
        await fetchProcessHistory(activeProc, activeNode);
      }
    } catch (err) {
      setErrorMsg(err.message || 'Failed to fetch OS process telemetry');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    setPage(1);
    let active = true;
    let timerId = null;
    const poll = async () => {
      await fetchAll();
      if (active) {
        timerId = setTimeout(poll, 5000);
      }
    };
    poll();
    return () => {
      active = false;
      if (timerId) clearTimeout(timerId);
    };
  }, [sortBy, searchQuery, statusFilter, minMemFilter]);

  const handleSelectProcess = (p) => {
    setSelectedProcess(p.process_name);
    setSelectedNode(p.node_name);
    fetchProcessHistory(p.process_name, p.node_name);
  };

  const handleInspectPid = async (e, p) => {
    e.stopPropagation();
    try {
      const res = await nexusApi.getProcessDetail(p.pid);
      setDetailModal(res.data);
    } catch (err) {
      setDetailModal(p);
    }
  };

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

  const totalPages = Math.max(1, Math.ceil(processes.length / pageSize));
  const safePage = Math.min(page, totalPages);
  const pagedProcesses = processes.slice((safePage - 1) * pageSize, safePage * pageSize);
  const detectedBrowsers = groupedApps.filter((g) => (g.category || '').startsWith('Browser Runtime'));

  return (
    <div className="space-y-6 max-w-7xl mx-auto">
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-100 flex items-center gap-2.5">
            Application & Process Intelligence
            <span className="text-xs px-2.5 py-0.5 rounded-full font-mono bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
              LIVE OS TELEMETRY
            </span>
          </h1>
          <p className="text-sm text-slate-400 mt-1">
            Cross-platform process enumeration, parent-child tree, application behavior baselines, and crash watchlists.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="relative">
            <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-2.5" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search name, PID, path, host..."
              className="pl-8 pr-3 py-2 rounded-lg bg-slate-900 border border-slate-700 text-xs text-slate-100 w-52"
            />
          </div>
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="px-2.5 py-2 rounded-lg bg-slate-900 border border-slate-700 text-xs text-slate-200 font-mono"
          >
            <option value="ALL">Status: All</option>
            <option value="running">running</option>
            <option value="stopped">stopped</option>
          </select>
          <select
            value={minMemFilter}
            onChange={(e) => setMinMemFilter(e.target.value)}
            className="px-2.5 py-2 rounded-lg bg-slate-900 border border-slate-700 text-xs text-slate-200 font-mono"
          >
            <option value="0">Mem: All</option>
            <option value="50">&ge; 50 MB</option>
            <option value="150">&ge; 150 MB</option>
          </select>
          <select
            value={sortBy}
            onChange={(e) => setSortBy(e.target.value)}
            className="px-2.5 py-2 rounded-lg bg-slate-900 border border-slate-700 text-xs text-slate-200 font-mono"
          >
            <option value="cpu_percent">Sort: CPU %</option>
            <option value="memory_mb">Sort: Memory MB</option>
            <option value="process_name">Sort: Name</option>
            <option value="pid">Sort: PID</option>
            <option value="uptime_seconds">Sort: Uptime</option>
          </select>
          <button
            onClick={async () => {
              setLoading(true);
              try {
                await nexusApi.getProcesses(500, sortBy, searchQuery, true);
              } finally {
                await fetchAll();
              }
            }}
            className="px-3.5 py-2 rounded-lg bg-slate-800/80 hover:bg-slate-700/80 border border-slate-700/80 text-xs font-medium text-slate-300 flex items-center gap-2"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
            Refresh
          </button>
        </div>
      </div>

      {errorMsg && (
        <div className="p-4 rounded-xl bg-rose-950/30 border border-rose-700/50 text-xs text-rose-200 flex items-center gap-2.5 font-mono">
          <AlertCircle className="w-4 h-4 text-rose-400 shrink-0" />
          <span>{errorMsg}</span>
        </div>
      )}

      {/* Privacy-Preserving Browser Runtime Recognition Banner */}
      <div className="p-3.5 rounded-xl bg-slate-900/80 border border-slate-800 text-xs text-slate-300 flex flex-wrap items-center justify-between gap-2">
        <div>
          <span className="font-semibold text-cyan-300">Browser Process Visibility:</span>{' '}
          {detectedBrowsers.length > 0
            ? `Active browser runtimes detected: ${detectedBrowsers.map((b) => `${b.process_name} (${b.instance_count} proc, ${b.total_memory_mb} MB)`).join(' • ')}.`
            : 'No browser runtime active.'}{' '}
          <span className="text-slate-400">OS monitor collects process CPU/RAM only — individual tab URLs and browsing history remain strictly private.</span>
        </div>
      </div>

      {/* Selected Process Resource History Chart */}
      <div className="nexus-card p-5">
        <div className="flex items-center justify-between mb-3">
          <div>
            <h2 className="text-sm font-semibold text-slate-200 flex items-center gap-2">
              <Activity className="w-4 h-4 text-cyan-400" />
              Resource Consumption History:{' '}
              <span className="font-mono text-cyan-300">
                {selectedProcess ? `${selectedProcess}${selectedNode ? ` (${selectedNode})` : ''}` : 'None Selected'}
              </span>
            </h2>
            <p className="text-xs text-slate-400 mt-0.5">
              Aggregated CPU (%) and Memory (MB) across active instances of the selected application (updates every 5s).
            </p>
          </div>
          <span className="text-[11px] font-mono text-slate-500">{history.length} sample(s)</span>
        </div>

        <div className="h-52">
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
              Collecting rolling samples for {selectedProcess || 'process'} — updating automatically.
            </div>
          )}
        </div>
      </div>

      {/* View Switcher Tabs */}
      <div className="flex items-center gap-2 border-b border-slate-800 pb-2 text-xs font-medium">
        <button
          onClick={() => setActiveTab('processes')}
          className={`px-3.5 py-1.5 rounded-lg flex items-center gap-1.5 ${
            activeTab === 'processes' ? 'bg-blue-600/20 text-blue-300 border border-blue-500/30' : 'text-slate-400 hover:text-slate-200'
          }`}
        >
          <Cpu className="w-3.5 h-3.5" /> Process Table ({processes.length})
        </button>
        <button
          onClick={() => setActiveTab('grouped')}
          className={`px-3.5 py-1.5 rounded-lg flex items-center gap-1.5 ${
            activeTab === 'grouped' ? 'bg-blue-600/20 text-blue-300 border border-blue-500/30' : 'text-slate-400 hover:text-slate-200'
          }`}
        >
          <Layers className="w-3.5 h-3.5" /> Grouped Apps & Baselines ({groupedApps.length})
        </button>
        <button
          onClick={() => setActiveTab('tree')}
          className={`px-3.5 py-1.5 rounded-lg flex items-center gap-1.5 ${
            activeTab === 'tree' ? 'bg-blue-600/20 text-blue-300 border border-blue-500/30' : 'text-slate-400 hover:text-slate-200'
          }`}
        >
          <GitBranch className="w-3.5 h-3.5" /> Process Tree ({processTree.length})
        </button>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 nexus-card overflow-hidden">
          {activeTab === 'processes' && (
            <>
              <div className="px-5 py-3.5 border-b border-slate-800 flex items-center justify-between text-xs">
                <span className="font-semibold text-slate-200">
                  Running Processes ({processes.length}) • Page {safePage}/{totalPages}
                </span>
                <div className="flex items-center gap-2 font-mono">
                  <button
                    disabled={safePage <= 1}
                    onClick={() => setPage((p) => Math.max(1, p - 1))}
                    className="px-2 py-1 rounded bg-slate-800 disabled:opacity-40 text-slate-200"
                  >
                    Prev
                  </button>
                  <button
                    disabled={safePage >= totalPages}
                    onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                    className="px-2 py-1 rounded bg-slate-800 disabled:opacity-40 text-slate-200"
                  >
                    Next
                  </button>
                </div>
              </div>
              <div className="overflow-x-auto max-h-[460px]">
                <table className="w-full text-left text-xs">
                  <thead className="bg-slate-900/90 text-slate-400 font-mono uppercase text-[11px] sticky top-0">
                    <tr>
                      <th className="py-2.5 px-3">PID</th>
                      <th className="py-2.5 px-3">PPID</th>
                      <th className="py-2.5 px-3">Process</th>
                      <th className="py-2.5 px-3">Host</th>
                      <th className="py-2.5 px-3">CPU %</th>
                      <th className="py-2.5 px-3">Memory</th>
                      <th className="py-2.5 px-3">Uptime</th>
                      <th className="py-2.5 px-3 text-right">Inspect</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/60">
                    {pagedProcesses.map((p) => (
                      <tr
                        key={`${p.node_name}-${p.pid}-${p.process_name}`}
                        onClick={() => handleSelectProcess(p)}
                        className={`cursor-pointer hover:bg-slate-800/40 transition-colors ${
                          selectedProcess === p.process_name ? 'bg-blue-950/30 border-l-2 border-blue-400' : ''
                        }`}
                      >
                        <td className="py-2 px-3 font-mono text-slate-400">{p.pid}</td>
                        <td className="py-2 px-3 font-mono text-slate-500">{p.ppid ?? '--'}</td>
                        <td className="py-2 px-3 font-mono font-medium text-slate-200">{p.process_name}</td>
                        <td className="py-2 px-3 font-mono text-slate-400">{p.node_name}</td>
                        <td className="py-2 px-3 font-mono text-cyan-300">{p.cpu_percent}%</td>
                        <td className="py-2 px-3 font-mono text-emerald-300">{p.memory_mb} MB</td>
                        <td className="py-2 px-3 font-mono text-slate-400">{formatUptime(p.uptime_seconds)}</td>
                        <td className="py-2 px-3 text-right">
                          <button
                            onClick={(e) => handleInspectPid(e, p)}
                            className="p-1 rounded bg-slate-800 hover:bg-slate-700 text-slate-300"
                            title="Inspect Process Metadata"
                          >
                            <Eye className="w-3.5 h-3.5" />
                          </button>
                        </td>
                      </tr>
                    ))}
                    {pagedProcesses.length === 0 && (
                      <tr>
                        <td colSpan="8" className="py-8 text-center font-mono text-slate-500">
                          {loading ? 'Collecting OS process inventory...' : 'No matching running processes found.'}
                        </td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>
            </>
          )}

          {activeTab === 'grouped' && (
            <div className="overflow-x-auto max-h-[490px]">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-900/90 text-slate-400 font-mono uppercase text-[11px] sticky top-0">
                  <tr>
                    <th className="py-2.5 px-3">Application</th>
                    <th className="py-2.5 px-3">Category</th>
                    <th className="py-2.5 px-3">Instances</th>
                    <th className="py-2.5 px-3">CPU (Base)</th>
                    <th className="py-2.5 px-3">Memory (Base)</th>
                    <th className="py-2.5 px-3">Behavior</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/60 font-mono">
                  {groupedApps.map((g) => (
                    <tr
                      key={`${g.node_name}-${g.process_name}`}
                      onClick={() => handleSelectProcess(g)}
                      className="cursor-pointer hover:bg-slate-800/40"
                    >
                      <td className="py-2.5 px-3 font-semibold text-slate-100">{g.process_name}</td>
                      <td className="py-2.5 px-3 text-slate-400">{g.category}</td>
                      <td className="py-2.5 px-3 text-slate-300">{g.instance_count}</td>
                      <td className="py-2.5 px-3 text-cyan-300">{g.total_cpu_percent}% ({g.baseline_cpu_percent}%)</td>
                      <td className="py-2.5 px-3 text-emerald-300">{g.total_memory_mb} MB ({g.baseline_memory_mb})</td>
                      <td className="py-2.5 px-3">
                        <span className={`px-2 py-0.5 rounded text-[10px] ${
                          g.behavior_anomalous ? 'bg-rose-500/20 text-rose-300' : 'bg-emerald-500/10 text-emerald-400'
                        }`}>
                          {g.behavior_anomalous ? 'RESOURCE_SPIKE' : 'NORMAL_BASELINE'}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {activeTab === 'tree' && (
            <div className="p-4 max-h-[490px] overflow-y-auto space-y-2 text-xs font-mono">
              {processTree.map((node) => (
                <div key={`${node.node_name}-${node.pid}`} className="p-2.5 rounded-lg bg-slate-900/60 border border-slate-800">
                  <div className="flex justify-between text-slate-200">
                    <span>
                      <strong>{node.process_name}</strong> (PID {node.pid}, PPID {node.ppid ?? 'root'})
                    </span>
                    <span className="text-cyan-300">{node.cpu_percent}% • {node.memory_mb} MB</span>
                  </div>
                  {node.children.length > 0 && (
                    <div className="mt-1.5 pl-4 border-l border-slate-700 space-y-1 text-[11px] text-slate-400">
                      {node.children.map((ch) => (
                        <div key={ch.pid} className="flex justify-between">
                          <span>&lfloor; {ch.process_name} (PID {ch.pid})</span>
                          <span>{ch.cpu_percent}% • {ch.memory_mb} MB</span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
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
                placeholder="Process name (e.g. notepad.exe, msedge.exe)"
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
                    <div className="text-[10px] text-slate-400">
                      {w.node_name || 'any host'} • {w.last_known_status}
                    </div>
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

      {/* Process Detail Inspection Modal */}
      {detailModal && (
        <div className="fixed inset-0 z-50 bg-black/70 flex items-center justify-center p-4">
          <div className="bg-[#0E1322] border border-slate-700 rounded-xl max-w-lg w-full p-6 space-y-4">
            <div className="flex items-center justify-between border-b border-slate-800 pb-3">
              <h3 className="text-base font-bold text-slate-100">
                Process Details: {detailModal.process_name} (PID {detailModal.pid})
              </h3>
              <button onClick={() => setDetailModal(null)} className="text-slate-400 hover:text-white">
                <X className="w-4 h-4" />
              </button>
            </div>
            <div className="grid grid-cols-2 gap-3 text-xs font-mono">
              <div><span className="text-slate-400">Host:</span> <span className="text-slate-100">{detailModal.node_name}</span></div>
              <div><span className="text-slate-400">Parent PID:</span> <span className="text-slate-100">{detailModal.ppid ?? 'N/A'}</span></div>
              <div><span className="text-slate-400">CPU %:</span> <span className="text-cyan-300">{detailModal.cpu_percent}%</span></div>
              <div><span className="text-slate-400">Memory:</span> <span className="text-emerald-300">{detailModal.memory_mb} MB</span></div>
              <div><span className="text-slate-400">Status:</span> <span className="text-slate-100">{detailModal.status}</span></div>
              <div><span className="text-slate-400">Uptime:</span> <span className="text-slate-100">{formatUptime(detailModal.uptime_seconds)}</span></div>
              <div className="col-span-2"><span className="text-slate-400">Owner:</span> <span className="text-slate-200">{detailModal.username || 'Protected / System'}</span></div>
              <div className="col-span-2"><span className="text-slate-400">Start Time:</span> <span className="text-slate-200">{detailModal.start_time || 'N/A'}</span></div>
              <div className="col-span-2 break-all"><span className="text-slate-400">Executable:</span> <span className="text-slate-300">{detailModal.exe_path || 'Protected / System'}</span></div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

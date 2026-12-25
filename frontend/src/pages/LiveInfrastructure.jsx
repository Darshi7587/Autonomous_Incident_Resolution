import React, { useState, useEffect } from 'react';
import {
  Server,
  Cpu,
  HardDrive,
  RefreshCw,
  RotateCcw,
  Globe,
  Plus,
  Trash2,
  Activity,
  Box
} from 'lucide-react';
import { nexusApi } from '../services/api';
import { useApp } from '../context/AppContext';

export default function LiveInfrastructure() {
  const [nodes, setNodes] = useState([]);
  const [hostLive, setHostLive] = useState(null);
  const [containers, setContainers] = useState([]);
  const [endpoints, setEndpoints] = useState([]);
  const [k8sPods, setK8sPods] = useState([]);
  const [registeredNodes, setRegisteredNodes] = useState([]);
  const [selectedNodeHistory, setSelectedNodeHistory] = useState({ name: null, points: [] });
  const [newNodeName, setNewNodeName] = useState('');
  const [newNodeIp, setNewNodeIp] = useState('');
  const [newNodeOs, setNewNodeOs] = useState('Linux');
  const [newNodeGroup, setNewNodeGroup] = useState('default');
  const [groupFilter, setGroupFilter] = useState('ALL');
  const [issuedToken, setIssuedToken] = useState(null);
  const [loading, setLoading] = useState(true);
  const [restarting, setRestarting] = useState(null);
  const [epName, setEpName] = useState('');
  const [epUrl, setEpUrl] = useState('');
  const [addingEp, setAddingEp] = useState(false);
  const { addNotification } = useApp();

  const fetchInfrastructure = async () => {
    try {
      const results = await Promise.allSettled([
        nexusApi.getNodes(),
        nexusApi.getRegisteredNodes(groupFilter),
        nexusApi.getHostLive(),
        nexusApi.getContainers(),
        nexusApi.getEndpoints(),
        nexusApi.getKubernetesPods()
      ]);
      if (results[0].status === 'fulfilled') setNodes(results[0].value.data || []);
      if (results[1].status === 'fulfilled') {
        const regData = results[1].value.data;
        setRegisteredNodes(Array.isArray(regData) ? regData : (regData?.nodes || []));
      }
      if (results[2].status === 'fulfilled') setHostLive(results[2].value.data || null);
      if (results[3].status === 'fulfilled') setContainers(results[3].value.data || []);
      if (results[4].status === 'fulfilled') setEndpoints(results[4].value.data || []);
      if (results[5].status === 'fulfilled') setK8sPods(results[5].value.data || []);
    } catch (e) {
      console.error('Error fetching infrastructure:', e);
    } finally {
      setLoading(false);
    }
  };

  const handleRegisterRemoteNode = async (e) => {
    e.preventDefault();
    if (!newNodeName.trim()) return;
    try {
      const res = await nexusApi.registerNode({
        hostname: newNodeName.trim(),
        ip_address: newNodeIp.trim() || '127.0.0.1',
        os_platform: newNodeOs,
        host_group: (newNodeGroup || 'default').trim()
      });
      setIssuedToken({ node: res.data?.hostname || newNodeName.trim(), token: res.data?.node_token });
      setNewNodeName('');
      setNewNodeIp('');
      setNewNodeGroup('default');
      addNotification({
        type: 'success',
        title: 'Remote RIO Node Registered',
        message: `Node '${res.data?.name}' registered. Copy its one-time token for rio_agent.py.`,
        timestamp: new Date().toLocaleTimeString()
      });
      await fetchInfrastructure();
    } catch (err) {
      addNotification({
        type: 'danger',
        title: 'Node Registration Failed',
        message: err.response?.data?.detail || err.message,
        timestamp: new Date().toLocaleTimeString()
      });
    }
  };

  const handleInspectNode = async (nodeName) => {
    try {
      const res = await nexusApi.getNodeHistory(nodeName, 20);
      const pts = Array.isArray(res.data) ? res.data : (res.data?.history || []);
      setSelectedNodeHistory({ name: nodeName, points: pts });
    } catch (err) {
      console.error(err);
    }
  };

  useEffect(() => {
    let active = true;
    let timerId = null;
    const poll = async () => {
      await fetchInfrastructure();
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

  const handleRestart = async (containerName) => {
    setRestarting(containerName);
    try {
      await nexusApi.restartContainer(containerName);
      addNotification({
        type: 'success',
        title: 'Container Restarted',
        message: `Docker container '${containerName}' restarted cleanly.`,
        timestamp: new Date().toLocaleTimeString()
      });
      await fetchInfrastructure();
    } catch (e) {
      addNotification({
        type: 'danger',
        title: 'Container Restart Failed',
        message: e.response?.data?.detail || e.message,
        timestamp: new Date().toLocaleTimeString()
      });
    } finally {
      setRestarting(null);
    }
  };

  const handleAddEndpoint = async (e) => {
    e.preventDefault();
    if (!epName.trim() || !epUrl.trim()) return;
    setAddingEp(true);
    try {
      await nexusApi.addEndpoint(epName.trim(), epUrl.trim());
      setEpName('');
      setEpUrl('');
      addNotification({
        type: 'success',
        title: 'Endpoint Added',
        message: `Registered Blackbox HTTP probe for ${epName}.`,
        timestamp: new Date().toLocaleTimeString()
      });
      await fetchInfrastructure();
    } catch (err) {
      addNotification({
        type: 'danger',
        title: 'Failed to Add Endpoint',
        message: err.response?.data?.detail || err.message,
        timestamp: new Date().toLocaleTimeString()
      });
    } finally {
      setAddingEp(false);
    }
  };

  const handleDeleteEndpoint = async (id) => {
    try {
      await nexusApi.deleteEndpoint(id);
      await fetchInfrastructure();
    } catch (err) {
      console.error(err);
    }
  };

  const identity = hostLive?.identity || {};
  const metrics = hostLive?.metrics || {};

  return (
    <div className="space-y-8 max-w-7xl mx-auto">
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-100 flex items-center gap-2.5">
            Live Infrastructure
            <span className="text-xs px-2.5 py-0.5 rounded-full font-mono bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
              REAL DISCOVERY
            </span>
          </h1>
          <p className="text-sm text-slate-400 mt-1">
            Live OS telemetry, running processes, Blackbox HTTP/SSL endpoint probes, and Docker/Kubernetes inventory.
          </p>
        </div>

        <button
          onClick={fetchInfrastructure}
          className="px-3.5 py-2 rounded-lg bg-slate-800/80 hover:bg-slate-700/80 border border-slate-700/80 text-xs font-medium text-slate-300 transition-all flex items-center gap-2"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
          Refresh Inventory
        </button>
      </div>

      {/* Real Host Live Telemetry Panel */}
      {hostLive && (
        <div className="nexus-card p-6 space-y-5">
          <div className="flex flex-col md:flex-row md:items-center justify-between gap-2 pb-4 border-b border-slate-800">
            <div className="flex items-center gap-3">
              <div className="w-10 h-10 rounded-lg bg-blue-500/10 text-blue-400 flex items-center justify-center">
                <Server className="w-5 h-5" />
              </div>
              <div>
                <h2 className="text-base font-bold text-slate-100">
                  Host: {identity.hostname} ({identity.ip_address})
                </h2>
                <div className="text-xs text-slate-400 font-mono">
                  {identity.os} ({identity.architecture}) • {identity.cpu_cores} Logical Cores • {metrics.process_count} Active Processes
                </div>
              </div>
            </div>
            <div className="text-xs font-mono text-slate-400">
              Net I/O: ↓ {metrics.net_rx_kbps} KB/s • ↑ {metrics.net_tx_kbps} KB/s
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
            <div className="p-4 rounded-lg bg-slate-900/60 border border-slate-800">
              <div className="flex justify-between text-xs mb-2">
                <span className="text-slate-400 flex items-center gap-1.5"><Cpu className="w-3.5 h-3.5 text-blue-400" /> CPU Utilization</span>
                <span className="font-mono text-slate-100 font-semibold">{metrics.cpu}%</span>
              </div>
              <div className="w-full bg-slate-800 h-2 rounded-full overflow-hidden">
                <div className="bg-blue-500 h-2 rounded-full transition-all" style={{ width: `${Math.min(100, metrics.cpu || 0)}%` }} />
              </div>
            </div>

            <div className="p-4 rounded-lg bg-slate-900/60 border border-slate-800">
              <div className="flex justify-between text-xs mb-2">
                <span className="text-slate-400 flex items-center gap-1.5"><Activity className="w-3.5 h-3.5 text-indigo-400" /> Memory ({metrics.memory_used_gb}/{metrics.memory_total_gb} GB)</span>
                <span className="font-mono text-slate-100 font-semibold">{metrics.memory}%</span>
              </div>
              <div className="w-full bg-slate-800 h-2 rounded-full overflow-hidden">
                <div className="bg-indigo-500 h-2 rounded-full transition-all" style={{ width: `${Math.min(100, metrics.memory || 0)}%` }} />
              </div>
            </div>

            <div className="p-4 rounded-lg bg-slate-900/60 border border-slate-800">
              <div className="flex justify-between text-xs mb-2">
                <span className="text-slate-400 flex items-center gap-1.5"><HardDrive className="w-3.5 h-3.5 text-cyan-400" /> Disk ({metrics.disk_free_gb} GB Free)</span>
                <span className="font-mono text-slate-100 font-semibold">{metrics.disk}%</span>
              </div>
              <div className="w-full bg-slate-800 h-2 rounded-full overflow-hidden">
                <div className="bg-cyan-500 h-2 rounded-full transition-all" style={{ width: `${Math.min(100, metrics.disk || 0)}%` }} />
              </div>
            </div>
          </div>

          {/* Top Real OS Processes */}
          <div>
            <div className="text-xs font-semibold text-slate-400 uppercase tracking-wider mb-2">Top Active Host Processes</div>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
              {(metrics.top_processes || []).map((proc) => (
                <div key={proc.pid} className="p-2.5 rounded bg-slate-900/50 border border-slate-800/80 text-[11px] font-mono">
                  <div className="text-slate-200 font-semibold truncate">{proc.name}</div>
                  <div className="text-slate-400 mt-0.5">PID {proc.pid} • Mem {proc.memory_percent}%</div>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* Blackbox / HTTP Monitored Endpoints */}
      <div className="nexus-card p-6 space-y-4">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
          <div>
            <h2 className="text-sm font-semibold text-slate-200 uppercase tracking-wider flex items-center gap-2">
              <Globe className="w-4 h-4 text-cyan-400" /> Monitored HTTP / SSL Endpoints ({endpoints.length})
            </h2>
            <p className="text-xs text-slate-400 mt-0.5">Real availability, latency, DNS resolution, and SSL expiry probes</p>
          </div>

          <form onSubmit={handleAddEndpoint} className="flex flex-wrap gap-2">
            <input
              type="text"
              placeholder="Service name"
              value={epName}
              onChange={(e) => setEpName(e.target.value)}
              className="bg-slate-900 border border-slate-700 rounded-lg px-3 py-1.5 text-xs text-slate-200 focus:outline-none focus:border-blue-500"
              required
            />
            <input
              type="url"
              placeholder="https://example.com/health"
              value={epUrl}
              onChange={(e) => setEpUrl(e.target.value)}
              className="bg-slate-900 border border-slate-700 rounded-lg px-3 py-1.5 text-xs text-slate-200 w-56 focus:outline-none focus:border-blue-500"
              required
            />
            <button
              type="submit"
              disabled={addingEp}
              className="px-3 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-500 text-white text-xs font-medium flex items-center gap-1"
            >
              <Plus className="w-3.5 h-3.5" /> Add Probe
            </button>
          </form>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-900/60 border-b border-slate-800 text-slate-400 font-medium">
              <tr>
                <th className="py-2.5 px-4">Endpoint Name</th>
                <th className="py-2.5 px-4">URL</th>
                <th className="py-2.5 px-4">Status</th>
                <th className="py-2.5 px-4">Latency</th>
                <th className="py-2.5 px-4">DNS / SSL</th>
                <th className="py-2.5 px-4 text-right">Remove</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60 font-mono">
              {endpoints.map((ep) => (
                <tr key={ep.id} className="hover:bg-slate-800/30">
                  <td className="py-2.5 px-4 font-sans font-semibold text-slate-200">{ep.name}</td>
                  <td className="py-2.5 px-4 text-slate-400 text-[11px]">{ep.url}</td>
                  <td className="py-2.5 px-4">
                    <span className={`px-2 py-0.5 rounded-full text-[10px] border ${
                      ep.is_healthy
                        ? 'bg-emerald-500/10 text-emerald-400 border-emerald-500/20'
                        : 'bg-rose-500/10 text-rose-400 border-rose-500/20'
                    }`}>
                      {ep.is_healthy ? `HTTP ${ep.last_status_code || 200}` : (ep.error_message || 'DOWN')}
                    </span>
                  </td>
                  <td className="py-2.5 px-4 text-cyan-400">{ep.last_latency_ms != null ? `${ep.last_latency_ms} ms` : 'N/A'}</td>
                  <td className="py-2.5 px-4 text-[11px] text-slate-400">
                    DNS: {ep.dns_resolved ? 'OK' : 'FAIL'}
                    {ep.ssl_days_remaining != null ? ` • SSL: ${ep.ssl_days_remaining}d` : ''}
                  </td>
                  <td className="py-2.5 px-4 text-right">
                    <button
                      onClick={() => handleDeleteEndpoint(ep.id)}
                      className="p-1 rounded text-slate-500 hover:text-rose-400"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Docker Containers Section */}
      <div>
        <div className="flex items-center justify-between mb-3">
          <h2 className="text-sm font-semibold text-slate-300 uppercase tracking-wider flex items-center gap-2">
            <Box className="w-4 h-4 text-blue-400" /> Docker Containers ({containers.length})
          </h2>
          <span className="text-xs text-slate-500 font-mono">Live Docker Engine API / CLI</span>
        </div>

        <div className="nexus-card overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-900/60 border-b border-slate-800 text-slate-400 font-medium">
                <tr>
                  <th className="py-3 px-4">Container</th>
                  <th className="py-3 px-4">Image</th>
                  <th className="py-3 px-4">Status</th>
                  <th className="py-3 px-4">Restarts</th>
                  <th className="py-3 px-4">Ports</th>
                  <th className="py-3 px-4 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {containers.map((c) => (
                  <tr key={c.id} className="hover:bg-slate-800/30 transition-colors">
                    <td className="py-3 px-4 font-mono font-medium text-slate-200">{c.name}</td>
                    <td className="py-3 px-4 text-slate-400 font-mono text-[11px] truncate max-w-xs">{c.image}</td>
                    <td className="py-3 px-4">
                      <span className={`inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full font-mono text-[10px] border ${
                        String(c.status).includes('up') || c.status === 'running'
                          ? 'bg-emerald-500/10 text-emerald-400 border-emerald-500/20'
                          : 'bg-rose-500/10 text-rose-400 border-rose-500/20'
                      }`}>
                        {c.status}
                      </span>
                    </td>
                    <td className="py-3 px-4 font-mono text-slate-300">{c.restart_count}</td>
                    <td className="py-3 px-4 font-mono text-[11px] text-slate-400 truncate max-w-xs">
                      {Object.keys(c.ports || {}).join(', ') || 'internal'}
                    </td>
                    <td className="py-3 px-4 text-right">
                      <button
                        onClick={() => handleRestart(c.name)}
                        disabled={restarting === c.name}
                        className="px-2.5 py-1 rounded bg-slate-800 hover:bg-slate-700 border border-slate-700 text-slate-300 hover:text-white transition-all text-[11px] font-medium inline-flex items-center gap-1.5 disabled:opacity-50"
                      >
                        <RotateCcw className={`w-3 h-3 ${restarting === c.name ? 'animate-spin' : ''}`} />
                        Restart
                      </button>
                    </td>
                  </tr>
                ))}
                {containers.length === 0 && (
                  <tr>
                    <td colSpan="6" className="py-8 text-center text-slate-500 font-mono">
                      No running Docker containers detected (Docker Desktop is offline or no containers started).
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      {/* Multi-Node Distributed RIO Agents */}
      <div className="nexus-card p-6 space-y-4">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-2">
          <div>
            <h2 className="text-sm font-semibold text-slate-200 uppercase tracking-wider">
              Distributed RIO Node Agents ({registeredNodes.length})
            </h2>
            <p className="text-xs text-slate-400">Register remote Linux/Windows nodes running node_agent/rio_agent.py and track live heartbeats.</p>
          </div>
          <form onSubmit={handleRegisterRemoteNode} className="flex flex-wrap gap-2 text-xs">
            <input
              type="text"
              placeholder="Node hostname"
              value={newNodeName}
              onChange={(e) => setNewNodeName(e.target.value)}
              className="px-3 py-1.5 rounded bg-slate-900 border border-slate-700 text-slate-100"
            />
            <input
              type="text"
              placeholder="IP address"
              value={newNodeIp}
              onChange={(e) => setNewNodeIp(e.target.value)}
              className="px-3 py-1.5 rounded bg-slate-900 border border-slate-700 text-slate-100 w-32"
            />
            <select
              value={newNodeOs}
              onChange={(e) => setNewNodeOs(e.target.value)}
              className="px-2 py-1.5 rounded bg-slate-900 border border-slate-700 text-slate-100"
            >
              <option value="Linux">Linux</option>
              <option value="Windows">Windows</option>
            </select>
            <input
              type="text"
              placeholder="Group (e.g. prod-eu)"
              value={newNodeGroup || ''}
              onChange={(e) => setNewNodeGroup && setNewNodeGroup(e.target.value)}
              className="px-2.5 py-1.5 rounded bg-slate-900 border border-slate-700 text-slate-100 w-32"
            />
            <button type="submit" className="px-3 py-1.5 rounded bg-blue-600 hover:bg-blue-500 text-white font-medium">
              + Register Node
            </button>
          </form>
        </div>

        {issuedToken && (
          <div className="p-3 rounded-lg bg-emerald-950/30 border border-emerald-700/40 text-xs font-mono text-emerald-300 flex items-center justify-between gap-3">
            <span>One-time token for {issuedToken.node}: <strong>{issuedToken.token}</strong></span>
            <button onClick={() => setIssuedToken(null)} className="text-slate-400 hover:text-white">Dismiss</button>
          </div>
        )}

        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
          {registeredNodes.map((rn) => (
            <div
              key={rn.id}
              onClick={() => handleInspectNode(rn.name)}
              className="p-3.5 rounded-lg bg-slate-900/60 border border-slate-800 hover:border-blue-500/40 cursor-pointer transition-colors"
            >
              <div className="flex items-center justify-between mb-1">
                <span className="text-xs font-bold text-slate-100">{rn.name}</span>
                <span className={`text-[10px] font-mono px-2 py-0.5 rounded-full border ${
                  rn.status === 'ONLINE'
                    ? 'bg-emerald-500/10 text-emerald-400 border-emerald-500/20'
                    : rn.status === 'AGENT NOT CONNECTED'
                      ? 'bg-amber-500/10 text-amber-300 border-amber-500/20'
                      : 'bg-rose-500/10 text-rose-400 border-rose-500/20'
                }`}>
                  {rn.status}
                </span>
              </div>
              <div className="text-[11px] font-mono text-slate-400">
                {rn.os_platform || rn.node_type} • {rn.ip_address} • group: {rn.host_group || 'default'} • agent {rn.agent_version || 'local'}
              </div>
              <div className="text-[10px] font-mono text-slate-500 mt-1">
                CPU {rn.metadata?.cpu_percent ?? '--'}% • Mem {rn.metadata?.memory_percent ?? '--'}% • HB: {rn.last_heartbeat ? new Date(rn.last_heartbeat).toLocaleTimeString() : 'N/A'}
              </div>
            </div>
          ))}
        </div>

        {selectedNodeHistory.name && (
          <div className="p-3 rounded-lg bg-slate-950/70 border border-slate-800 text-xs font-mono text-slate-300">
            <div className="font-bold text-cyan-300 mb-1">Recent Telemetry Snapshots: {selectedNodeHistory.name} ({selectedNodeHistory.points.length})</div>
            <div className="flex flex-wrap gap-2">
              {selectedNodeHistory.points.slice(0, 6).map((pt, i) => (
                <span key={i} className="px-2 py-1 rounded bg-slate-900 border border-slate-800 text-[10px]">
                  {pt.time || new Date(pt.timestamp).toLocaleTimeString()} • CPU {pt.cpu ?? pt.cpu_pct}% • MEM {pt.memory ?? pt.memory_pct}%
                </span>
              ))}
              {selectedNodeHistory.points.length === 0 && <span className="text-slate-500">No historical snapshots stored yet.</span>}
            </div>
          </div>
        )}
      </div>

      {/* Registered Nodes Inventory */}
      <div>
        <h2 className="text-sm font-semibold text-slate-300 uppercase tracking-wider mb-3">
          Registered Inventory Nodes ({nodes.length})
        </h2>
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
          {nodes.map((node) => (
            <div key={node.id} className="nexus-card p-4">
              <div className="flex items-center justify-between mb-2">
                <h3 className="text-xs font-bold text-slate-100 truncate">{node.name}</h3>
                <span className={`text-[10px] font-mono px-2 py-0.5 rounded-full border ${
                  node.status === 'ONLINE'
                    ? 'bg-emerald-500/10 text-emerald-400 border-emerald-500/20'
                    : 'bg-rose-500/10 text-rose-400 border-rose-500/20'
                }`}>
                  {node.status}
                </span>
              </div>
              <div className="text-[11px] text-slate-400 font-mono">
                {node.type.toUpperCase()} • {node.ip_address || '127.0.0.1'}
              </div>
              <div className="text-[10px] text-slate-500 font-mono mt-2">
                Seen: {node.last_seen ? new Date(node.last_seen).toLocaleTimeString() : 'Active'}
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* Kubernetes Pods (Honest empty state when disconnected) */}
      {k8sPods.length > 0 && (
        <div className="nexus-card p-5">
          <h2 className="text-sm font-semibold text-slate-200 mb-3">Kubernetes Pods ({k8sPods.length})</h2>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs font-mono">
            {k8sPods.map((pod) => (
              <div key={pod.name} className="p-3 rounded bg-slate-900/60 border border-slate-800 flex justify-between">
                <span>{pod.name} ({pod.namespace})</span>
                <span className="text-emerald-400">{pod.status} • {pod.ready}</span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

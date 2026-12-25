import React, { useState, useEffect } from 'react';
import {
  Wifi,
  RefreshCw,
  Send,
  GitBranch,
  Activity
} from 'lucide-react';
import { nexusApi } from '../services/api';
import { useApp } from '../context/AppContext';

export default function NetworkExplorer() {
  const [interfaces, setInterfaces] = useState([]);
  const [probes, setProbes] = useState([]);
  const [targetHost, setTargetHost] = useState('127.0.0.1');
  const [targetPort, setTargetPort] = useState('8888');
  const [traceResult, setTraceResult] = useState(null);
  const [probing, setProbing] = useState(false);
  const [tracing, setTracing] = useState(false);
  const { addNotification } = useApp();

  const fetchNetwork = async () => {
    try {
      const [ifRes, prRes] = await Promise.all([
        nexusApi.getNetworkInterfaces(),
        nexusApi.getNetworkProbes(25)
      ]);
      setInterfaces(Array.isArray(ifRes.data) ? ifRes.data : (ifRes.data?.interfaces || []));
      setProbes(Array.isArray(prRes.data) ? prRes.data : (prRes.data?.probes || []));
    } catch (err) {
      console.error('Failed loading network telemetry:', err);
    }
  };

  useEffect(() => {
    fetchNetwork();
  }, []);

  const handleProbe = async (e) => {
    e.preventDefault();
    if (!targetHost.trim()) return;
    setProbing(true);
    try {
      const res = await nexusApi.runNetworkProbe({
        target_host: targetHost.trim(),
        port: targetPort ? parseInt(targetPort, 10) : 80
      });
      addNotification({
        type: res.data?.reachable ? 'success' : 'warning',
        title: `Network Probe: ${targetHost}`,
        message: `DNS=${res.data?.dns_tcp?.dns_resolved} • Latency=${res.data?.ping?.avg_latency_ms ?? res.data?.dns_tcp?.tcp_latency_ms ?? 'N/A'}ms • TCP=${res.data?.dns_tcp?.tcp_connected}`,
        timestamp: new Date().toLocaleTimeString()
      });
      await fetchNetwork();
    } catch (err) {
      addNotification({
        type: 'danger',
        title: 'Probe Error',
        message: err.response?.data?.detail || err.message,
        timestamp: new Date().toLocaleTimeString()
      });
    } finally {
      setProbing(false);
    }
  };

  const handleTraceroute = async () => {
    if (!targetHost.trim()) return;
    setTracing(true);
    try {
      const res = await nexusApi.runTraceroute(targetHost.trim(), 10);
      setTraceResult(res.data);
    } catch (err) {
      addNotification({
        type: 'danger',
        title: 'Traceroute Error',
        message: err.response?.data?.detail || err.message,
        timestamp: new Date().toLocaleTimeString()
      });
    } finally {
      setTracing(false);
    }
  };

  return (
    <div className="space-y-8 max-w-7xl mx-auto">
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-100 flex items-center gap-2.5">
            Network Intelligence Explorer
            <span className="text-xs px-2.5 py-0.5 rounded-full font-mono bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
              LIVE SOCKET / ICMP / DNS
            </span>
          </h1>
          <p className="text-sm text-slate-400 mt-1">
            Host network interfaces, DNS resolution checks, TCP reachability, ICMP ping latency/packet loss, and multi-hop traceroute diagnostics.
          </p>
        </div>
        <button
          onClick={fetchNetwork}
          className="px-3.5 py-2 rounded-lg bg-slate-800/80 hover:bg-slate-700/80 border border-slate-700/80 text-xs font-medium text-slate-300 flex items-center gap-2"
        >
          <RefreshCw className="w-3.5 h-3.5" /> Refresh
        </button>
      </div>

      {/* Diagnostic Probe Controls */}
      <div className="nexus-card p-6 space-y-4">
        <h2 className="text-sm font-semibold text-slate-200 flex items-center gap-2">
          <Send className="w-4 h-4 text-cyan-400" /> Run Live Network Probe / Traceroute
        </h2>
        <form onSubmit={handleProbe} className="flex flex-wrap gap-3 text-xs">
          <input
            type="text"
            placeholder="Hostname or IP (e.g. 127.0.0.1, localhost)"
            value={targetHost}
            onChange={(e) => setTargetHost(e.target.value)}
            className="flex-1 min-w-[220px] px-3 py-2 rounded-lg bg-slate-900 border border-slate-700 text-slate-100 font-mono"
          />
          <input
            type="number"
            placeholder="TCP Port"
            value={targetPort}
            onChange={(e) => setTargetPort(e.target.value)}
            className="w-28 px-3 py-2 rounded-lg bg-slate-900 border border-slate-700 text-slate-100 font-mono"
          />
          <button
            type="submit"
            disabled={probing}
            className="px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-500 text-white font-medium disabled:opacity-50"
          >
            {probing ? 'Probing...' : 'Probe DNS + TCP + Ping'}
          </button>
          <button
            type="button"
            onClick={handleTraceroute}
            disabled={tracing}
            className="px-4 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 border border-slate-700 text-slate-200 font-medium flex items-center gap-1.5 disabled:opacity-50"
          >
            <GitBranch className="w-3.5 h-3.5" /> {tracing ? 'Tracing...' : 'Traceroute'}
          </button>
        </form>

        {traceResult && (
          <div className="p-4 rounded-lg bg-slate-950 border border-slate-800 font-mono text-[11px] text-slate-300 whitespace-pre-wrap max-h-48 overflow-y-auto">
            {traceResult.raw_output || traceResult.error || JSON.stringify(traceResult, null, 2)}
          </div>
        )}
      </div>

      {/* Host Network Interfaces */}
      <div>
        <h2 className="text-sm font-semibold text-slate-300 uppercase tracking-wider mb-3">
          Active Network Interfaces ({interfaces.length})
        </h2>
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {interfaces.map((iface) => (
            <div key={iface.interface || iface.name} className="nexus-card p-4 space-y-2">
              <div className="flex items-center justify-between">
                <span className="text-xs font-bold text-slate-100 flex items-center gap-2">
                  <Wifi className="w-3.5 h-3.5 text-cyan-400" /> {iface.interface || iface.name}
                </span>
                <span className={`text-[10px] font-mono px-2 py-0.5 rounded-full border ${
                  iface.is_up ? 'bg-emerald-500/10 text-emerald-400 border-emerald-500/20' : 'bg-slate-800 text-slate-400 border-slate-700'
                }`}>
                  {iface.is_up ? 'UP' : 'DOWN'}
                </span>
              </div>
              <div className="text-[11px] font-mono text-slate-400">
                IPv4: {iface.ipv4 || (iface.ipv4_addresses || []).join(', ') || 'none'}
              </div>
              <div className="text-[10px] font-mono text-slate-500">
                RX {iface.bytes_recv_mb} MB • TX {iface.bytes_sent_mb} MB • Drops {(iface.dropin || 0) + (iface.dropout || 0)}
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* Historical Probe Log */}
      <div className="nexus-card overflow-hidden">
        <div className="px-5 py-4 border-b border-slate-800 flex items-center justify-between">
          <h3 className="text-sm font-semibold text-slate-200 flex items-center gap-2">
            <Activity className="w-4 h-4 text-emerald-400" /> Recorded Network Probes ({probes.length})
          </h3>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-900/80 text-slate-400 font-mono uppercase text-[11px]">
              <tr>
                <th className="py-2.5 px-4">Target</th>
                <th className="py-2.5 px-4">DNS</th>
                <th className="py-2.5 px-4">TCP Port</th>
                <th className="py-2.5 px-4">ICMP Latency</th>
                <th className="py-2.5 px-4">Packet Loss</th>
                <th className="py-2.5 px-4">Timestamp</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60 font-mono">
              {probes.map((p) => (
                <tr key={p.id}>
                  <td className="py-2.5 px-4 text-slate-200">{p.target_host || p.target}</td>
                  <td className="py-2.5 px-4">{p.dns_resolved ? 'OK' : 'FAIL'}</td>
                  <td className="py-2.5 px-4">{p.tcp_connected ? 'OPEN' : 'CLOSED'}</td>
                  <td className="py-2.5 px-4 text-cyan-300">{p.avg_latency_ms != null ? `${p.avg_latency_ms} ms` : 'N/A'}</td>
                  <td className="py-2.5 px-4">{p.packet_loss_pct != null ? `${p.packet_loss_pct}%` : 'N/A'}</td>
                  <td className="py-2.5 px-4 text-slate-500">{p.last_checked ? new Date(p.last_checked).toLocaleTimeString() : ''}</td>
                </tr>
              ))}
              {probes.length === 0 && (
                <tr>
                  <td colSpan="6" className="py-8 text-center text-slate-500">No network probes executed yet.</td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

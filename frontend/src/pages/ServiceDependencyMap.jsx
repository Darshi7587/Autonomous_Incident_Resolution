import React, { useState, useEffect, useMemo } from 'react';
import ReactFlow, { Background, Controls, MiniMap } from 'reactflow';
import 'reactflow/dist/style.css';
import { RefreshCw, Plus } from 'lucide-react';
import { nexusApi } from '../services/api';
import { useApp } from '../context/AppContext';

export default function ServiceDependencyMap() {
  const [rawNodes, setRawNodes] = useState([]);
  const [edges, setEdges] = useState([]);
  const [loading, setLoading] = useState(true);
  const [upstream, setUpstream] = useState('');
  const [downstream, setDownstream] = useState('');
  const [depType, setDepType] = useState('HTTP_API');
  const { addNotification } = useApp();

  const fetchTopology = async () => {
    try {
      const res = await nexusApi.getTopology();
      setRawNodes(res.data.nodes || []);
      setEdges(res.data.edges || []);
    } catch (e) {
      console.error(e);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchTopology();
    const interval = setInterval(fetchTopology, 8000);
    return () => clearInterval(interval);
  }, []);

  const styledNodes = useMemo(() => {
    return rawNodes.map((n) => {
      const isCrit = n.data?.status === 'CRITICAL' || n.data?.status === 'AFFECTED';
      return {
        ...n,
        style: {
          background: isCrit ? '#450A0A' : '#1E293B',
          color: isCrit ? '#FCA5A5' : '#E2E8F0',
          border: isCrit ? '2px solid #EF4444' : '1px solid #10B981',
          borderRadius: '10px',
          fontSize: '11px',
          padding: '10px',
          minWidth: 190
        }
      };
    });
  }, [rawNodes]);

  const handleAddEdge = async (e) => {
    e.preventDefault();
    if (!upstream.trim() || !downstream.trim()) return;
    try {
      await nexusApi.addDependency(upstream.trim(), downstream.trim(), depType, true);
      setUpstream('');
      setDownstream('');
      addNotification({
        type: 'success',
        title: 'Dependency Added',
        message: `Connected ${upstream} -> ${downstream} (${depType}).`,
        timestamp: new Date().toLocaleTimeString()
      });
      await fetchTopology();
    } catch (err) {
      addNotification({
        type: 'danger',
        title: 'Failed to Add Edge',
        message: err.response?.data?.detail || err.message,
        timestamp: new Date().toLocaleTimeString()
      });
    }
  };

  return (
    <div className="space-y-6 max-w-7xl mx-auto">
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-100 flex items-center gap-2.5">
            Service Dependency Map
            <span className="text-xs px-2.5 py-0.5 rounded-full font-mono bg-cyan-500/10 text-cyan-400 border border-cyan-500/20">
              {rawNodes.length} NODES • {edges.length} EDGES
            </span>
          </h1>
          <p className="text-sm text-slate-400 mt-1">
            Live database-backed infrastructure and microservice dependency topology highlighting incident blast radius.
          </p>
        </div>

        <button
          onClick={fetchTopology}
          className="px-3.5 py-2 rounded-lg bg-slate-800/80 hover:bg-slate-700/80 border border-slate-700/80 text-xs font-medium text-slate-300 transition-all flex items-center gap-2"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
          Refresh Graph
        </button>
      </div>

      {/* Register Dependency Edge */}
      <form onSubmit={handleAddEdge} className="nexus-card p-4 flex flex-wrap items-center gap-3 text-xs">
        <span className="text-slate-400 font-semibold">Register Dependency:</span>
        <input
          type="text"
          placeholder="Upstream service"
          value={upstream}
          onChange={(e) => setUpstream(e.target.value)}
          className="bg-slate-900 border border-slate-700 rounded-lg px-3 py-1.5 text-slate-200 focus:outline-none focus:border-blue-500"
          required
        />
        <span className="text-slate-500">→</span>
        <input
          type="text"
          placeholder="Downstream resource"
          value={downstream}
          onChange={(e) => setDownstream(e.target.value)}
          className="bg-slate-900 border border-slate-700 rounded-lg px-3 py-1.5 text-slate-200 focus:outline-none focus:border-blue-500"
          required
        />
        <select
          value={depType}
          onChange={(e) => setDepType(e.target.value)}
          className="bg-slate-900 border border-slate-700 rounded-lg px-3 py-1.5 text-slate-200 font-mono"
        >
          <option value="HTTP_API">HTTP_API</option>
          <option value="DATABASE">DATABASE</option>
          <option value="VECTOR_STORE">VECTOR_STORE</option>
          <option value="QUEUE">QUEUE</option>
        </select>
        <button
          type="submit"
          className="px-3.5 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-500 text-white font-medium flex items-center gap-1"
        >
          <Plus className="w-3.5 h-3.5" /> Add Edge
        </button>
      </form>

      {/* Interactive Graph Canvas */}
      <div className="nexus-card p-4">
        <div className="flex items-center justify-between mb-3 px-2 text-xs">
          <div className="flex items-center gap-4">
            <span className="flex items-center gap-1.5 text-slate-300">
              <span className="w-2.5 h-2.5 rounded-full bg-emerald-400" /> Healthy Nodes
            </span>
            <span className="flex items-center gap-1.5 text-red-400">
              <span className="w-2.5 h-2.5 rounded-full bg-red-400 animate-ping" /> Active Blast Radius
            </span>
          </div>
          <span className="font-mono text-slate-400">Interactive React Flow Topology</span>
        </div>

        <div className="h-[520px] rounded-xl bg-slate-950/80 border border-slate-800/80 overflow-hidden relative">
          <ReactFlow nodes={styledNodes} edges={edges} fitView>
            <Background color="#1E293B" gap={20} />
            <Controls className="fill-slate-400" />
            <MiniMap
              nodeColor={(node) => (node.data?.status === 'CRITICAL' ? '#EF4444' : '#10B981')}
              maskColor="rgba(11, 15, 25, 0.85)"
              style={{ background: '#0F172A' }}
            />
          </ReactFlow>
        </div>
      </div>
    </div>
  );
}

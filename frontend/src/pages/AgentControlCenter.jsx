import React, { useState, useEffect, useMemo } from 'react';
import ReactFlow, { Background, Controls, MiniMap } from 'reactflow';
import 'reactflow/dist/style.css';
import { Bot, RefreshCw, Terminal } from 'lucide-react';
import { nexusApi } from '../services/api';
import { useApp } from '../context/AppContext';

const AGENT_POSITIONS = {
  'agent-0': { x: 20, y: 20 },
  'agent-1': { x: 200, y: 20 },
  'agent-2': { x: 380, y: 20 },
  'agent-3': { x: 560, y: 20 },
  'agent-4': { x: 740, y: 20 },
  'agent-8': { x: 20, y: 125 },
  'agent-9': { x: 200, y: 125 },
  'agent-5': { x: 380, y: 125 },
  'agent-7': { x: 560, y: 125 },
  'agent-15': { x: 740, y: 125 },
  'agent-16': { x: 20, y: 230 },
  'agent-17': { x: 200, y: 230 },
  'agent-6': { x: 380, y: 230 },
  'agent-10': { x: 560, y: 230 },
  'agent-11': { x: 740, y: 230 },
  'agent-14': { x: 140, y: 340 },
  'agent-12': { x: 330, y: 340 },
  'agent-13': { x: 520, y: 340 },
  'agent-18': { x: 700, y: 340 }
};

const FLOW_EDGES = [
  { id: 'e0-1', source: 'agent-0', target: 'agent-1', animated: true },
  { id: 'e1-2', source: 'agent-1', target: 'agent-2', animated: true },
  { id: 'e2-3', source: 'agent-2', target: 'agent-3', animated: true },
  { id: 'e3-4', source: 'agent-3', target: 'agent-4', animated: true },
  { id: 'e4-8', source: 'agent-4', target: 'agent-8', animated: true },
  { id: 'e8-9', source: 'agent-8', target: 'agent-9', animated: true },
  { id: 'e9-5', source: 'agent-9', target: 'agent-5', animated: true },
  { id: 'e5-7', source: 'agent-5', target: 'agent-7', animated: true },
  { id: 'e7-15', source: 'agent-7', target: 'agent-15', animated: true },
  { id: 'e15-16', source: 'agent-15', target: 'agent-16', animated: true },
  { id: 'e16-17', source: 'agent-16', target: 'agent-17', animated: true },
  { id: 'e17-6', source: 'agent-17', target: 'agent-6', animated: true },
  { id: 'e6-10', source: 'agent-6', target: 'agent-10', animated: true },
  { id: 'e10-11', source: 'agent-10', target: 'agent-11', animated: true },
  { id: 'e11-14', source: 'agent-11', target: 'agent-14', animated: true, label: 'What-If' },
  { id: 'e14-12', source: 'agent-14', target: 'agent-12', animated: true, label: 'Approval Gate' },
  { id: 'e12-13', source: 'agent-12', target: 'agent-13', animated: true },
  { id: 'e13-18', source: 'agent-13', target: 'agent-18', animated: true }
];

export default function AgentControlCenter() {
  const [agents, setAgents] = useState([]);
  const [recentExecutions, setRecentExecutions] = useState([]);
  const [selectedAgent, setSelectedAgent] = useState(null);
  const [loading, setLoading] = useState(true);
  const { lastAgentEvent } = useApp();

  const fetchAgents = async () => {
    try {
      const res = await nexusApi.getAgents();
      setAgents(res.data?.agents || []);
      setRecentExecutions(res.data?.recent_executions || []);
    } catch (e) {
      console.error(e);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchAgents();
    const interval = setInterval(fetchAgents, 8000);
    return () => clearInterval(interval);
  }, []);

  useEffect(() => {
    if (lastAgentEvent) {
      setAgents((prev) =>
        prev.map((a) =>
          a.id === lastAgentEvent.agent_id
            ? {
                ...a,
                status: lastAgentEvent.status,
                last_output: lastAgentEvent.summary || a.last_output,
                last_activity: lastAgentEvent.timestamp
              }
            : a
        )
      );
    }
  }, [lastAgentEvent]);

  const flowNodes = useMemo(() => {
    return agents.map((ag) => {
      const isRunning = ag.status === 'RUNNING';
      const isError = ag.status === 'ERROR' || ag.status === 'FAILED';
      return {
        id: ag.id,
        position: AGENT_POSITIONS[ag.id] || { x: 100, y: 100 },
        data: { label: `${ag.name.replace(' Agent', '')} (${ag.total_runs} runs)` },
        style: {
          background: isRunning ? '#1E3A8A' : isError ? '#450A0A' : '#1E293B',
          color: isRunning ? '#60A5FA' : isError ? '#FCA5A5' : '#E2E8F0',
          border: isRunning ? '2px solid #38BDF8' : isError ? '1px solid #EF4444' : '1px solid #475569',
          borderRadius: '8px',
          fontSize: '11px',
          padding: '8px',
          width: 165
        }
      };
    });
  }, [agents]);

  return (
    <div className="space-y-8 max-w-7xl mx-auto">
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-100 flex items-center gap-2.5">
            AI Agent Control Center
            <span className="text-xs px-2.5 py-0.5 rounded-full font-mono bg-indigo-500/10 text-indigo-400 border border-indigo-500/20">
              {agents.length} LANGGRAPH AGENTS
            </span>
          </h1>
          <p className="text-sm text-slate-400 mt-1">
            Live status, execution durations, tool invocations, inputs, and outputs recorded for all 13 cognitive agents.
          </p>
        </div>

        <button
          onClick={fetchAgents}
          className="px-3.5 py-2 rounded-lg bg-slate-800/80 hover:bg-slate-700/80 border border-slate-700/80 text-xs font-medium text-slate-300 transition-all flex items-center gap-2"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
          Refresh Telemetry
        </button>
      </div>

      {/* Live LangGraph Orchestration Canvas + Selected Agent Inspector */}
      <div className="nexus-card p-4 space-y-3">
        <div className="flex items-center justify-between px-2">
          <span className="text-xs font-bold text-slate-200 uppercase tracking-wider">
            Live Cognitive Workflow Orchestration ({agents.length} Specialist Stages)
          </span>
          <span className="text-[11px] font-mono text-slate-400">Click any agent node to inspect handoff I/O &amp; tool calls</span>
        </div>
        <div className="h-[440px] rounded-lg bg-slate-950/70 border border-slate-800/80 overflow-hidden">
          <ReactFlow
            nodes={flowNodes}
            edges={FLOW_EDGES}
            onNodeClick={(_e, node) => {
              const found = agents.find((a) => a.id === node.id);
              if (found) setSelectedAgent(found);
            }}
            fitView
          >
            <Background color="#1E293B" gap={16} />
            <Controls className="fill-slate-400" />
            <MiniMap nodeColor="#3B82F6" maskColor="rgba(11, 15, 25, 0.8)" style={{ background: '#0F172A' }} />
          </ReactFlow>
        </div>

        {selectedAgent && (
          <div className="p-4 rounded-xl bg-slate-900/80 border border-indigo-500/40 text-xs font-mono space-y-2">
            <div className="flex items-center justify-between">
              <span className="text-indigo-300 font-bold text-sm">{selectedAgent.name} ({selectedAgent.id.toUpperCase()})</span>
              <button onClick={() => setSelectedAgent(null)} className="px-2 py-0.5 rounded bg-slate-800 text-slate-400 hover:text-white">✕</button>
            </div>
            <div className="text-slate-300">{selectedAgent.responsibility}</div>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3 pt-2">
              <div className="p-2.5 rounded bg-slate-950/70 border border-slate-800">
                <span className="text-slate-500 block text-[10px]">LAST INPUT STATE</span>
                <span className="text-slate-200">{selectedAgent.last_input || 'Awaiting next investigation cycle'}</span>
              </div>
              <div className="p-2.5 rounded bg-slate-950/70 border border-slate-800">
                <span className="text-slate-500 block text-[10px]">OUTPUT EVIDENCE</span>
                <span className="text-cyan-300">{selectedAgent.last_output || 'Idle / ready'}</span>
              </div>
            </div>
            <div className="text-slate-400 text-[11px]">
              Tools: {(selectedAgent.tool_calls || []).join(', ')} • Avg Duration: {selectedAgent.avg_duration_ms}ms • Runs: {selectedAgent.total_runs} • Errors: {selectedAgent.errors_count}
            </div>
          </div>
        )}
      </div>

      {/* Agents Roster */}
      <div>
        <h2 className="text-sm font-semibold text-slate-300 uppercase tracking-wider mb-4">
          Autonomous Agents Telemetry Roster
        </h2>
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
          {agents.map((agent) => (
            <div key={agent.id} className="nexus-card p-5 flex flex-col justify-between">
              <div>
                <div className="flex items-center justify-between mb-3">
                  <div className="flex items-center gap-2.5">
                    <div className="w-8 h-8 rounded-lg bg-indigo-500/10 text-indigo-400 flex items-center justify-center">
                      <Bot className="w-4 h-4" />
                    </div>
                    <div>
                      <h3 className="text-sm font-bold text-slate-100">{agent.name}</h3>
                      <div className="text-[10px] text-slate-500 font-mono">{agent.id.toUpperCase()} • {agent.total_runs} runs</div>
                    </div>
                  </div>
                  <span className={`text-[10px] font-mono px-2 py-0.5 rounded-full border ${
                    agent.status === 'RUNNING'
                      ? 'bg-cyan-500/15 text-cyan-300 border-cyan-500/30 animate-pulse'
                      : agent.status === 'ERROR'
                      ? 'bg-rose-500/10 text-rose-400 border-rose-500/20'
                      : 'bg-emerald-500/10 text-emerald-400 border-emerald-500/20'
                  }`}>
                    {agent.status}
                  </span>
                </div>

                <p className="text-xs text-slate-400 leading-relaxed">{agent.responsibility}</p>

                <div className="mt-3 p-2.5 rounded bg-slate-900/60 border border-slate-800/60 text-[11px] font-mono text-slate-300 space-y-1">
                  <div><span className="text-slate-500">Task:</span> {agent.current_task}</div>
                  {agent.last_output && (
                    <div className="text-cyan-300 line-clamp-2"><span className="text-slate-500">Output:</span> {agent.last_output}</div>
                  )}
                  <div className="text-[10px] text-slate-500">Tools: {(agent.tool_calls || []).join(', ')}</div>
                </div>
              </div>

              <div className="mt-4 pt-3 border-t border-slate-800/80 flex items-center justify-between text-[11px] font-mono text-slate-400">
                <span>Avg: {agent.avg_duration_ms}ms</span>
                <span>Errors: {agent.errors_count}</span>
                <span>{agent.last_activity ? new Date(agent.last_activity).toLocaleTimeString() : 'Idle'}</span>
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* Recent Real Execution Feed */}
      <div className="nexus-card p-6">
        <h2 className="text-sm font-semibold text-slate-200 mb-3 flex items-center gap-2">
          <Terminal className="w-4 h-4 text-blue-400" /> Recent Agent Executions ({recentExecutions.length})
        </h2>
        <div className="divide-y divide-slate-800/70 text-xs font-mono">
          {recentExecutions.map((ex) => (
            <div key={ex.id} className="py-2.5 flex items-center justify-between gap-4">
              <div>
                <span className="text-indigo-400 font-semibold">{ex.agent_name}</span>
                <span className="text-slate-400 ml-2">{ex.output_summary}</span>
              </div>
              <div className="text-slate-500 flex-shrink-0">
                {ex.duration_ms}ms • {ex.status}
              </div>
            </div>
          ))}
          {recentExecutions.length === 0 && (
            <div className="py-6 text-center text-slate-500">
              No agent executions recorded yet. Trigger an investigation or chaos test to inspect live agent traces.
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

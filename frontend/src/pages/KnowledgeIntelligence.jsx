import React, { useState, useEffect } from 'react';
import {
  Search,
  Sparkles,
  RefreshCw,
  Plus
} from 'lucide-react';
import { nexusApi } from '../services/api';
import { useApp } from '../context/AppContext';

export default function KnowledgeIntelligence() {
  const [runbooks, setRunbooks] = useState([]);
  const [searchQuery, setSearchQuery] = useState('');
  const [searchResults, setSearchResults] = useState(null);
  const [searching, setSearching] = useState(false);
  const [showAddModal, setShowAddModal] = useState(false);
  const [newRb, setNewRb] = useState({
    title: '',
    category: 'infrastructure',
    service_type: 'service',
    risk_level: 'MEDIUM',
    recommended_action: 'reload_service',
    verification_criteria: 'Service metrics return to dynamic baseline.',
    content: ''
  });
  const { addNotification } = useApp();

  const fetchRunbooks = async () => {
    try {
      const res = await nexusApi.getRunbooks();
      setRunbooks(res.data || []);
    } catch (e) {
      console.error(e);
    }
  };

  useEffect(() => {
    fetchRunbooks();
  }, []);

  const handleSemanticSearch = async (e) => {
    e.preventDefault();
    if (!searchQuery.trim()) return;
    setSearching(true);
    try {
      const res = await nexusApi.searchKnowledge(searchQuery.trim());
      setSearchResults(res.data.matches || []);
    } catch (e) {
      console.error(e);
    } finally {
      setSearching(false);
    }
  };

  const handleCreateRunbook = async (e) => {
    e.preventDefault();
    try {
      await nexusApi.createRunbook(newRb);
      setShowAddModal(false);
      setNewRb({
        title: '',
        category: 'infrastructure',
        service_type: 'service',
        risk_level: 'MEDIUM',
        recommended_action: 'reload_service',
        verification_criteria: 'Service metrics return to dynamic baseline.',
        content: ''
      });
      addNotification({
        type: 'success',
        title: 'Runbook Indexed',
        message: 'New operational runbook embedded and stored in ChromaDB it_runbooks.',
        timestamp: new Date().toLocaleTimeString()
      });
      await fetchRunbooks();
    } catch (err) {
      addNotification({
        type: 'danger',
        title: 'Error Saving Runbook',
        message: err.response?.data?.detail || err.message,
        timestamp: new Date().toLocaleTimeString()
      });
    }
  };

  const displayedList = searchResults !== null ? searchResults : runbooks;

  return (
    <div className="space-y-6 max-w-7xl mx-auto">
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-100 flex items-center gap-2.5">
            Knowledge Intelligence (ChromaDB RAG)
            <span className="text-xs px-2.5 py-0.5 rounded-full font-mono bg-purple-500/10 text-purple-400 border border-purple-500/20">
              {runbooks.length} DOCUMENTS IN it_runbooks
            </span>
          </h1>
          <p className="text-sm text-slate-400 mt-1">
            Live ChromaDB vector store indexing operational runbooks and self-improving historical incident resolutions.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <button
            onClick={() => setShowAddModal(true)}
            className="px-3.5 py-2 rounded-lg bg-purple-600 hover:bg-purple-500 text-white text-xs font-medium flex items-center gap-1.5"
          >
            <Plus className="w-3.5 h-3.5" /> Add Runbook
          </button>
          <button
            onClick={() => { setSearchResults(null); setSearchQuery(''); fetchRunbooks(); }}
            className="px-3.5 py-2 rounded-lg bg-slate-800/80 hover:bg-slate-700/80 border border-slate-700/80 text-xs font-medium text-slate-300 transition-all flex items-center gap-2"
          >
            <RefreshCw className="w-3.5 h-3.5" />
            Reset
          </button>
        </div>
      </div>

      {/* Semantic Vector Search */}
      <div className="nexus-card p-6 border-t-2 border-t-purple-500">
        <form onSubmit={handleSemanticSearch} className="space-y-3">
          <div className="flex items-center gap-2 text-xs text-purple-400 font-semibold uppercase tracking-wider">
            <Sparkles className="w-4 h-4" />
            Semantic Similarity Vector Query
          </div>
          <div className="flex gap-3">
            <div className="relative flex-1">
              <Search className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                placeholder="Query symptoms or incident context e.g. 'cpu saturation', 'memory leak', 'latency degradation'..."
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                className="w-full bg-slate-900/80 border border-slate-700 rounded-lg pl-10 pr-4 py-2.5 text-xs text-slate-200 placeholder-slate-500 focus:outline-none focus:border-purple-500 transition-colors font-mono"
              />
            </div>
            <button
              type="submit"
              disabled={searching}
              className="px-5 py-2.5 rounded-lg bg-gradient-to-r from-purple-600 to-indigo-600 hover:from-purple-500 hover:to-indigo-500 text-white font-medium text-xs shadow-md shadow-purple-500/20 transition-all flex items-center gap-2 disabled:opacity-50"
            >
              <Sparkles className={`w-3.5 h-3.5 ${searching ? 'animate-spin' : ''}`} />
              {searching ? 'Querying...' : 'Semantic Search'}
            </button>
          </div>
        </form>
      </div>

      {/* Runbooks Grid */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
        {displayedList.map((rb) => (
          <div key={rb.id} className="nexus-card p-6 flex flex-col justify-between">
            <div className="space-y-3">
              <div className="flex items-start justify-between gap-3">
                <div>
                  <div className="flex items-center gap-2 font-mono text-[11px] text-slate-400">
                    <span>ID: {rb.id}</span>
                    <span>•</span>
                    <span className="uppercase text-purple-400">{rb.category}</span>
                  </div>
                  <h3 className="text-base font-bold text-slate-100 mt-1">{rb.title}</h3>
                </div>

                <div className="flex flex-col items-end gap-1 flex-shrink-0">
                  <span className={`text-[10px] font-mono px-2 py-0.5 rounded uppercase font-semibold border ${
                    rb.risk_level === 'HIGH'
                      ? 'bg-red-500/10 text-red-400 border-red-500/20'
                      : 'bg-amber-500/10 text-amber-400 border-amber-500/20'
                  }`}>
                    {rb.risk_level} RISK
                  </span>
                  {rb.similarity_score != null && (
                    <span className="text-[10px] font-mono text-cyan-400">
                      Similarity: {Math.round(rb.similarity_score * 100)}%
                    </span>
                  )}
                </div>
              </div>

              <div className="p-3 rounded-lg bg-slate-900/60 border border-slate-800 text-xs text-slate-300 leading-relaxed font-mono whitespace-pre-line">
                {rb.content || rb.document}
              </div>

              <div className="space-y-1.5 text-xs pt-2">
                <div className="flex items-center gap-2">
                  <span className="text-slate-500 font-medium">Recommended Action:</span>
                  <span className="font-mono text-emerald-400 font-semibold">{rb.recommended_action}</span>
                </div>
                <div className="flex items-start gap-2">
                  <span className="text-slate-500 font-medium flex-shrink-0">Verification:</span>
                  <span className="text-slate-300 text-[11px]">{rb.verification_criteria}</span>
                </div>
                <div className="flex items-center justify-between pt-2 border-t border-slate-800/80 text-[11px]">
                  <span className="font-mono text-slate-400">
                    Effectiveness: {rb.effectiveness_rate != null ? `${rb.effectiveness_rate}%` : 'Untested'} ({rb.success_count || 0}✓ / {rb.failure_count || 0}✕)
                  </span>
                  <div className="flex gap-1.5">
                    <button
                      onClick={async () => {
                        await nexusApi.recordRunbookFeedback(rb.id, true);
                        await fetchRunbooks();
                      }}
                      className="px-2 py-0.5 rounded bg-emerald-500/10 hover:bg-emerald-500/20 border border-emerald-500/30 text-emerald-300 font-mono"
                    >
                      +Worked
                    </button>
                    <button
                      onClick={async () => {
                        await nexusApi.recordRunbookFeedback(rb.id, false);
                        await fetchRunbooks();
                      }}
                      className="px-2 py-0.5 rounded bg-rose-500/10 hover:bg-rose-500/20 border border-rose-500/30 text-rose-300 font-mono"
                    >
                      -Failed
                    </button>
                  </div>
                </div>
              </div>
            </div>
          </div>
        ))}
      </div>

      {/* Add Runbook Modal */}
      {showAddModal && (
        <div className="fixed inset-0 z-50 bg-black/70 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="nexus-card p-6 max-w-lg w-full space-y-4">
            <div className="flex items-center justify-between pb-3 border-b border-slate-800">
              <h3 className="text-sm font-bold text-slate-100">Index New Runbook in ChromaDB</h3>
              <button onClick={() => setShowAddModal(false)} className="text-xs px-2 py-1 rounded bg-slate-800 text-slate-400">✕</button>
            </div>
            <form onSubmit={handleCreateRunbook} className="space-y-3 text-xs">
              <input
                type="text"
                placeholder="Runbook Title"
                value={newRb.title}
                onChange={(e) => setNewRb({ ...newRb, title: e.target.value })}
                className="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-slate-200"
                required
              />
              <div className="grid grid-cols-3 gap-2">
                <select
                  value={newRb.category}
                  onChange={(e) => setNewRb({ ...newRb, category: e.target.value })}
                  className="bg-slate-900 border border-slate-700 rounded-lg px-2 py-2 text-slate-200"
                >
                  <option value="infrastructure">infrastructure</option>
                  <option value="application">application</option>
                  <option value="database">database</option>
                  <option value="network">network</option>
                </select>
                <select
                  value={newRb.risk_level}
                  onChange={(e) => setNewRb({ ...newRb, risk_level: e.target.value })}
                  className="bg-slate-900 border border-slate-700 rounded-lg px-2 py-2 text-slate-200"
                >
                  <option value="LOW">LOW</option>
                  <option value="MEDIUM">MEDIUM</option>
                  <option value="HIGH">HIGH</option>
                </select>
                <select
                  value={newRb.recommended_action}
                  onChange={(e) => setNewRb({ ...newRb, recommended_action: e.target.value })}
                  className="bg-slate-900 border border-slate-700 rounded-lg px-2 py-2 text-slate-200 font-mono"
                >
                  <option value="reload_service">reload_service</option>
                  <option value="restart_container">restart_container</option>
                  <option value="stop_stress_task">stop_stress_task</option>
                  <option value="clear_disk_cache">clear_disk_cache</option>
                </select>
              </div>
              <textarea
                rows={4}
                placeholder="Symptoms, remediation steps, and rollback guidance..."
                value={newRb.content}
                onChange={(e) => setNewRb({ ...newRb, content: e.target.value })}
                className="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-slate-200 font-mono"
                required
              />
              <input
                type="text"
                placeholder="Verification criteria"
                value={newRb.verification_criteria}
                onChange={(e) => setNewRb({ ...newRb, verification_criteria: e.target.value })}
                className="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-slate-200"
              />
              <button type="submit" className="w-full py-2 rounded-lg bg-purple-600 hover:bg-purple-500 text-white font-semibold">
                Save & Generate Vector Embedding
              </button>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}

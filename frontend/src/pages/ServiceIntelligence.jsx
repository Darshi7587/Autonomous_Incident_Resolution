import React, { useState } from 'react';
import { AppWindow, Database, Wifi, Layers } from 'lucide-react';
import ApplicationExplorer from './ApplicationExplorer';
import DatabaseExplorer from './DatabaseExplorer';
import NetworkExplorer from './NetworkExplorer';

const TABS = [
  { id: 'apps', label: 'Applications & OS Processes', icon: AppWindow },
  { id: 'databases', label: 'Databases & Connection Pools', icon: Database },
  { id: 'network', label: 'Network & Connectivity Probes', icon: Wifi }
];

export default function ServiceIntelligence() {
  const [activeTab, setActiveTab] = useState('apps');

  return (
    <div className="space-y-6 max-w-7xl mx-auto">
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 border-b border-slate-800/80 pb-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-100 flex items-center gap-2.5">
            <Layers className="w-6 h-6 text-cyan-400" />
            Service Intelligence
            <span className="text-xs px-2.5 py-0.5 rounded-full font-mono bg-cyan-500/10 text-cyan-300 border border-cyan-500/20">
              PROCESSES • DATABASES • NETWORK
            </span>
          </h1>
          <p className="text-sm text-slate-400 mt-1">
            Unified service health combining OS process telemetry, read-only database pool diagnostics, and live network/DNS probes.
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          {TABS.map((t) => {
            const Icon = t.icon;
            const active = activeTab === t.id;
            return (
              <button
                key={t.id}
                onClick={() => setActiveTab(t.id)}
                className={`px-3.5 py-2 rounded-lg text-xs font-medium flex items-center gap-2 border transition-all ${
                  active
                    ? 'bg-cyan-600/20 text-cyan-300 border-cyan-500/40'
                    : 'bg-slate-900/70 text-slate-400 border-slate-800 hover:text-slate-200'
                }`}
              >
                <Icon className="w-3.5 h-3.5" />
                {t.label}
              </button>
            );
          })}
        </div>
      </div>

      <div>
        {activeTab === 'apps' && <ApplicationExplorer />}
        {activeTab === 'databases' && <DatabaseExplorer />}
        {activeTab === 'network' && <NetworkExplorer />}
      </div>
    </div>
  );
}

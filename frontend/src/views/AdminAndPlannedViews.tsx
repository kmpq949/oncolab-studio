import React, { useEffect, useState } from 'react';
import {
  AlertTriangle,
  BookOpen,
  Bot,
  Cpu,
  HardDrive,
  Save,
  Settings,
  ShieldCheck,
} from 'lucide-react';
import { api } from '../api/client';
import type { ModuleDescriptor } from '../types/oncolab';

interface PlannedModuleViewProps {
  module: ModuleDescriptor | undefined;
  onReturnDashboard: () => void;
}

export const PlannedModuleView: React.FC<PlannedModuleViewProps> = ({
  module,
  onReturnDashboard,
}) => (
  <div className="max-w-3xl mx-auto sci-card p-6 space-y-4">
    <div className="flex items-center justify-between gap-2">
      <span className="px-2.5 py-1 rounded-full text-xs font-semibold uppercase bg-amber-100 text-amber-900 dark:bg-amber-900/50 dark:text-amber-200">
        Planned · {module?.phase || 'Future Phase'}
      </span>
      <span className="text-xs font-mono text-slate-500">
        validation_status: {module?.validation_status || 'not_implemented'}
      </span>
    </div>
    <h1 className="text-xl font-bold text-navybrand-800 dark:text-white">
      {module?.display_name || 'Planned Module'}
    </h1>
    <p className="text-sm text-slate-600 dark:text-slate-300">{module?.description}</p>
    <div className="p-4 rounded-lg bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 text-xs space-y-1.5 text-slate-600 dark:text-slate-300">
      <div className="font-semibold text-slate-800 dark:text-slate-100">
        Architectural Commitment — Zero Simulated Results
      </div>
      <p>
        In OncoLab Studio <strong>v0.1.0 — Pharmacology Foundation</strong>, only the Platform
        Foundation (Phase 0) and <strong>Universal Pharmacology Analyzer</strong> (Phase 1) are
        implemented. This module is registered in the stable module contract so it can be installed
        in {module?.phase || 'a subsequent phase'} without rewriting the application.
      </p>
      {module?.computational_dependencies && module.computational_dependencies.length > 0 && (
        <p>
          Planned computational stack:{' '}
          <span className="font-mono">{module.computational_dependencies.join(', ')}</span>
        </p>
      )}
    </div>
    <button type="button" onClick={onReturnDashboard} className="sci-btn-secondary">
      Return to Dashboard
    </button>
  </div>
);

interface AdminViewsProps {
  activeView:
    | 'settings'
    | 'data_storage'
    | 'computational_resources'
    | 'ai_config'
    | 'software_validation'
    | 'help_docs';
}

export const AdminViews: React.FC<AdminViewsProps> = ({ activeView }) => {
  const [settings, setSettings] = useState<Record<string, any> | null>(null);
  const [sysInfo, setSysInfo] = useState<Record<string, any> | null>(null);
  const [aiStatus, setAiStatus] = useState<Record<string, any> | null>(null);
  const [logs, setLogs] = useState<any[]>([]);
  const [savedMsg, setSavedMsg] = useState('');

  useEffect(() => {
    Promise.all([api.getSettings(), api.systemInfo(), api.getAiStatus(), api.getLogs(80)])
      .then(([s, info, ai, lg]) => {
        setSettings(s);
        setSysInfo(info);
        setAiStatus(ai);
        setLogs(lg.entries);
      })
      .catch(() => {});
  }, [activeView]);

  const handleSave = async () => {
    if (!settings) return;
    const updated = await api.updateSettings(settings);
    setSettings(updated);
    const ai = await api.getAiStatus();
    setAiStatus(ai);
    setSavedMsg('Workstation settings saved locally.');
    setTimeout(() => setSavedMsg(''), 3000);
  };

  return (
    <div className="max-w-5xl mx-auto space-y-5">
      {savedMsg && (
        <div className="p-3 rounded-lg bg-emerald-50 dark:bg-emerald-950/50 border border-emerald-200 dark:border-emerald-800 text-sm text-emerald-800 dark:text-emerald-200">
          {savedMsg}
        </div>
      )}

      {activeView === 'settings' && settings && (
        <div className="sci-card p-6 space-y-4">
          <div className="flex items-center gap-2 font-semibold text-navybrand-800 dark:text-white">
            <Settings className="w-5 h-5 text-tealbrand-600" />
            Workstation & Enterprise Network Settings
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-sm">
            <div>
              <label className="block text-xs font-medium text-slate-500 mb-1">
                Default Concentration Display Unit
              </label>
              <select
                className="sci-input"
                value={settings.default_concentration_unit}
                onChange={(e) =>
                  setSettings({ ...settings, default_concentration_unit: e.target.value })
                }
              >
                {['M', 'mM', 'uM', 'nM', 'pM', 'fM'].map((u) => (
                  <option key={u} value={u}>
                    {u}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-500 mb-1">
                Max Upload File Size (MB)
              </label>
              <input
                type="number"
                className="sci-input"
                value={settings.max_upload_mb}
                onChange={(e) => setSettings({ ...settings, max_upload_mb: Number(e.target.value) })}
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-500 mb-1">
                Optional Enterprise HTTP Proxy
              </label>
              <input
                className="sci-input"
                value={settings.proxy_http || ''}
                onChange={(e) => setSettings({ ...settings, proxy_http: e.target.value })}
                placeholder="http://proxy.corp.local:8080 (optional)"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-500 mb-1">
                Optional Enterprise HTTPS Proxy
              </label>
              <input
                className="sci-input"
                value={settings.proxy_https || ''}
                onChange={(e) => setSettings({ ...settings, proxy_https: e.target.value })}
                placeholder="http://proxy.corp.local:8080 (optional)"
              />
            </div>
          </div>
          <div className="flex items-center justify-between pt-3 border-t border-slate-200 dark:border-slate-800">
            <div className="text-xs text-slate-500">
              Bind address: <code className="font-mono">{settings.host}:{settings.port}</code> ·
              Telemetry: <strong>Disabled</strong> · Cloud Upload: <strong>Disabled</strong>
            </div>
            <button type="button" onClick={handleSave} className="sci-btn-primary">
              <Save className="w-4 h-4" /> Save Settings
            </button>
          </div>
        </div>
      )}

      {activeView === 'data_storage' && settings && sysInfo && (
        <div className="sci-card p-6 space-y-4">
          <div className="flex items-center gap-2 font-semibold text-navybrand-800 dark:text-white">
            <HardDrive className="w-5 h-5 text-tealbrand-600" />
            Local & Shared Enterprise Data Storage
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
            <div className="p-3 rounded-lg bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800">
              <div className="text-slate-500">Primary Data Directory</div>
              <div className="font-mono mt-1 break-all">{sysInfo.data_dir}</div>
            </div>
            <div className="p-3 rounded-lg bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800">
              <div className="text-slate-500">Metadata SQLite Database (Parquet stored separately)</div>
              <div className="font-mono mt-1 break-all">{sysInfo.db_path}</div>
            </div>
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-500 mb-1">
              Optional Enterprise-Approved Shared Storage Directory
            </label>
            <input
              className="sci-input font-mono"
              value={settings.shared_storage_dir || ''}
              onChange={(e) => setSettings({ ...settings, shared_storage_dir: e.target.value })}
              placeholder="e.g., Z:\\Research\\OncoLab_Shared or /mnt/oncolab_shared"
            />
          </div>
          <div className="flex items-center justify-between">
            <span className="text-xs text-slate-500">
              Disk free space: <strong>{sysInfo.disk_free_gb} GB</strong>
            </span>
            <button type="button" onClick={handleSave} className="sci-btn-primary">
              <Save className="w-4 h-4" /> Save Storage Settings
            </button>
          </div>
        </div>
      )}

      {activeView === 'computational_resources' && settings && sysInfo && (
        <div className="space-y-4">
          <div className="sci-card p-6 space-y-4">
            <div className="flex items-center gap-2 font-semibold text-navybrand-800 dark:text-white">
              <Cpu className="w-5 h-5 text-tealbrand-600" />
              Computational Resources & Worker Limits
            </div>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
              <div className="p-3 rounded-lg bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800">
                <div className="text-slate-500">CPU Cores</div>
                <div className="text-lg font-bold mt-0.5">{sysInfo.cpu_count}</div>
              </div>
              <div className="p-3 rounded-lg bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800">
                <div className="text-slate-500">Active Worker Pool</div>
                <div className="text-lg font-bold mt-0.5">{sysInfo.configured_workers}</div>
              </div>
              <div className="p-3 rounded-lg bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800">
                <div className="text-slate-500">System RAM</div>
                <div className="text-lg font-bold mt-0.5">
                  {sysInfo.memory_available_gb} / {sysInfo.memory_total_gb} GB
                </div>
              </div>
              <div className="p-3 rounded-lg bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800">
                <div className="text-slate-500">RAM Usage</div>
                <div className="text-lg font-bold mt-0.5">{sysInfo.memory_percent}%</div>
              </div>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label className="block text-xs font-medium text-slate-500 mb-1">
                  Background Analysis Worker Threads
                </label>
                <input
                  type="number"
                  min={1}
                  max={32}
                  className="sci-input"
                  value={settings.max_workers}
                  onChange={(e) => setSettings({ ...settings, max_workers: Number(e.target.value) })}
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-500 mb-1">
                  Soft Memory Limit (MB)
                </label>
                <input
                  type="number"
                  min={512}
                  className="sci-input"
                  value={settings.memory_limit_mb}
                  onChange={(e) =>
                    setSettings({ ...settings, memory_limit_mb: Number(e.target.value) })
                  }
                />
              </div>
            </div>
            <button type="button" onClick={handleSave} className="sci-btn-primary">
              <Save className="w-4 h-4" /> Apply Worker Limits
            </button>
          </div>

          <div className="sci-card p-5 space-y-2">
            <h3 className="text-sm font-semibold text-navybrand-800 dark:text-white">
              Recent Local Application Logs
            </h3>
            <div className="max-h-56 overflow-auto bg-slate-950 text-slate-200 rounded-lg p-3 font-mono text-[11px] space-y-1">
              {logs.length === 0 ? (
                <div className="text-slate-500">No recent log entries.</div>
              ) : (
                logs.map((entry, idx) => (
                  <div key={idx}>
                    <span className="text-slate-500">{entry.timestamp}</span>{' '}
                    <span className="text-tealbrand-200">[{entry.level}]</span> {entry.message}
                  </div>
                ))
              )}
            </div>
          </div>
        </div>
      )}

      {activeView === 'ai_config' && settings && aiStatus && (
        <div className="sci-card p-6 space-y-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2 font-semibold text-navybrand-800 dark:text-white">
              <Bot className="w-5 h-5 text-tealbrand-600" />
              Optional Enterprise AI Configuration (Disabled by Default)
            </div>
            <span className="px-2.5 py-0.5 rounded-full text-xs font-semibold bg-slate-100 dark:bg-slate-800">
              {settings.ai?.enabled ? 'Enabled' : 'Disabled (Default)'}
            </span>
          </div>
          <div className="p-3.5 rounded-lg bg-amber-50 dark:bg-amber-950/40 border border-amber-200 dark:border-amber-800 text-xs text-amber-900 dark:text-amber-200 flex gap-2">
            <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
            <div>
              All quantitative pharmacology calculations run 100% locally without AI or internet
              access. Never transmit confidential scientific data to unauthorized external AI
              services. API credentials are referenced only by environment variable name — never
              stored in plaintext.
            </div>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-sm">
            <div>
              <label className="block text-xs font-medium text-slate-500 mb-1">Provider Mode</label>
              <select
                className="sci-input"
                value={settings.ai?.provider || 'disabled'}
                onChange={(e) =>
                  setSettings({
                    ...settings,
                    ai: {
                      ...settings.ai,
                      provider: e.target.value,
                      enabled: e.target.value !== 'disabled',
                    },
                  })
                }
              >
                {aiStatus.supported_providers?.map((p: any) => (
                  <option key={p.id} value={p.id}>
                    {p.label}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-500 mb-1">
                Approved Endpoint URL
              </label>
              <input
                className="sci-input"
                value={settings.ai?.endpoint_url || ''}
                onChange={(e) =>
                  setSettings({ ...settings, ai: { ...settings.ai, endpoint_url: e.target.value } })
                }
                placeholder="https://approved-gateway.corp.local/v1"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-500 mb-1">Model / Deployment</label>
              <input
                className="sci-input"
                value={settings.ai?.model_name || ''}
                onChange={(e) =>
                  setSettings({ ...settings, ai: { ...settings.ai, model_name: e.target.value } })
                }
                placeholder="e.g., enterprise-gpt-4o or llama3-local"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-500 mb-1">
                API Key Environment Variable Name (never raw key)
              </label>
              <input
                className="sci-input font-mono"
                value={settings.ai?.api_key_env_var || ''}
                onChange={(e) =>
                  setSettings({
                    ...settings,
                    ai: { ...settings.ai, api_key_env_var: e.target.value },
                  })
                }
                placeholder="e.g., CORP_AI_API_KEY"
              />
            </div>
          </div>
          <ul className="text-xs text-slate-600 dark:text-slate-400 list-disc pl-5 space-y-1">
            {aiStatus.guardrails?.map((g: string, i: number) => (
              <li key={i}>{g}</li>
            ))}
          </ul>
          <button type="button" onClick={handleSave} className="sci-btn-primary">
            <Save className="w-4 h-4" /> Save AI Configuration
          </button>
        </div>
      )}

      {activeView === 'software_validation' && (
        <div className="sci-card p-6 space-y-4">
          <div className="flex items-center gap-2 font-semibold text-navybrand-800 dark:text-white">
            <ShieldCheck className="w-5 h-5 text-tealbrand-600" />
            Software Verification vs Scientific Validation Status
          </div>
          <div className="p-4 rounded-lg bg-amber-50 dark:bg-amber-950/40 border border-amber-200 dark:border-amber-800 text-xs text-amber-900 dark:text-amber-200">
            <strong>Research Use Only (RUO) — Evaluation Release (v0.1.0):</strong> Automated tests
            verify mathematical fidelity on deterministic synthetic datasets with known ground truth.
            Synthetic testing alone does <em>not</em> constitute formal scientific validation on
            real bench datasets or GxP/21 CFR Part 11 regulatory validation.
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
            <div className="p-4 rounded-lg border border-slate-200 dark:border-slate-800 space-y-1">
              <div className="font-semibold text-emerald-700 dark:text-emerald-300">
                Completed in v0.1.0 (Software Verification)
              </div>
              <ul className="list-disc pl-4 space-y-1 text-slate-600 dark:text-slate-300">
                <li>3PL / 4PL / 5PL (Richards exact midpoint) nonlinear regression verification</li>
                <li>Relative vs Absolute IC50/EC50, IC20, IC90 & out-of-range guardrails</li>
                <li>NCI-60 GI50 / TGI / LC50 / Gmax & Hafner GR50 / GRmax / GRinf / GEC50</li>
                <li>Strict T0 & positive control-growth enforcement (never substitutes viability)</li>
                <li>Biological vs technical replicate separation & user-approved outlier audit</li>
                <li>Z&apos;, SSMD, %CV, S/B, edge-effect & row/column artifact QC tests</li>
                <li>Localhost security, Origin rejection, and path traversal containment</li>
              </ul>
            </div>
            <div className="p-4 rounded-lg border border-slate-200 dark:border-slate-800 space-y-1">
              <div className="font-semibold text-navybrand-800 dark:text-slate-100">
                Required Before Production Scientific Sign-Off
              </div>
              <ul className="list-disc pl-4 space-y-1 text-slate-600 dark:text-slate-300">
                <li>Cross-validation on ≥25 real bench CTG/CTG-3D/HCI plates vs GraphPad Prism</li>
                <li>Cross-validation of GR metrics against published Hafner GRmetrics reference</li>
                <li>Institutional IT security review, signed Windows installer, and SBOM audit</li>
              </ul>
            </div>
          </div>
        </div>
      )}

      {activeView === 'help_docs' && (
        <div className="sci-card p-6 space-y-4">
          <div className="flex items-center gap-2 font-semibold text-navybrand-800 dark:text-white">
            <BookOpen className="w-5 h-5 text-tealbrand-600" />
            Help, Workflow Guide & Mathematical Reference
          </div>
          <div className="space-y-3 text-sm text-slate-700 dark:text-slate-300">
            <p>
              <strong>Standard 9-Step Workflow:</strong> Import Data → Define Experiment → Validate
              Data → Normalize → Analyze → Review Quality → Visualize → Interpret → Export.
            </p>
            <p>
              <strong>Quick Start:</strong> Click <em>Load Synthetic Oncology Example</em> on the
              Dashboard to automatically create a 2-cell-line (MDA-MB-231 vs MCF-7), 3-biological-replicate
              CellTiter-Glo study with Blank, Day-0 T0, DMSO Vehicle, and Staurosporine controls.
            </p>
            <p>
              <strong>GI50 &amp; GR50 Requirements:</strong> Growth inhibition and Hafner growth-rate
              metrics are automatically computed whenever your plate map includes valid{' '}
              <code>time_zero</code> (T0) controls and vehicle controls exhibit net positive growth (
              <code>N_veh &gt; 1.05 × N_T0</code>). Endpoint viability is never substituted.
            </p>
            <p>
              <strong>Outlier Policy:</strong> Candidate outliers detected by replicate modified
              Z-score or curve-fit standardized residuals are surfaced for review only — never
              excluded automatically. Approving an exclusion creates a new versioned run and writes
              an audit trail entry.
            </p>
            <p className="text-xs text-slate-500">
              Full documentation files are bundled in <code>docs/USER_GUIDE.md</code>,{' '}
              <code>docs/TROUBLESHOOTING.md</code>, and{' '}
              <code>validation/SCIENTIFIC_VALIDATION_REPORT.md</code>.
            </p>
          </div>
        </div>
      )}
    </div>
  );
};

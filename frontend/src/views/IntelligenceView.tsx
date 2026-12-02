import React, { useEffect, useState } from 'react';
import { AlertTriangle, Brain, CheckCircle2, FlaskConical, HelpCircle, Play, ShieldAlert } from 'lucide-react';
import { api } from '../api/client';
import { PlotlyChart } from '../components/PlotlyChart';
import type { AnalysisRun } from '../types/oncolab';

interface IntelligenceViewProps {
  initialTab: 'assistant' | 'moa' | 'troubleshooter';
  darkMode: boolean;
}

export const IntelligenceView: React.FC<IntelligenceViewProps> = ({ initialTab, darkMode }) => {
  const [tab, setTab] = useState<'assistant' | 'moa' | 'troubleshooter'>(initialTab);
  const [runs, setRuns] = useState<AnalysisRun[]>([]);
  const [selectedRunId, setSelectedRunId] = useState<string>('');
  const [question, setQuestion] = useState('');
  const [planInput, setPlanInput] = useState(
    'Evaluate Olaparib + ATR inhibitor synergy and GR50 in BRCA1-mutant MDA-MB-231 and PDO-CRC-014 organoids at 72h',
  );
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const [assistantRes, setAssistantRes] = useState<any | null>(null);
  const [planRes, setPlanRes] = useState<any | null>(null);
  const [moaRes, setMoaRes] = useState<any | null>(null);
  const [troubleRes, setTroubleRes] = useState<any | null>(null);

  useEffect(() => {
    setTab(initialTab);
  }, [initialTab]);

  useEffect(() => {
    api
      .listRuns()
      .then((r) => {
        setRuns(r.runs || []);
        if (r.runs?.length && !selectedRunId) {
          setSelectedRunId(r.runs[0].id);
        }
      })
      .catch(() => {});
  }, [selectedRunId]);

  const runAssistant = async () => {
    setLoading(true);
    setError('');
    try {
      const res = await api.intelligenceAssistant({
        run_id: selectedRunId || undefined,
        question,
      });
      setAssistantRes(res);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  const runPlan = async () => {
    setLoading(true);
    setError('');
    try {
      const res = await api.intelligencePlan(planInput);
      setPlanRes(res);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  const runMoa = async () => {
    setLoading(true);
    setError('');
    try {
      const res = await api.intelligenceMoa({});
      setMoaRes(res);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  const runTroubleshoot = async () => {
    setLoading(true);
    setError('');
    try {
      const res = await api.intelligenceTroubleshoot({ run_id: selectedRunId || undefined });
      setTroubleRes(res);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-5 max-w-7xl mx-auto">
      <div className="sci-card p-5 flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-tealbrand-600 dark:text-tealbrand-200">
            <Brain className="w-4 h-4" />
            <span>Phase 7 · Scientific Intelligence Suite</span>
          </div>
          <h1 className="text-xl font-bold text-navybrand-800 dark:text-white mt-0.5">
            Grounded Scientific Interpretation, Cross-Assay MOA &amp; QC Troubleshooter
          </h1>
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-1">
            External AI is strictly disabled by default. Every output cleanly separates (1) Observed Evidence,
            (2) Computationally Derived Results, (3) AI-Generated Interpretations, and (4) Testable Hypotheses.
          </p>
        </div>

        <div className="flex items-center gap-1.5 bg-slate-100 dark:bg-slate-800 p-1 rounded-lg text-xs">
          {[
            { id: 'assistant', label: 'AI Scientist & Planner', icon: <Brain className="w-3.5 h-3.5" /> },
            { id: 'moa', label: 'MOA Explorer', icon: <FlaskConical className="w-3.5 h-3.5" /> },
            { id: 'troubleshooter', label: 'Troubleshooter', icon: <HelpCircle className="w-3.5 h-3.5" /> },
          ].map((item) => (
            <button
              key={item.id}
              type="button"
              onClick={() => setTab(item.id as any)}
              data-testid={`intel-tab-${item.id}`}
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md font-semibold transition-colors ${
                tab === item.id
                  ? 'bg-white dark:bg-slate-900 text-tealbrand-700 dark:text-tealbrand-200 shadow-sm'
                  : 'text-slate-600 dark:text-slate-400 hover:text-slate-900'
              }`}
            >
              {item.icon}
              {item.label}
            </button>
          ))}
        </div>
      </div>

      {error && (
        <div className="p-3 rounded-lg bg-rose-50 dark:bg-rose-950/40 border border-rose-200 dark:border-rose-800 text-xs text-rose-700 dark:text-rose-200">
          {error}
        </div>
      )}

      {/* TAB 1: AI Research Assistant & Experimental Plan Structurer */}
      {tab === 'assistant' && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
          <div className="sci-card p-5 space-y-4">
            <h2 className="text-sm font-bold text-navybrand-800 dark:text-white">
              Grounded Analysis Run Explainer (4-Tier Evidence Separation)
            </h2>
            <label className="block text-xs space-y-1">
              <span className="font-semibold text-slate-600 dark:text-slate-300">Target Analysis Run</span>
              <select
                value={selectedRunId}
                onChange={(e) => setSelectedRunId(e.target.value)}
                className="sci-input w-full"
              >
                <option value="">Latest saved workspace run</option>
                {runs.map((r) => (
                  <option key={r.id} value={r.id}>
                    [{r.module_id}] {r.name}
                  </option>
                ))}
              </select>
            </label>
            <label className="block text-xs space-y-1">
              <span className="font-semibold text-slate-600 dark:text-slate-300">
                Optional Scientific Question
              </span>
              <input
                type="text"
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                placeholder="e.g., Which series shows net cytotoxicity vs cytostasis?"
                className="sci-input w-full"
              />
            </label>
            <button
              type="button"
              onClick={runAssistant}
              disabled={loading}
              className="sci-btn-primary"
              data-testid="intel-assistant-btn"
            >
              <Play className="w-4 h-4" />
              Generate 4-Tier Grounded Summary
            </button>

            {assistantRes && (
              <div className="space-y-3 text-xs pt-2" data-testid="intel-assistant-results">
                <div className="flex items-center justify-between text-[11px] font-mono text-slate-500">
                  <span>Mode: {assistantRes.mode}</span>
                  <span>External AI Enabled: {String(assistantRes.ai_enabled)}</span>
                </div>
                <div className="p-3 rounded-lg bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800">
                  <div className="font-bold text-navybrand-800 dark:text-white mb-1">
                    1. Observed Experimental Evidence
                  </div>
                  <ul className="list-disc pl-4 space-y-1 text-slate-700 dark:text-slate-300">
                    {assistantRes.observed_experimental_evidence.map((s: string, i: number) => (
                      <li key={i}>{s}</li>
                    ))}
                  </ul>
                </div>
                <div className="p-3 rounded-lg bg-tealbrand-50/50 dark:bg-tealbrand-950/30 border border-tealbrand-200 dark:border-tealbrand-800">
                  <div className="font-bold text-tealbrand-800 dark:text-tealbrand-200 mb-1">
                    2. Computationally Derived Results
                  </div>
                  <ul className="list-disc pl-4 space-y-1 text-slate-700 dark:text-slate-300">
                    {assistantRes.computationally_derived_results.map((s: string, i: number) => (
                      <li key={i}>{s}</li>
                    ))}
                  </ul>
                </div>
                <div className="p-3 rounded-lg bg-amber-50 dark:bg-amber-950/30 border border-amber-200 dark:border-amber-800">
                  <div className="font-bold text-amber-900 dark:text-amber-200 mb-1">
                    3. AI-Generated Interpretations
                  </div>
                  <ul className="list-disc pl-4 space-y-1 text-amber-900/90 dark:text-amber-200/90">
                    {assistantRes.ai_generated_interpretations.map((s: string, i: number) => (
                      <li key={i}>{s}</li>
                    ))}
                  </ul>
                </div>
                <div className="p-3 rounded-lg bg-indigo-50 dark:bg-indigo-950/30 border border-indigo-200 dark:border-indigo-800">
                  <div className="font-bold text-indigo-900 dark:text-indigo-200 mb-1">
                    4. Hypotheses Requiring Experimental Confirmation
                  </div>
                  <ul className="list-disc pl-4 space-y-1 text-indigo-900/90 dark:text-indigo-200/90">
                    {assistantRes.hypotheses_requiring_confirmation.map((s: string, i: number) => (
                      <li key={i}>{s}</li>
                    ))}
                  </ul>
                </div>
              </div>
            )}
          </div>

          <div className="sci-card p-5 space-y-4">
            <h2 className="text-sm font-bold text-navybrand-800 dark:text-white">
              Deterministic Experimental Plan Structurer
            </h2>
            <label className="block text-xs space-y-1">
              <span className="font-semibold text-slate-600 dark:text-slate-300">
                Describe Your In Vitro Assay Objective
              </span>
              <textarea
                rows={4}
                value={planInput}
                onChange={(e) => setPlanInput(e.target.value)}
                className="sci-input w-full"
              />
            </label>
            <button
              type="button"
              onClick={runPlan}
              disabled={loading}
              className="sci-btn-secondary"
              data-testid="intel-plan-btn"
            >
              <Play className="w-4 h-4" />
              Structure Reproducible Assay Plan
            </button>

            {planRes && (
              <div className="space-y-3 text-xs pt-2" data-testid="intel-plan-results">
                <div className="p-3 rounded-lg bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 space-y-1.5">
                  <div>
                    <strong>Modalities:</strong> {planRes.recommended_assays.join(' · ')}
                  </div>
                  <div>
                    <strong>Detected Models:</strong> {planRes.biological_models.join(', ')}
                  </div>
                  <div>
                    <strong>Time Points:</strong> {planRes.time_points.join(', ')}
                  </div>
                  <div>
                    <strong>Plate &amp; Format:</strong> {planRes.plate_and_format}
                  </div>
                  <div>
                    <strong>Dose Grid:</strong> {planRes.dose_and_control_design}
                  </div>
                </div>
                <div className="p-3 rounded-lg bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800">
                  <div className="font-bold mb-1">QC Acceptance Criteria</div>
                  <ul className="list-disc pl-4 space-y-0.5 text-slate-600 dark:text-slate-300">
                    {planRes.qc_acceptance_criteria.map((c: string, i: number) => (
                      <li key={i}>{c}</li>
                    ))}
                  </ul>
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {/* TAB 2: MOA Explorer */}
      {tab === 'moa' && (
        <div className="space-y-4">
          <div className="sci-card p-5 flex flex-wrap items-center justify-between gap-3">
            <div className="text-xs text-slate-600 dark:text-slate-300">
              Aggregates saved Pharmacology (pIC50, Emax, GRmax), Drug Synergy (Bliss Δ), Single-Cell
              (Sub-G1 / G2/M), Organoid 3D, and Microscopy γH2AX runs into a cross-assay MOA matrix.
            </div>
            <button
              type="button"
              onClick={runMoa}
              disabled={loading}
              className="sci-btn-primary"
              data-testid="intel-moa-btn"
            >
              <Play className="w-4 h-4" />
              Build Cross-Assay MOA Matrix
            </button>
          </div>

          {moaRes && (
            <div className="space-y-4" data-testid="intel-moa-results">
              {moaRes.signatures.length === 0 ? (
                <div className="sci-card p-6 text-xs text-slate-500">
                  No saved analysis runs found yet. Run Pharmacology, Synergy, Single-Cell, Organoid, or Microscopy first.
                </div>
              ) : (
                <>
                  <div className="sci-card p-4">
                    <h3 className="text-sm font-bold text-navybrand-800 dark:text-white mb-2">
                      Cross-Assay Phenotypic Z-Score Signature Heatmap ({moaRes.n_entities} Entities across{' '}
                      {moaRes.n_runs_analyzed} Runs)
                    </h3>
                    <PlotlyChart
                      darkMode={darkMode}
                      height={Math.max(280, 50 + moaRes.signatures.length * 32)}
                      data={[
                        {
                          z: moaRes.heatmap.z_scores,
                          x: moaRes.heatmap.features,
                          y: moaRes.heatmap.entities,
                          type: 'heatmap',
                          colorscale: 'RdBu',
                          reversescale: true,
                          zmid: 0,
                        },
                      ]}
                      layout={{
                        margin: { t: 20, r: 20, b: 50, l: 170 },
                      }}
                    />
                  </div>

                  <div className="sci-card p-4 overflow-x-auto">
                    <table className="w-full text-xs text-left border-collapse">
                      <thead>
                        <tr className="border-b border-slate-200 dark:border-slate-800 text-slate-500">
                          <th className="py-2 pr-2">Compound / Pair</th>
                          <th className="py-2 pr-2">MOA Classification</th>
                          <th className="py-2 pr-2">Sources</th>
                          <th className="py-2 pr-2">pIC50</th>
                          <th className="py-2 pr-2">Emax (%)</th>
                          <th className="py-2 pr-2">GRmax</th>
                          <th className="py-2">Rationale</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                        {moaRes.signatures.map((s: any) => (
                          <tr key={s.entity}>
                            <td className="py-2 font-semibold">{s.entity}</td>
                            <td className="py-2">
                              <span className="px-2 py-0.5 rounded-full bg-tealbrand-100 dark:bg-tealbrand-900/50 text-tealbrand-800 dark:text-tealbrand-200 font-semibold">
                                {s.moa_class}
                              </span>
                            </td>
                            <td className="py-2 text-slate-500">{s.sources.join(', ')}</td>
                            <td className="py-2 font-mono">{s.pIC50 ?? '—'}</td>
                            <td className="py-2 font-mono">{s.emax_pct ?? '—'}</td>
                            <td className="py-2 font-mono">{s.grmax ?? '—'}</td>
                            <td className="py-2 text-slate-600 dark:text-slate-300">{s.rationale}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </>
              )}
            </div>
          )}
        </div>
      )}

      {/* TAB 3: Experimental Troubleshooter */}
      {tab === 'troubleshooter' && (
        <div className="space-y-4">
          <div className="sci-card p-5 flex flex-wrap items-end justify-between gap-4">
            <label className="flex-1 min-w-[240px] text-xs space-y-1">
              <span className="font-semibold text-slate-600 dark:text-slate-300">
                Select Analysis Run to Diagnose
              </span>
              <select
                value={selectedRunId}
                onChange={(e) => setSelectedRunId(e.target.value)}
                className="sci-input w-full"
              >
                <option value="">Latest saved workspace run</option>
                {runs.map((r) => (
                  <option key={r.id} value={r.id}>
                    [{r.module_id}] {r.name}
                  </option>
                ))}
              </select>
            </label>
            <button
              type="button"
              onClick={runTroubleshoot}
              disabled={loading}
              className="sci-btn-primary"
              data-testid="intel-troubleshoot-btn"
            >
              <Play className="w-4 h-4" />
              Run QC &amp; Curve Diagnostics
            </button>
          </div>

          {troubleRes && (
            <div className="space-y-3" data-testid="intel-troubleshoot-results">
              <div className="sci-card p-4 flex items-center justify-between text-xs">
                <div>
                  Overall Assay Health:{' '}
                  <strong className="uppercase">{troubleRes.overall_health}</strong>
                </div>
                <div className="font-mono text-slate-500">
                  Critical: {troubleRes.n_critical} · Warnings: {troubleRes.n_warning} · Info: {troubleRes.n_info}
                </div>
              </div>
              {troubleRes.findings.map((f: any, idx: number) => (
                <div
                  key={idx}
                  className="sci-card p-4 space-y-2 border-l-4"
                  style={{
                    borderLeftColor:
                      f.severity === 'critical'
                        ? '#DC2626'
                        : f.severity === 'warning'
                          ? '#D97706'
                          : '#0F766E',
                  }}
                >
                  <div className="flex items-center gap-2 text-sm font-bold text-navybrand-800 dark:text-white">
                    {f.severity === 'critical' ? (
                      <ShieldAlert className="w-4 h-4 text-rose-600" />
                    ) : f.severity === 'warning' ? (
                      <AlertTriangle className="w-4 h-4 text-amber-600" />
                    ) : (
                      <CheckCircle2 className="w-4 h-4 text-tealbrand-600" />
                    )}
                    <span>{f.title}</span>
                    <span className="ml-auto text-[11px] uppercase px-2 py-0.5 rounded bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300">
                      {f.category}
                    </span>
                  </div>
                  <div className="text-xs text-slate-700 dark:text-slate-300">
                    <strong>Observed Evidence:</strong> {f.observed_evidence}
                  </div>
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs pt-1">
                    <div>
                      <div className="font-semibold text-slate-600 dark:text-slate-400">Likely Causes</div>
                      <ul className="list-disc pl-4 text-slate-600 dark:text-slate-300">
                        {f.likely_causes.map((c: string, i: number) => (
                          <li key={i}>{c}</li>
                        ))}
                      </ul>
                    </div>
                    <div>
                      <div className="font-semibold text-tealbrand-700 dark:text-tealbrand-200">
                        Recommended Actions
                      </div>
                      <ul className="list-disc pl-4 text-slate-700 dark:text-slate-200">
                        {f.recommended_actions.map((a: string, i: number) => (
                          <li key={i}>{a}</li>
                        ))}
                      </ul>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
};

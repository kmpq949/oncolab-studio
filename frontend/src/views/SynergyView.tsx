import React, { useEffect, useState } from 'react';
import { Grid3X3, Play } from 'lucide-react';
import { api } from '../api/client';
import { PlotlyChart } from '../components/PlotlyChart';
import type { Dataset } from '../types/oncolab';

interface SynergyViewProps {
  darkMode: boolean;
  onRefreshWorkspace: () => void;
}

export const SynergyView: React.FC<SynergyViewProps> = ({ darkMode, onRefreshWorkspace }) => {
  const [datasets, setDatasets] = useState<Dataset[]>([]);
  const [selectedDatasetId, setSelectedDatasetId] = useState('');
  const [responseMode, setResponseMode] = useState<'viability_pct' | 'inhibition_pct'>('viability_pct');
  const [results, setResults] = useState<any | null>(null);
  const [pairIdx, setPairIdx] = useState(0);
  const [modelTab, setModelTab] = useState<'bliss' | 'loewe' | 'hsa' | 'zip'>('bliss');
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');

  useEffect(() => {
    api.listDatasets().then((r) => {
      setDatasets(r.datasets);
      if (r.datasets[0]) setSelectedDatasetId(r.datasets[0].id);
    });
  }, []);

  const handleLoadExample = async () => {
    setBusy(true);
    setErr('');
    try {
      const res = await api.synergyLoadExample();
      setResults(res.results);
      setPairIdx(0);
      setSelectedDatasetId(res.dataset.id);
      onRefreshWorkspace();
    } catch (e: any) {
      setErr(e.message);
    } finally {
      setBusy(false);
    }
  };

  const handleRun = async () => {
    if (!selectedDatasetId) return;
    setBusy(true);
    setErr('');
    try {
      const res = await api.synergyRun({
        dataset_id: selectedDatasetId,
        config: { response_mode: responseMode },
      });
      setResults(res.results);
      setPairIdx(0);
      onRefreshWorkspace();
    } catch (e: any) {
      setErr(e.message);
    } finally {
      setBusy(false);
    }
  };

  const pair = results?.pairs?.[pairIdx];

  return (
    <div className="space-y-4 max-w-7xl mx-auto">
      <div className="sci-card p-5 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h1 className="text-lg font-bold text-navybrand-800 dark:text-white flex items-center gap-2">
              <Grid3X3 className="w-5 h-5 text-tealbrand-600" />
              Drug Combination &amp; Synergy Analyzer (Bliss · Loewe · HSA · ZIP)
            </h1>
            <p className="text-xs text-slate-500">
              Verified mathematical synergy modeling with 4-model comparison, Most Synergistic Area (MSA), Combination Sensitivity Score (CSS), and replicate consistency.
            </p>
          </div>
          <button
            type="button"
            onClick={handleLoadExample}
            disabled={busy}
            className="sci-btn-primary !text-xs"
            data-testid="synergy-load-example-btn"
          >
            <Play className="w-3.5 h-3.5" />
            {busy ? 'Computing...' : 'Load Synthetic Synergy Study (3 Pairs × 3 Reps)'}
          </button>
        </div>

        <div className="flex flex-wrap items-end gap-3 text-xs">
          <div className="flex-1 min-w-[220px]">
            <label className="block text-slate-500 mb-1">Combination Dataset</label>
            <select
              className="sci-input"
              value={selectedDatasetId}
              onChange={(e) => setSelectedDatasetId(e.target.value)}
            >
              <option value="">Select dataset...</option>
              {datasets.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.name} ({d.row_count} rows)
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-slate-500 mb-1">Input Scale</label>
            <select
              className="sci-input"
              value={responseMode}
              onChange={(e) => setResponseMode(e.target.value as any)}
            >
              <option value="viability_pct">Percent Viability (100% = Vehicle)</option>
              <option value="inhibition_pct">Percent Inhibition (0% = Vehicle)</option>
            </select>
          </div>
          <button
            type="button"
            onClick={handleRun}
            disabled={!selectedDatasetId || busy}
            className="sci-btn-secondary !text-xs"
          >
            Run Synergy Analysis
          </button>
        </div>
        {err && <div className="p-3 rounded-lg bg-rose-50 text-rose-800 text-xs">{err}</div>}
      </div>

      {pair && (
        <>
          {/* Pair Selector */}
          <div className="flex flex-wrap gap-2">
            {results.pairs.map((p: any, i: number) => (
              <button
                key={p.pair_id}
                type="button"
                onClick={() => setPairIdx(i)}
                className={`px-3 py-1.5 rounded-lg text-xs font-medium border ${
                  i === pairIdx
                    ? 'bg-tealbrand-600 text-white border-tealbrand-600'
                    : 'bg-white dark:bg-slate-900 border-slate-200 dark:border-slate-700'
                }`}
              >
                {p.pair_id}
              </button>
            ))}
          </div>

          {/* 4-Model Comparison Table + Efficacy & Replicate Consistency */}
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-4 text-xs">
            <div className="lg:col-span-2 sci-card p-4 space-y-2">
              <div className="font-bold text-navybrand-800 dark:text-white">
                Reference Model Comparison — {pair.pair_id}
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-left border-collapse" data-testid="synergy-model-table">
                  <thead className="bg-slate-100 dark:bg-slate-900">
                    <tr>
                      <th className="px-2.5 py-1.5">Model</th>
                      <th className="px-2.5 py-1.5">Mean δ</th>
                      <th className="px-2.5 py-1.5">95% CI</th>
                      <th className="px-2.5 py-1.5">p-value</th>
                      <th className="px-2.5 py-1.5">MSA (3×3)</th>
                      <th className="px-2.5 py-1.5">Peak Syn / Antag</th>
                      <th className="px-2.5 py-1.5">Classification</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                    {pair.model_comparison.map((m: any) => (
                      <tr key={m.model}>
                        <td className="px-2.5 py-1.5 font-bold font-mono">{m.model}</td>
                        <td className="px-2.5 py-1.5 font-mono font-semibold">{m.mean_score}</td>
                        <td className="px-2.5 py-1.5 font-mono">
                          {m.ci95 ? `[${m.ci95[0]}, ${m.ci95[1]}]` : '—'}
                        </td>
                        <td className="px-2.5 py-1.5 font-mono">{m.p_value ?? '—'}</td>
                        <td className="px-2.5 py-1.5 font-mono">{m.msa_score ?? '—'}</td>
                        <td className="px-2.5 py-1.5 font-mono">
                          +{m.max_synergy} / {m.min_antagonism}
                        </td>
                        <td className="px-2.5 py-1.5">
                          <span
                            className={`px-2 py-0.5 rounded-full text-[10px] font-bold uppercase ${
                              m.classification === 'synergistic'
                                ? 'bg-rose-100 text-rose-800'
                                : m.classification === 'antagonistic'
                                  ? 'bg-blue-100 text-blue-800'
                                  : 'bg-slate-100 text-slate-700'
                            }`}
                          >
                            {m.classification}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            <div className="sci-card p-4 space-y-2">
              <div className="font-bold text-navybrand-800 dark:text-white">
                Combination Efficacy &amp; Replicate Consistency
              </div>
              <div className="grid grid-cols-2 gap-2">
                <div className="p-2.5 rounded bg-slate-50 dark:bg-slate-950">
                  <div className="text-slate-500">Mean Combo Inhibition (CSS)</div>
                  <div className="text-base font-bold font-mono">
                    {pair.combination_efficacy.mean_combination_inhibition_pct}%
                  </div>
                </div>
                <div className="p-2.5 rounded bg-slate-50 dark:bg-slate-950">
                  <div className="text-slate-500">Max Combo Inhibition</div>
                  <div className="text-base font-bold font-mono">
                    {pair.combination_efficacy.max_combination_inhibition_pct}%
                  </div>
                </div>
                <div className="p-2.5 rounded bg-slate-50 dark:bg-slate-950">
                  <div className="text-slate-500">Replicates / Within SD</div>
                  <div className="font-mono font-bold">
                    n={pair.replicate_consistency.n_replicates} · ±{pair.replicate_consistency.mean_within_cell_sd_pct}%
                  </div>
                </div>
                <div className="p-2.5 rounded bg-slate-50 dark:bg-slate-950">
                  <div className="text-slate-500">Inter-Replicate Pearson r</div>
                  <div className="font-mono font-bold">
                    {pair.replicate_consistency.mean_inter_replicate_pearson_r ?? 'N/A'}
                  </div>
                </div>
              </div>
            </div>
          </div>

          {/* Interactive Response & Synergy Heatmaps */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <div className="sci-card p-4">
              <PlotlyChart
                darkMode={darkMode}
                height={400}
                data={[
                  {
                    z: pair.observed_inhibition_pct,
                    x: pair.concs_b.map((v: number) => String(v)),
                    y: pair.concs_a.map((v: number) => String(v)),
                    type: 'heatmap',
                    colorscale: 'Teal',
                    zmin: 0,
                    zmax: 100,
                  },
                ]}
                layout={{
                  title: `Observed Combination Inhibition (%) — ${pair.drug_a} × ${pair.drug_b}`,
                  xaxis: { title: `${pair.drug_b} Concentration` },
                  yaxis: { title: `${pair.drug_a} Concentration` },
                }}
              />
            </div>

            <div className="sci-card p-4 space-y-2">
              <div className="flex items-center justify-between">
                <span className="text-xs font-bold text-navybrand-800 dark:text-white">
                  Synergy Score Heatmap (Red = Synergy &gt; +10, Blue = Antagonism &lt; −10)
                </span>
                <div className="flex gap-1">
                  {(['bliss', 'loewe', 'hsa', 'zip'] as const).map((m) => (
                    <button
                      key={m}
                      type="button"
                      onClick={() => setModelTab(m)}
                      className={`px-2 py-0.5 rounded text-[11px] font-mono uppercase border ${
                        modelTab === m
                          ? 'bg-tealbrand-600 text-white border-tealbrand-600'
                          : 'border-slate-300 dark:border-slate-700'
                      }`}
                    >
                      {m}
                    </button>
                  ))}
                </div>
              </div>
              <PlotlyChart
                darkMode={darkMode}
                height={370}
                data={[
                  {
                    z: pair.models[modelTab].delta_matrix,
                    x: pair.concs_b.map((v: number) => String(v)),
                    y: pair.concs_a.map((v: number) => String(v)),
                    type: 'heatmap',
                    colorscale: 'RdBu',
                    reversescale: true,
                    zmid: 0,
                    zmin: -45,
                    zmax: 45,
                  },
                ]}
                layout={{
                  title: `${modelTab.toUpperCase()} Synergy Landscape (Mean δ = ${pair.models[modelTab].summary.mean_score})`,
                  xaxis: { title: `${pair.drug_b} Concentration` },
                  yaxis: { title: `${pair.drug_a} Concentration` },
                }}
              />
            </div>
          </div>

          <details className="sci-card p-4 text-xs">
            <summary className="cursor-pointer font-semibold text-navybrand-800 dark:text-white">
              Mathematical Reference Model Definitions (HSA, Bliss, Loewe Brent Root-Finding, ZIP)
            </summary>
            <div className="mt-2 space-y-1.5 text-slate-600 dark:text-slate-300">
              {Object.entries(results.metric_definitions || {}).map(([k, v]) => (
                <div key={k}>
                  <span className="font-mono font-semibold text-tealbrand-700 dark:text-tealbrand-200">{k}:</span>{' '}
                  {String(v)}
                </div>
              ))}
            </div>
          </details>
        </>
      )}
    </div>
  );
};

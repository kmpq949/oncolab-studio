import React, { useEffect, useState } from 'react';
import { Play, ScatterChart } from 'lucide-react';
import { api } from '../api/client';
import { PlotlyChart } from '../components/PlotlyChart';
import type { Dataset } from '../types/oncolab';

const CC_COLORS: Record<string, string> = {
  'Sub-G1': '#BE123C',
  G1: '#0F4C5C',
  S: '#D97706',
  'G2/M': '#1D4ED8',
  Polyploid: '#6D28D9',
  Unclassified: '#94A3B8',
};

export const SingleCellView: React.FC<{ darkMode: boolean; onRefreshWorkspace: () => void }> = ({
  darkMode,
  onRefreshWorkspace,
}) => {
  const [datasets, setDatasets] = useState<Dataset[]>([]);
  const [selectedDatasetId, setSelectedDatasetId] = useState('');
  const [embeddingMethod, setEmbeddingMethod] = useState<'pca' | 'diffusion_manifold'>('pca');
  const [clusteringMethod, setClusteringMethod] = useState<'kmeans' | 'gmm'>('kmeans');
  const [nClusters, setNClusters] = useState(4);
  const [pharmTarget, setPharmTarget] = useState<'pct_sub_g1' | 'pct_g2m' | 'phenotypic_distance'>('pct_sub_g1');
  const [colorBy, setColorBy] = useState<'cell_cycle' | 'cluster' | 'phenotypic_distance'>('cell_cycle');

  const [results, setResults] = useState<any | null>(null);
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
      const res = await api.singleCellLoadExample();
      setResults(res.results);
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
      const res = await api.singleCellRun({
        dataset_id: selectedDatasetId,
        config: {
          embedding_method: embeddingMethod,
          clustering_method: clusteringMethod,
          n_clusters: nClusters,
          pharmacology_target: pharmTarget,
        },
      });
      setResults(res.results);
      onRefreshWorkspace();
    } catch (e: any) {
      setErr(e.message);
    } finally {
      setBusy(false);
    }
  };

  const pts = results?.embedding?.points;
  const ccConds: any[] = results?.cell_cycle?.by_condition || [];
  const popCurve = results?.population_pharmacology?.curves?.[0];

  return (
    <div className="space-y-4 max-w-7xl mx-auto">
      <div className="sci-card p-5 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h1 className="text-lg font-bold text-navybrand-800 dark:text-white flex items-center gap-2">
              <ScatterChart className="w-5 h-5 text-tealbrand-600" />
              Single-Cell Phenotyping Studio
            </h1>
            <p className="text-xs text-slate-500">
              Harmony / IN Carta / CellProfiler single-cell profiling · PCA &amp; Diffusion Manifold · Vehicle-calibrated Cell Cycle · Biological-replicate-aware Subpopulation Pharmacology.
            </p>
          </div>
          <button
            type="button"
            onClick={handleLoadExample}
            disabled={busy}
            className="sci-btn-primary !text-xs"
            data-testid="sc-load-example-btn"
          >
            <Play className="w-3.5 h-3.5" />
            {busy ? 'Profiling Cells...' : 'Load Synthetic HCI Study (5,280 Cells)'}
          </button>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-6 gap-2.5 text-xs items-end">
          <div className="lg:col-span-2">
            <label className="block text-slate-500 mb-1">Single-Cell Dataset</label>
            <select
              className="sci-input"
              value={selectedDatasetId}
              onChange={(e) => setSelectedDatasetId(e.target.value)}
            >
              <option value="">Select dataset...</option>
              {datasets.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.name} ({d.row_count.toLocaleString()} rows)
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-slate-500 mb-1">Embedding</label>
            <select
              className="sci-input"
              value={embeddingMethod}
              onChange={(e) => setEmbeddingMethod(e.target.value as any)}
            >
              <option value="pca">PCA</option>
              <option value="diffusion_manifold">Diffusion Manifold (PHATE-op)</option>
            </select>
          </div>
          <div>
            <label className="block text-slate-500 mb-1">Clustering / k</label>
            <div className="flex gap-1">
              <select
                className="sci-input"
                value={clusteringMethod}
                onChange={(e) => setClusteringMethod(e.target.value as any)}
              >
                <option value="kmeans">K-Means</option>
                <option value="gmm">GMM</option>
              </select>
              <input
                type="number"
                min={2}
                max={10}
                className="sci-input !w-14"
                value={nClusters}
                onChange={(e) => setNClusters(Number(e.target.value))}
              />
            </div>
          </div>
          <div>
            <label className="block text-slate-500 mb-1">Population EC50 Target</label>
            <select
              className="sci-input"
              value={pharmTarget}
              onChange={(e) => setPharmTarget(e.target.value as any)}
            >
              <option value="pct_sub_g1">% Sub-G1 (Apoptotic)</option>
              <option value="pct_g2m">% G2/M Arrest</option>
              <option value="phenotypic_distance">Phenotypic Distance</option>
            </select>
          </div>
          <button
            type="button"
            onClick={handleRun}
            disabled={!selectedDatasetId || busy}
            className="sci-btn-secondary justify-center !text-xs"
          >
            Run Studio
          </button>
        </div>
        {err && <div className="p-3 rounded-lg bg-rose-50 text-rose-800 text-xs">{err}</div>}
      </div>

      {results && pts && (
        <>
          {/* Summary KPIs */}
          <div className="grid grid-cols-2 sm:grid-cols-5 gap-3 text-xs">
            <div className="sci-card p-3.5">
              <div className="text-slate-500">Total Cells Analyzed</div>
              <div className="text-xl font-bold" data-testid="sc-total-cells">
                {results.total_cells.toLocaleString()}
              </div>
            </div>
            <div className="sci-card p-3.5">
              <div className="text-slate-500">Detected Schema</div>
              <div className="text-sm font-mono font-bold mt-1">{results.source_format_detected}</div>
            </div>
            <div className="sci-card p-3.5">
              <div className="text-slate-500">Cluster Silhouette</div>
              <div className="text-xl font-bold font-mono">{results.clustering.silhouette_score ?? '—'}</div>
            </div>
            <div className="sci-card p-3.5">
              <div className="text-slate-500">Heterogeneity (Entropy)</div>
              <div className="text-xl font-bold font-mono">{results.clustering.shannon_entropy_bits} bits</div>
            </div>
            <div className="sci-card p-3.5">
              <div className="text-slate-500">Population {popCurve?.potency_label || 'EC50'}</div>
              <div className="text-base font-bold font-mono text-tealbrand-700 dark:text-tealbrand-200 mt-0.5">
                {popCurve?.relative_potency_display || 'N/A'}
              </div>
            </div>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            {/* 2D High-Dimensional Embedding */}
            <div className="sci-card p-4 space-y-2">
              <div className="flex items-center justify-between text-xs">
                <span className="font-bold text-navybrand-800 dark:text-white">
                  2D Single-Cell Embedding ({results.embedding.method.toUpperCase()}, {results.embedded_cells.toLocaleString()} plotted)
                </span>
                <select
                  className="sci-input !w-40"
                  value={colorBy}
                  onChange={(e) => setColorBy(e.target.value as any)}
                >
                  <option value="cell_cycle">Color by Cell Cycle</option>
                  <option value="cluster">Color by Cluster</option>
                  <option value="phenotypic_distance">Color by Perturbation Dist</option>
                </select>
              </div>
              <PlotlyChart
                darkMode={darkMode}
                height={380}
                data={
                  colorBy === 'cell_cycle'
                    ? ['Sub-G1', 'G1', 'S', 'G2/M', 'Polyploid'].map((phase) => {
                        const idxs = pts.cell_cycle
                          .map((c: string, i: number) => (c === phase ? i : -1))
                          .filter((i: number) => i >= 0);
                        return {
                          x: idxs.map((i: number) => pts.x[i]),
                          y: idxs.map((i: number) => pts.y[i]),
                          type: 'scattergl',
                          mode: 'markers',
                          name: phase,
                          marker: { size: 4, opacity: 0.65, color: CC_COLORS[phase] },
                        };
                      })
                    : [
                        {
                          x: pts.x,
                          y: pts.y,
                          type: 'scattergl',
                          mode: 'markers',
                          marker: {
                            size: 4,
                            opacity: 0.7,
                            color: colorBy === 'cluster' ? pts.cluster : pts.phenotypic_distance,
                            colorscale: 'Viridis',
                            showscale: true,
                          },
                        },
                      ]
                }
                layout={{
                  title:
                    results.embedding.method === 'pca'
                      ? `PCA (PC1 ${results.embedding.pca_explained_variance_pct?.[0] ?? 0}%, PC2 ${results.embedding.pca_explained_variance_pct?.[1] ?? 0}%)`
                      : 'Diffusion Manifold Embedding',
                  xaxis: { title: 'Dim 1' },
                  yaxis: { title: 'Dim 2' },
                }}
              />
            </div>

            {/* DNA vs EdU Vehicle-Calibrated Cell-Cycle Scatter */}
            <div className="sci-card p-4">
              <PlotlyChart
                darkMode={darkMode}
                height={405}
                data={['Sub-G1', 'G1', 'S', 'G2/M', 'Polyploid'].map((phase) => {
                  const idxs = pts.cell_cycle
                    .map((c: string, i: number) => (c === phase ? i : -1))
                    .filter((i: number) => i >= 0);
                  return {
                    x: idxs.map((i: number) => pts.dna[i]),
                    y: idxs.map((i: number) => pts.edu[i]),
                    type: 'scattergl',
                    mode: 'markers',
                    name: phase,
                    marker: { size: 4, opacity: 0.6, color: CC_COLORS[phase] },
                  };
                })}
                layout={{
                  title: `Vehicle-Calibrated Cell-Cycle Map (2N Peak = ${results.cell_cycle.thresholds?.g1_2n_peak ?? '—'})`,
                  xaxis: { title: results.cell_cycle.dna_feature || 'DNA Integrated Intensity' },
                  yaxis: { title: results.cell_cycle.edu_feature || 'EdU Intensity' },
                }}
              />
            </div>
          </div>

          {/* Cell-Cycle Dose Shift + Bio-Replicate-Aware Population Pharmacology */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <div className="sci-card p-4">
              <PlotlyChart
                darkMode={darkMode}
                height={360}
                data={['Sub-G1', 'G1', 'S', 'G2/M'].map((phase) => {
                  const key =
                    phase === 'Sub-G1'
                      ? 'pct_sub_g1'
                      : phase === 'G1'
                        ? 'pct_g1'
                        : phase === 'S'
                          ? 'pct_s'
                          : 'pct_g2m';
                  return {
                    x: ccConds.map((c) => `${c.compound} (${c.concentration} uM)`),
                    y: ccConds.map((c) => c[key]),
                    type: 'bar',
                    name: phase,
                    marker: { color: CC_COLORS[phase] },
                  };
                })}
                layout={{
                  barmode: 'stack',
                  title: 'Drug-Induced Cell-Cycle Subpopulation Shifts Across Dose',
                  yaxis: { title: 'Cell Population (%)', range: [0, 100] },
                }}
              />
            </div>

            {popCurve && (
              <div className="sci-card p-4 space-y-1">
                <div className="text-[11px] text-tealbrand-700 dark:text-tealbrand-200 font-medium">
                  {results.population_pharmacology.statistical_unit_note}
                </div>
                <PlotlyChart
                  darkMode={darkMode}
                  height={340}
                  data={[
                    {
                      x: popCurve.prediction_grid.map((g: any) => g.concentration_display),
                      y: popCurve.prediction_grid.map((g: any) => g.predicted),
                      type: 'scatter',
                      mode: 'lines',
                      name: `4PL Fit (${popCurve.potency_label} = ${popCurve.relative_potency_display})`,
                      line: { color: '#BE123C', width: 2.5 },
                    },
                    {
                      x: popCurve.replicate_summaries.map((s: any) => s.concentration_display),
                      y: popCurve.replicate_summaries.map((s: any) => s.mean),
                      error_y: {
                        type: 'data',
                        array: popCurve.replicate_summaries.map((s: any) => s.sd || 0),
                        visible: true,
                      },
                      type: 'scatter',
                      mode: 'markers',
                      name: 'Well Means ± SD (Bio Reps)',
                      marker: { color: '#0F4C5C', size: 8 },
                    },
                  ]}
                  layout={{
                    title: `Population Pharmacology (${results.population_pharmacology.target_endpoint})`,
                    xaxis: { title: 'Concentration (uM)', type: 'log' },
                    yaxis: { title: results.population_pharmacology.target_endpoint },
                  }}
                />
              </div>
            )}
          </div>
        </>
      )}
    </div>
  );
};

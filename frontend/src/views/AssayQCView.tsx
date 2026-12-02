import React, { useEffect, useState } from 'react';
import { Play, ShieldCheck } from 'lucide-react';
import { api } from '../api/client';
import { PlotlyChart } from '../components/PlotlyChart';
import type { Dataset } from '../types/oncolab';

export const AssayQCView: React.FC<{ darkMode: boolean; onRefreshWorkspace: () => void }> = ({
  darkMode,
  onRefreshWorkspace,
}) => {
  const [datasets, setDatasets] = useState<Dataset[]>([]);
  const [selectedDatasetId, setSelectedDatasetId] = useState('');
  const [qc, setQc] = useState<any | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');

  useEffect(() => {
    api.listDatasets().then((r) => {
      setDatasets(r.datasets);
      const preferred = r.datasets.find((d) => d.dataset_type === 'merged') || r.datasets[0];
      if (preferred) setSelectedDatasetId(preferred.id);
    });
  }, []);

  const runQc = async (dsId = selectedDatasetId) => {
    if (!dsId) return;
    setBusy(true);
    setErr('');
    try {
      const res = await api.assayQcAnalyze(dsId, true);
      setQc(res);
    } catch (e: any) {
      setErr(e.message);
    } finally {
      setBusy(false);
    }
  };

  const handleLoadDemoAndQc = async () => {
    setBusy(true);
    setErr('');
    try {
      const ex = await api.loadExample();
      onRefreshWorkspace();
      const dRes = await api.listDatasets();
      setDatasets(dRes.datasets);
      setSelectedDatasetId(ex.merged_dataset.id);
      const res = await api.assayQcAnalyze(ex.merged_dataset.id, true);
      setQc(res);
    } catch (e: any) {
      setErr(e.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-4 max-w-7xl mx-auto">
      <div className="sci-card p-5 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h1 className="text-lg font-bold text-navybrand-800 dark:text-white flex items-center gap-2">
              <ShieldCheck className="w-5 h-5 text-tealbrand-600" />
              Cross-Plate Longitudinal Assay Quality Control
            </h1>
            <p className="text-xs text-slate-500">
              Shewhart control charts (Z&apos;, SSMD, Vehicle Drift), batch Kruskal-Wallis variability, and composite spatial artifact heatmaps across plates.
            </p>
          </div>
          <button
            type="button"
            onClick={handleLoadDemoAndQc}
            disabled={busy}
            className="sci-btn-primary !text-xs"
            data-testid="qc-load-demo-btn"
          >
            <Play className="w-3.5 h-3.5" /> Analyze Synthetic 6-Plate Oncology Panel
          </button>
        </div>

        <div className="flex flex-wrap items-end gap-3 text-xs">
          <div className="flex-1 min-w-[240px]">
            <label className="block text-slate-500 mb-1">Multi-Plate Dataset</label>
            <select
              className="sci-input"
              value={selectedDatasetId}
              onChange={(e) => setSelectedDatasetId(e.target.value)}
            >
              <option value="">Select dataset...</option>
              {datasets.map((d) => (
                <option key={d.id} value={d.id}>
                  [{d.dataset_type}] {d.name} ({d.row_count} rows)
                </option>
              ))}
            </select>
          </div>
          <button
            type="button"
            onClick={() => runQc()}
            disabled={!selectedDatasetId || busy}
            className="sci-btn-secondary !text-xs"
          >
            Run Cross-Plate QC
          </button>
        </div>
        {err && <div className="p-3 rounded-lg bg-rose-50 text-rose-800 text-xs">{err}</div>}
      </div>

      {qc && (
        <>
          <div className="grid grid-cols-2 sm:grid-cols-5 gap-3 text-xs">
            <div className="sci-card p-3.5">
              <div className="text-slate-500">Total Plates</div>
              <div className="text-xl font-bold">{qc.historical_summary.total_plates}</div>
            </div>
            <div className="sci-card p-3.5">
              <div className="text-slate-500">Pass Rate</div>
              <div className="text-xl font-bold text-emerald-700">
                {qc.historical_summary.pass_rate_pct}%
              </div>
            </div>
            <div className="sci-card p-3.5">
              <div className="text-slate-500">Median Z&apos;</div>
              <div className="text-xl font-bold font-mono">
                {qc.historical_summary.median_z_prime ?? '—'}
              </div>
            </div>
            <div className="sci-card p-3.5">
              <div className="text-slate-500">Median SSMD</div>
              <div className="text-xl font-bold font-mono">
                {qc.historical_summary.median_ssmd ?? '—'}
              </div>
            </div>
            <div className="sci-card p-3.5">
              <div className="text-slate-500">Edge-Effect Plates</div>
              <div className="text-xl font-bold">{qc.historical_summary.edge_effect_plate_count}</div>
            </div>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <div className="sci-card p-4">
              <PlotlyChart
                darkMode={darkMode}
                height={360}
                data={[
                  {
                    x: qc.control_charts.plate_ids,
                    y: qc.control_charts.z_prime,
                    type: 'scatter',
                    mode: 'lines+markers',
                    name: "Z'",
                    line: { color: '#0F4C5C', width: 2.5 },
                  },
                  {
                    x: qc.control_charts.plate_ids,
                    y: qc.control_charts.robust_z_prime,
                    type: 'scatter',
                    mode: 'lines+markers',
                    name: "Robust Z'",
                    line: { color: '#1D4ED8', dash: 'dot' },
                  },
                ]}
                layout={{
                  title: "Longitudinal Z' Control Chart (Threshold >= 0.5)",
                  xaxis: { title: 'Plate Sequence' },
                  yaxis: { title: "Z-Prime Factor", range: [0, 1.05] },
                  shapes: [
                    { type: 'line', xref: 'paper', x0: 0, x1: 1, y0: 0.5, y1: 0.5, line: { color: '#BE123C', dash: 'dash' } },
                  ],
                }}
              />
            </div>

            <div className="sci-card p-4">
              <PlotlyChart
                darkMode={darkMode}
                height={360}
                data={[
                  {
                    z: qc.composite_spatial_heatmap.mean_z_matrix,
                    x: qc.composite_spatial_heatmap.col_labels,
                    y: qc.composite_spatial_heatmap.row_labels,
                    type: 'heatmap',
                    colorscale: 'RdBu',
                    reversescale: true,
                    zmid: 0,
                  },
                ]}
                layout={{
                  title: 'Composite Spatial Artifact Heatmap (Mean Plate Z-Score Across All Plates)',
                  xaxis: { title: 'Column', side: 'top' },
                  yaxis: { title: 'Row', autorange: 'reversed' },
                }}
              />
            </div>
          </div>

          <div className="sci-card p-4 text-xs space-y-2">
            <div className="font-bold text-navybrand-800 dark:text-white">
              Batch Variability (Kruskal-Wallis p = {qc.batch_variability.kruskal_p_value ?? 'N/A'})
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
              {qc.batch_variability.batches.map((b: any) => (
                <div key={b.batch} className="p-2.5 rounded bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800">
                  <div className="font-semibold">{b.batch}</div>
                  <div className="font-mono text-slate-500">
                    Mean Veh: {b.mean} ± {b.sd} (CV {b.cv_pct ?? '—'}%, n={b.n_vehicle_wells})
                  </div>
                </div>
              ))}
            </div>
          </div>
        </>
      )}
    </div>
  );
};

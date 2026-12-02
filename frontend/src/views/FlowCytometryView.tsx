import React, { useState } from 'react';
import { BarChart3, Play, Upload } from 'lucide-react';
import { api } from '../api/client';
import { PlotlyChart } from '../components/PlotlyChart';

interface FlowCytometryViewProps {
  darkMode: boolean;
  onRefreshWorkspace: () => void;
}

export const FlowCytometryView: React.FC<FlowCytometryViewProps> = ({ darkMode, onRefreshWorkspace }) => {
  const [applyComp, setApplyComp] = useState(true);
  const [cofactor, setCofactor] = useState(150);
  const [data, setData] = useState<any | null>(null);
  const [fcsUpload, setFcsUpload] = useState<any | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const runSynthetic = async () => {
    setLoading(true);
    setError('');
    try {
      const res = await api.flowRunSynthetic({
        config: { apply_compensation: applyComp, cofactor },
      });
      setData(res.results);
      onRefreshWorkspace();
    } catch (err: any) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  const handleUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setLoading(true);
    setError('');
    try {
      const res = await api.flowUploadFcs(file, { apply_compensation: applyComp, cofactor });
      setFcsUpload(res);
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
            <BarChart3 className="w-4 h-4" />
            <span>Phase 9 · Flow Cytometry Analyzer</span>
          </div>
          <h1 className="text-xl font-bold text-navybrand-800 dark:text-white mt-0.5">
            FCS 2.0/3.0/3.1 Ingestion, Spillover Compensation, Biexponential Gating &amp; Apoptosis EC50
          </h1>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <label className="sci-btn-secondary cursor-pointer">
            <Upload className="w-4 h-4" />
            Upload .FCS File
            <input type="file" accept=".fcs" className="hidden" onChange={handleUpload} />
          </label>
          <button type="button" onClick={runSynthetic} disabled={loading} className="sci-btn-primary" data-testid="flow-run-btn">
            <Play className="w-4 h-4" />
            {loading ? 'Analyzing FCS Events...' : 'Run Annexin V / PI Apoptosis Panel'}
          </button>
        </div>
      </div>

      <div className="sci-card p-4 flex flex-wrap items-center gap-6 text-xs">
        <label className="inline-flex items-center gap-2 cursor-pointer">
          <input type="checkbox" checked={applyComp} onChange={(e) => setApplyComp(e.target.checked)} className="rounded text-tealbrand-600" />
          <span className="font-semibold">Apply Linear Spillover Matrix Compensation ($SPILLOVER)</span>
        </label>
        <label className="inline-flex items-center gap-2">
          <span className="font-semibold">arcsinh Cofactor:</span>
          <input type="number" min="10" max="5000" value={cofactor} onChange={(e) => setCofactor(Number(e.target.value) || 150)} className="sci-input w-24" />
        </label>
      </div>

      {error && (
        <div className="p-3 rounded-lg bg-rose-50 dark:bg-rose-950/40 border border-rose-200 dark:border-rose-800 text-xs text-rose-700 dark:text-rose-200">
          {error}
        </div>
      )}

      {fcsUpload && (
        <div className="sci-card p-4 text-xs space-y-2">
          <div className="font-bold text-navybrand-800 dark:text-white">
            Uploaded FCS ({fcsUpload.fcs_version}): {fcsUpload.filename}
          </div>
          <div>
            Events: {fcsUpload.analysis.n_total_events} · Singlets: {fcsUpload.analysis.n_singlets} ({fcsUpload.analysis.singlet_pct}%) ·
            Apoptotic: <strong>{fcsUpload.analysis.quadrants_pct.total_apoptotic}%</strong>
          </div>
        </div>
      )}

      {data && (
        <div className="space-y-4" data-testid="flow-results">
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
            <div className="sci-card p-4">
              <div className="text-slate-500">4PL Apoptosis EC50</div>
              <div className="text-xl font-bold text-tealbrand-700 dark:text-tealbrand-200 mt-1">
                {data.apoptosis_ec50_display}
              </div>
            </div>
            <div className="sci-card p-4">
              <div className="text-slate-500">Vehicle Live (Q4)</div>
              <div className="text-xl font-bold text-navybrand-800 dark:text-white mt-1">
                {data.dose_summary[0]?.live_pct}%
              </div>
            </div>
            <div className="sci-card p-4">
              <div className="text-slate-500">Top-Dose Total Apoptotic</div>
              <div className="text-xl font-bold text-rose-700 dark:text-rose-300 mt-1">
                {data.dose_summary[data.dose_summary.length - 1]?.total_apoptotic_pct}%
              </div>
            </div>
            <div className="sci-card p-4">
              <div className="text-slate-500">Spillover Compensation</div>
              <div className="text-xl font-bold text-navybrand-800 dark:text-white mt-1">
                {data.config.apply_compensation ? 'Active' : 'Raw'}
              </div>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            {data.scatter_previews.map((sp: any) => (
              <div key={sp.label} className="sci-card p-4">
                <div className="text-xs font-bold text-navybrand-800 dark:text-white mb-1">{sp.label}</div>
                <div className="text-[11px] text-slate-500 mb-2">
                  Live {sp.quadrants_pct.Q4_live}% · Early {sp.quadrants_pct.Q3_early_apoptotic}% · Late {sp.quadrants_pct.Q2_late_apoptotic}%
                </div>
                <PlotlyChart
                  darkMode={darkMode}
                  height={240}
                  data={[
                    {
                      x: sp.scatter.x_arcsinh,
                      y: sp.scatter.y_arcsinh,
                      type: 'scattergl',
                      mode: 'markers',
                      marker: { size: 3, color: '#0F766E', opacity: 0.45 },
                    },
                  ]}
                  layout={{
                    xaxis: { title: `${sp.scatter.x_channel} (arcsinh)` },
                    yaxis: { title: `${sp.scatter.y_channel} (arcsinh)` },
                    shapes: [
                      { type: 'line', x0: 2.0, x1: 2.0, y0: -1, y1: 7, line: { color: '#DC2626', dash: 'dot' } },
                      { type: 'line', x0: -1, x1: 7, y0: 2.0, y1: 2.0, line: { color: '#DC2626', dash: 'dot' } },
                    ],
                    margin: { t: 10, r: 10, b: 40, l: 45 },
                  }}
                />
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
};

import React, { useState } from 'react';
import { FlaskConical, Play, Upload } from 'lucide-react';
import { api } from '../api/client';
import { PlotlyChart } from '../components/PlotlyChart';

interface WesternBlotViewProps {
  darkMode: boolean;
  onRefreshWorkspace: () => void;
}

export const WesternBlotView: React.FC<WesternBlotViewProps> = ({ darkMode, onRefreshWorkspace }) => {
  const [data, setData] = useState<any | null>(null);
  const [uploadRes, setUploadRes] = useState<any | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const runSynthetic = async () => {
    setLoading(true);
    setError('');
    try {
      const res = await api.westernRunSynthetic({});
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
      const res = await api.westernUploadBlot(file, 8);
      setUploadRes(res);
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
            <FlaskConical className="w-4 h-4" />
            <span>Phase 9 · Western Blot Analyzer</span>
          </div>
          <h1 className="text-xl font-bold text-navybrand-800 dark:text-white mt-0.5">
            Lane/Band Densitometry, Loading-Control Normalization &amp; PROTAC DC50 / Dmax Curves
          </h1>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <label className="sci-btn-secondary cursor-pointer">
            <Upload className="w-4 h-4" />
            Quantify Blot Image
            <input type="file" accept=".tif,.tiff,.png,.jpg,.jpeg" className="hidden" onChange={handleUpload} />
          </label>
          <button type="button" onClick={runSynthetic} disabled={loading} className="sci-btn-primary" data-testid="western-run-btn">
            <Play className="w-4 h-4" />
            {loading ? 'Quantifying Blot...' : 'Run Synthetic PROTAC DC50 Study'}
          </button>
        </div>
      </div>

      {error && (
        <div className="p-3 rounded-lg bg-rose-50 dark:bg-rose-950/40 border border-rose-200 dark:border-rose-800 text-xs text-rose-700 dark:text-rose-200">
          {error}
        </div>
      )}

      {uploadRes && (
        <div className="sci-card p-4 space-y-2 text-xs">
          <div className="font-bold">Uploaded Blot: {uploadRes.filename}</div>
          <div>
            Observed Dmax: <strong>{uploadRes.densitometry.dmax_observed_pct}%</strong> · Loading CV:{' '}
            {uploadRes.densitometry.loading_control_cv_pct}% · Saturated Pixels: {uploadRes.densitometry.saturated_pixels}
          </div>
          {uploadRes.densitometry.overlay_png && (
            <img src={uploadRes.densitometry.overlay_png} alt="Uploaded blot overlay" className="max-w-xl rounded border" />
          )}
        </div>
      )}

      {data && (
        <div className="space-y-4" data-testid="western-results">
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
            <div className="sci-card p-4">
              <div className="text-slate-500">4PL Degradation DC50</div>
              <div className="text-xl font-bold text-tealbrand-700 dark:text-tealbrand-200 mt-1">
                {data.dc50_display}
              </div>
            </div>
            <div className="sci-card p-4">
              <div className="text-slate-500">Observed Dmax</div>
              <div className="text-xl font-bold text-navybrand-800 dark:text-white mt-1">
                {data.dmax_observed_pct}%
              </div>
            </div>
            <div className="sci-card p-4">
              <div className="text-slate-500">Loading Control %CV</div>
              <div className="text-xl font-bold text-emerald-700 dark:text-emerald-300 mt-1">
                {data.loading_control_cv_pct}%
              </div>
            </div>
            <div className="sci-card p-4">
              <div className="text-slate-500">Saturated Pixels Audit</div>
              <div className="text-xl font-bold text-navybrand-800 dark:text-white mt-1">
                {data.saturated_pixels}
              </div>
            </div>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <div className="sci-card p-4 space-y-2">
              <h3 className="text-sm font-bold text-navybrand-800 dark:text-white">
                Annotated Lane &amp; Band Densitometry Overlay (Rep 1)
              </h3>
              {data.overlay_png && (
                <img src={data.overlay_png} alt="Western blot lane overlay" className="w-full rounded-lg border border-slate-200 dark:border-slate-700" />
              )}
            </div>

            <div className="sci-card p-4">
              <h3 className="text-sm font-bold text-navybrand-800 dark:text-white mb-2">
                PROTAC Target Remaining (%) vs Concentration
              </h3>
              <PlotlyChart
                darkMode={darkMode}
                height={280}
                data={[
                  {
                    x: data.dose_summary.filter((d: any) => d.concentration > 0).map((d: any) => d.concentration),
                    y: data.dose_summary.filter((d: any) => d.concentration > 0).map((d: any) => d.remaining_pct),
                    type: 'scatter',
                    mode: 'lines+markers',
                    name: 'Remaining BRD4 (%)',
                    line: { color: '#0F766E', width: 2.5 },
                  },
                ]}
                layout={{
                  xaxis: { type: 'log', title: `${data.config.compound_name} (µM)` },
                  yaxis: { title: '% Remaining Target (Normalized to β-Actin)' },
                  margin: { t: 15, r: 20, b: 45, l: 55 },
                }}
              />
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

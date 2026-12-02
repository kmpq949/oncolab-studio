import React, { useState } from 'react';
import { Clock, Play, Upload } from 'lucide-react';
import { api } from '../api/client';
import { PlotlyChart } from '../components/PlotlyChart';

interface TimeCourseViewProps {
  darkMode: boolean;
  onRefreshWorkspace: () => void;
}

export const TimeCourseView: React.FC<TimeCourseViewProps> = ({ darkMode, onRefreshWorkspace }) => {
  const [data, setData] = useState<any | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const runSynthetic = async () => {
    setLoading(true);
    setError('');
    try {
      const res = await api.timeCourseRunSynthetic({});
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
      const res = await api.timeCourseUploadCsv(file);
      setData(res.results);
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
            <Clock className="w-4 h-4" />
            <span>Phase 9 · Time-Course Analyzer</span>
          </div>
          <h1 className="text-xl font-bold text-navybrand-800 dark:text-white mt-0.5">
            Live-Cell Kinetic Proliferation, Verhulst Logistic Growth, Doubling Time &amp; Kinetic GR(t)
          </h1>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <label className="sci-btn-secondary cursor-pointer">
            <Upload className="w-4 h-4" />
            Import Kinetic CSV
            <input type="file" accept=".csv" className="hidden" onChange={handleUpload} />
          </label>
          <button type="button" onClick={runSynthetic} disabled={loading} className="sci-btn-primary" data-testid="timecourse-run-btn">
            <Play className="w-4 h-4" />
            {loading ? 'Modeling Kinetics...' : 'Run 96h Incucyte Kinetic Study'}
          </button>
        </div>
      </div>

      {error && (
        <div className="p-3 rounded-lg bg-rose-50 dark:bg-rose-950/40 border border-rose-200 dark:border-rose-800 text-xs text-rose-700 dark:text-rose-200">
          {error}
        </div>
      )}

      {data && (
        <div className="space-y-4" data-testid="timecourse-results">
          <div className="grid grid-cols-2 sm:grid-cols-3 gap-3 text-xs">
            <div className="sci-card p-4">
              <div className="text-slate-500">Vehicle Doubling Time (Td)</div>
              <div className="text-xl font-bold text-tealbrand-700 dark:text-tealbrand-200 mt-1">
                {data.vehicle_summary.doubling_time_h} h
              </div>
              <div className="text-[11px] text-slate-500">k = {data.vehicle_summary.growth_rate_k_per_h} h⁻¹</div>
            </div>
            <div className="sci-card p-4">
              <div className="text-slate-500">Kinetic Series Modeled</div>
              <div className="text-xl font-bold text-navybrand-800 dark:text-white mt-1">{data.series.length}</div>
            </div>
            <div className="sci-card p-4">
              <div className="text-slate-500">Kinetic AUC IC50 Hits</div>
              <div className="text-xl font-bold text-navybrand-800 dark:text-white mt-1">
                {data.kinetic_pharmacology.map((r: any) => `${r.compound}: ${r.relative_potency_display}`).join(' · ') || '—'}
              </div>
            </div>
          </div>

          <div className="sci-card p-4">
            <h3 className="text-sm font-bold text-navybrand-800 dark:text-white mb-2">
              96-Hour Live-Cell Confluence Trajectories (Cytotoxic ATRi vs Cytostatic CDK4/6i)
            </h3>
            <PlotlyChart
              darkMode={darkMode}
              height={340}
              data={data.series.slice(0, 10).map((s: any) => ({
                x: s.time_h,
                y: s.mean_value,
                type: 'scatter',
                mode: 'lines+markers',
                name: `${s.compound} ${s.concentration} µM (${s.phenotype})`,
              }))}
              layout={{
                xaxis: { title: 'Time (Hours)' },
                yaxis: { title: 'Confluence (%)' },
                margin: { t: 20, r: 20, b: 45, l: 55 },
              }}
            />
          </div>

          <div className="sci-card p-4 overflow-x-auto">
            <table className="w-full text-xs text-left border-collapse">
              <thead>
                <tr className="border-b border-slate-200 dark:border-slate-800 text-slate-500">
                  <th className="py-2 pr-2">Compound</th>
                  <th className="py-2 pr-2">Conc (µM)</th>
                  <th className="py-2 pr-2">k (h⁻¹)</th>
                  <th className="py-2 pr-2">Td (h)</th>
                  <th className="py-2 pr-2">Kinetic GR</th>
                  <th className="py-2 pr-2">AUC</th>
                  <th className="py-2">Phenotype</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {data.series.map((s: any) => (
                  <tr key={s.series_id}>
                    <td className="py-1.5 font-semibold">{s.compound}</td>
                    <td className="py-1.5 font-mono">{s.concentration}</td>
                    <td className="py-1.5 font-mono">{s.growth_rate_k_per_h}</td>
                    <td className="py-1.5">{s.doubling_time_h ?? '—'}</td>
                    <td className="py-1.5 font-mono">{s.kinetic_gr ?? '—'}</td>
                    <td className="py-1.5 font-mono">{s.kinetic_auc}</td>
                    <td className="py-1.5 uppercase text-[11px] font-semibold">{s.phenotype}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
};

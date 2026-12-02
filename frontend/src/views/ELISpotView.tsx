import React, { useState } from 'react';
import { Activity, Play, Upload } from 'lucide-react';
import { api } from '../api/client';
import { PlotlyChart } from '../components/PlotlyChart';

interface ELISpotViewProps {
  darkMode: boolean;
  onRefreshWorkspace: () => void;
}

export const ELISpotView: React.FC<ELISpotViewProps> = ({ darkMode, onRefreshWorkspace }) => {
  const [stain, setStain] = useState<'BCIP_NBT' | 'AEC' | 'TMB' | 'Grayscale'>('BCIP_NBT');
  const [odThreshold, setOdThreshold] = useState(0.14);
  const [cellsPlated, setCellsPlated] = useState(250000);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [plateData, setPlateData] = useState<any | null>(null);
  const [uploadWell, setUploadWell] = useState<any | null>(null);

  const runSynthetic = async () => {
    setLoading(true);
    setError('');
    try {
      const res = await api.elispotRunSynthetic({
        config: {
          stain,
          od_threshold: odThreshold,
          cells_plated_per_well: cellsPlated,
        },
      });
      setPlateData(res.results);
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
      const res = await api.elispotAnalyzeUpload(file, {
        stain,
        od_threshold: odThreshold,
        cells_plated_per_well: cellsPlated,
      });
      setUploadWell(res);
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
            <Activity className="w-4 h-4" />
            <span>Phase 6B · ELISpot Analyzer (SpotSight EVOS M7000 Compatible)</span>
          </div>
          <h1 className="text-xl font-bold text-navybrand-800 dark:text-white mt-0.5">
            Automated Circular Well ROI, Beer-Lambert OD Spots &amp; Donor-Matched SFU/10⁶
          </h1>
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-1">
            EVOS M7000 filename-to-well mapping, BCIP/NBT &amp; AEC colorimetric optical density, watershed
            spot splitting, dust-fiber circularity rejection, audited manual overrides, Net SFU/10⁶, SI, and plate Z&apos;.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <label className="sci-btn-secondary cursor-pointer">
            <Upload className="w-4 h-4" />
            Analyze Well Image
            <input type="file" accept=".tif,.tiff,.png,.jpg,.jpeg" className="hidden" onChange={handleUpload} />
          </label>
          <button
            type="button"
            onClick={runSynthetic}
            disabled={loading}
            className="sci-btn-primary"
            data-testid="elispot-run-btn"
          >
            <Play className="w-4 h-4" />
            {loading ? 'Analyzing 24-Well Plate...' : 'Run 24-Well PBMC IFN-γ Plate'}
          </button>
        </div>
      </div>

      {/* Controls */}
      <div className="sci-card p-4 grid grid-cols-1 sm:grid-cols-3 gap-4 text-xs">
        <label className="space-y-1">
          <span className="font-semibold text-slate-600 dark:text-slate-300">Chromogenic Stain Preset</span>
          <select value={stain} onChange={(e) => setStain(e.target.value as any)} className="sci-input w-full">
            <option value="BCIP_NBT">BCIP/NBT (Purple-Blue)</option>
            <option value="AEC">AEC (Red-Brown)</option>
            <option value="TMB">TMB (Blue-Cyan)</option>
            <option value="Grayscale">Grayscale Luminance</option>
          </select>
        </label>
        <label className="space-y-1">
          <span className="font-semibold text-slate-600 dark:text-slate-300">Optical Density Threshold</span>
          <input
            type="number"
            step="0.02"
            min="0.04"
            max="0.8"
            value={odThreshold}
            onChange={(e) => setOdThreshold(Number(e.target.value) || 0.14)}
            className="sci-input w-full"
          />
        </label>
        <label className="space-y-1">
          <span className="font-semibold text-slate-600 dark:text-slate-300">Cells Plated / Well</span>
          <input
            type="number"
            step="50000"
            min="10000"
            value={cellsPlated}
            onChange={(e) => setCellsPlated(Number(e.target.value) || 250000)}
            className="sci-input w-full"
          />
        </label>
      </div>

      {error && (
        <div className="p-3 rounded-lg bg-rose-50 dark:bg-rose-950/40 border border-rose-200 dark:border-rose-800 text-xs text-rose-700 dark:text-rose-200">
          {error}
        </div>
      )}

      {uploadWell && (
        <div className="sci-card p-5 space-y-2">
          <div className="text-sm font-bold text-navybrand-800 dark:text-white">
            Uploaded Well: {uploadWell.filename} (Parsed Well: {uploadWell.parsed_well || 'Unmapped'})
          </div>
          <div className="text-xs text-slate-600 dark:text-slate-300">
            SFU: <strong>{uploadWell.well_result.sfu_count}</strong> · SFU/10⁶:{' '}
            <strong>{uploadWell.well_result.sfu_per_million}</strong> · Rejected Fibers:{' '}
            {uploadWell.well_result.rejected_fiber_artifacts}
          </div>
          {uploadWell.well_result.overlay_png && (
            <img
              src={uploadWell.well_result.overlay_png}
              alt="ELISpot well overlay"
              className="max-h-72 rounded-lg border border-slate-200 dark:border-slate-700"
            />
          )}
        </div>
      )}

      {plateData && (
        <div className="space-y-5" data-testid="elispot-results">
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
            <div className="sci-card p-4">
              <div className="text-xs text-slate-500">Plate Z&apos;-Factor</div>
              <div className="text-xl font-bold text-emerald-700 dark:text-emerald-300 mt-1">
                {plateData.z_prime ?? 'N/A'}
              </div>
              <div className="text-[11px] text-slate-500">PHA Pos vs Unstimulated Neg</div>
            </div>
            {plateData.group_summary.slice(0, 3).map((g: any) => (
              <div key={g.condition} className="sci-card p-4">
                <div className="text-xs text-slate-500 truncate">{g.condition}</div>
                <div className="text-xl font-bold text-navybrand-800 dark:text-white mt-1">
                  {g.mean_net_sfu_per_million}
                </div>
                <div className="text-[11px] text-slate-500">
                  Net SFU/10⁶ · SI {g.mean_stimulation_index}×
                </div>
              </div>
            ))}
          </div>

          <div className="sci-card p-5 space-y-3">
            <h2 className="text-sm font-bold text-navybrand-800 dark:text-white">
              Representative Well Membrane ROI &amp; Spot Detection Overlays (Donor 01)
            </h2>
            <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
              {plateData.well_previews.map((wp: any) => (
                <div key={wp.well} className="rounded-lg border border-slate-200 dark:border-slate-800 overflow-hidden">
                  <img src={wp.overlay_png} alt={wp.well} className="w-full" />
                  <div className="p-2.5 text-xs bg-white dark:bg-slate-900">
                    <div className="font-semibold text-navybrand-800 dark:text-white">
                      {wp.well} · {wp.condition}
                    </div>
                    <div className="text-slate-500">
                      {wp.sfu_count} SFU ({wp.sfu_per_million}/10⁶)
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <div className="sci-card p-4">
              <h3 className="text-sm font-bold text-navybrand-800 dark:text-white mb-2">
                Donor-Matched Net SFU / 10⁶ PBMCs by Antigen Condition
              </h3>
              <PlotlyChart
                darkMode={darkMode}
                height={300}
                data={[
                  {
                    x: plateData.group_summary.map((g: any) => g.condition),
                    y: plateData.group_summary.map((g: any) => g.mean_net_sfu_per_million),
                    type: 'bar',
                    marker: { color: ['#94A3B8', '#0F766E', '#0284C7', '#1E3A8A'] },
                  },
                ]}
                layout={{
                  yaxis: { title: 'Mean Net SFU / 10⁶ Cells' },
                  margin: { t: 20, r: 20, b: 60, l: 60 },
                }}
              />
            </div>

            <div className="sci-card p-4 overflow-x-auto">
              <h3 className="text-sm font-bold text-navybrand-800 dark:text-white mb-2">
                Group Summary (3 Donors × 2 Replicates)
              </h3>
              <table className="w-full text-xs text-left border-collapse">
                <thead>
                  <tr className="border-b border-slate-200 dark:border-slate-800 text-slate-500">
                    <th className="py-2 pr-2">Condition</th>
                    <th className="py-2 pr-2">Mean SFU ± SD</th>
                    <th className="py-2 pr-2">Net SFU/10⁶</th>
                    <th className="py-2 pr-2">Mean SI</th>
                    <th className="py-2">Pos Wells</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                  {plateData.group_summary.map((g: any) => (
                    <tr key={g.condition}>
                      <td className="py-2 font-semibold">{g.condition}</td>
                      <td className="py-2">
                        {g.mean_sfu} ± {g.sd_sfu}
                      </td>
                      <td className="py-2 font-mono">{g.mean_net_sfu_per_million}</td>
                      <td className="py-2">{g.mean_stimulation_index}×</td>
                      <td className="py-2">
                        {g.positive_wells}/{g.n_wells}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

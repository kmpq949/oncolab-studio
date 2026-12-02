import React, { useState } from 'react';
import { Play, Scan, Upload } from 'lucide-react';
import { api } from '../api/client';
import { PlotlyChart } from '../components/PlotlyChart';

interface OrganoidViewProps {
  darkMode: boolean;
  onRefreshWorkspace: () => void;
}

export const OrganoidView: React.FC<OrganoidViewProps> = ({ darkMode, onRefreshWorkspace }) => {
  const [pixelSizeUm, setPixelSizeUm] = useState(2.0);
  const [minDiamUm, setMinDiamUm] = useState(35.0);
  const [thresholdScale, setThresholdScale] = useState(1.0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [studyData, setStudyData] = useState<any | null>(null);
  const [uploadResult, setUploadResult] = useState<any | null>(null);

  const runSynthetic = async () => {
    setLoading(true);
    setError('');
    try {
      const res = await api.organoidRunSynthetic({
        config: {
          pixel_size_um: pixelSizeUm,
          min_organoid_diameter_um: minDiamUm,
          threshold_scale: thresholdScale,
        },
      });
      setStudyData(res.results);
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
      const res = await api.organoidSegmentUpload(file, {
        pixel_size_um: pixelSizeUm,
        min_organoid_diameter_um: minDiamUm,
        threshold_scale: thresholdScale,
      });
      setUploadResult(res);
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
            <Scan className="w-4 h-4" />
            <span>Phase 5 · Organoid Intelligence</span>
          </div>
          <h1 className="text-xl font-bold text-navybrand-800 dark:text-white mt-0.5">
            3D Organoid Segmentation, Morphology &amp; CTG-3D Correlation
          </h1>
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-1">
            Watershed segmentation, calibrated diameter/volume, lumen detection, live/dead rim-vs-core ratio,
            fragmentation index, 4PL pharmacology, and paired CellTiter-Glo 3D luminescence correlation.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <label className="sci-btn-secondary cursor-pointer">
            <Upload className="w-4 h-4" />
            Segment TIFF/PNG
            <input type="file" accept=".tif,.tiff,.png,.jpg,.jpeg" className="hidden" onChange={handleUpload} />
          </label>
          <button
            type="button"
            onClick={runSynthetic}
            disabled={loading}
            className="sci-btn-primary"
            data-testid="organoid-run-btn"
          >
            <Play className="w-4 h-4" />
            {loading ? 'Segmenting Organoids...' : 'Run Synthetic PDO-CRC Study'}
          </button>
        </div>
      </div>

      {/* Parameters */}
      <div className="sci-card p-4 grid grid-cols-1 sm:grid-cols-3 gap-4 text-xs">
        <label className="space-y-1">
          <span className="font-semibold text-slate-600 dark:text-slate-300">Pixel Size (µm/px)</span>
          <input
            type="number"
            step="0.25"
            min="0.25"
            value={pixelSizeUm}
            onChange={(e) => setPixelSizeUm(Number(e.target.value) || 2.0)}
            className="sci-input w-full"
          />
        </label>
        <label className="space-y-1">
          <span className="font-semibold text-slate-600 dark:text-slate-300">Min Organoid Diameter (µm)</span>
          <input
            type="number"
            step="5"
            min="10"
            value={minDiamUm}
            onChange={(e) => setMinDiamUm(Number(e.target.value) || 35.0)}
            className="sci-input w-full"
          />
        </label>
        <label className="space-y-1">
          <span className="font-semibold text-slate-600 dark:text-slate-300">Otsu Threshold Scale</span>
          <input
            type="number"
            step="0.05"
            min="0.4"
            max="2.5"
            value={thresholdScale}
            onChange={(e) => setThresholdScale(Number(e.target.value) || 1.0)}
            className="sci-input w-full"
          />
        </label>
      </div>

      {error && (
        <div className="p-3 rounded-lg bg-rose-50 dark:bg-rose-950/40 border border-rose-200 dark:border-rose-800 text-xs text-rose-700 dark:text-rose-200">
          {error}
        </div>
      )}

      {uploadResult && (
        <div className="sci-card p-5 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-bold text-navybrand-800 dark:text-white">
              Uploaded Image Segmentation: {uploadResult.filename}
            </h2>
            <span className="text-xs font-mono text-slate-500">
              Count: {uploadResult.segmentation.organoid_count} · Mean Ø: {uploadResult.segmentation.mean_diameter_um} µm
            </span>
          </div>
          {uploadResult.segmentation.overlay_png && (
            <img
              src={uploadResult.segmentation.overlay_png}
              alt="Segmented organoid overlay"
              className="max-h-80 rounded-lg border border-slate-200 dark:border-slate-700"
            />
          )}
        </div>
      )}

      {studyData && (
        <div className="space-y-5" data-testid="organoid-results">
          {/* KPI Cards */}
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
            <div className="sci-card p-4">
              <div className="text-xs text-slate-500">Image Viability IC50</div>
              <div className="text-xl font-bold text-tealbrand-700 dark:text-tealbrand-200 mt-1">
                {studyData.pharmacology.image_viability_ic50}
              </div>
            </div>
            <div className="sci-card p-4">
              <div className="text-xs text-slate-500">Organoid Diameter IC50</div>
              <div className="text-xl font-bold text-navybrand-800 dark:text-white mt-1">
                {studyData.pharmacology.diameter_ic50}
              </div>
            </div>
            <div className="sci-card p-4">
              <div className="text-xs text-slate-500">Image vs CTG-3D Pearson r</div>
              <div className="text-xl font-bold text-emerald-700 dark:text-emerald-300 mt-1">
                r = {studyData.ctg3d_correlation.pearson_r}
              </div>
              <div className="text-[11px] text-slate-500">
                Spearman ρ = {studyData.ctg3d_correlation.spearman_rho} (n={studyData.ctg3d_correlation.n_wells})
              </div>
            </div>
            <div className="sci-card p-4">
              <div className="text-xs text-slate-500">Vehicle Lumen-Positive %</div>
              <div className="text-xl font-bold text-navybrand-800 dark:text-white mt-1">
                {studyData.dose_summary[0]?.lumen_positive_pct ?? 0}%
              </div>
              <div className="text-[11px] text-slate-500">
                Mean Ø {studyData.dose_summary[0]?.mean_diameter_um} µm
              </div>
            </div>
          </div>

          {/* Segmented Overlay Gallery */}
          <div className="sci-card p-5 space-y-3">
            <h2 className="text-sm font-bold text-navybrand-800 dark:text-white">
              Calibrated Organoid Segmentation Overlays (Scale Bar = 100 µm)
            </h2>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              {studyData.preview_panels.map((p: any) => (
                <div
                  key={p.label}
                  className="rounded-xl border border-slate-200 dark:border-slate-800 overflow-hidden bg-slate-950/5 dark:bg-slate-950"
                >
                  <img src={p.overlay_png} alt={p.label} className="w-full object-contain bg-black" />
                  <div className="p-3 text-xs space-y-0.5 bg-white dark:bg-slate-900">
                    <div className="font-semibold text-navybrand-800 dark:text-white">{p.label}</div>
                    <div className="text-slate-500">
                      Organoids: {p.organoid_count} · Ø {p.mean_diameter_um} µm · Lumen {p.lumen_positive_pct}%
                    </div>
                    <div className="text-slate-500">
                      Viability: {p.image_viability_pct}% · Frag Index: {p.fragmentation_index}
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </div>

          {/* Interactive Charts */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <div className="sci-card p-4">
              <h3 className="text-sm font-bold text-navybrand-800 dark:text-white mb-2">
                Organoid Diameter &amp; Fragmentation vs Dose
              </h3>
              <PlotlyChart
                darkMode={darkMode}
                height={300}
                data={[
                  {
                    x: studyData.dose_summary.map((d: any) => (d.concentration === 0 ? 0.005 : d.concentration)),
                    y: studyData.dose_summary.map((d: any) => d.mean_diameter_um),
                    type: 'scatter',
                    mode: 'lines+markers',
                    name: 'Mean Diameter (µm)',
                    line: { color: '#0F766E', width: 2.5 },
                  },
                  {
                    x: studyData.dose_summary.map((d: any) => (d.concentration === 0 ? 0.005 : d.concentration)),
                    y: studyData.dose_summary.map((d: any) => d.fragmentation_index * 100),
                    type: 'scatter',
                    mode: 'lines+markers',
                    name: 'Fragmentation (%)',
                    yaxis: 'y2',
                    line: { color: '#DC2626', width: 2, dash: 'dash' },
                  },
                ]}
                layout={{
                  xaxis: { type: 'log', title: 'ONC-101 Concentration (µM)' },
                  yaxis: { title: 'Diameter (µm)' },
                  yaxis2: { title: 'Fragmentation (%)', overlaying: 'y', side: 'right' },
                  margin: { t: 20, r: 50, b: 45, l: 55 },
                }}
              />
            </div>

            <div className="sci-card p-4">
              <h3 className="text-sm font-bold text-navybrand-800 dark:text-white mb-2">
                Image Live/Dead Viability vs CellTiter-Glo 3D Correlation
              </h3>
              <PlotlyChart
                darkMode={darkMode}
                height={300}
                data={[
                  {
                    x: studyData.well_records.map((w: any) => w.ctg3d_viability_pct),
                    y: studyData.well_records.map((w: any) => w.image_viability_pct),
                    text: studyData.well_records.map((w: any) => `${w.plate_id} ${w.well} (${w.concentration} µM)`),
                    type: 'scatter',
                    mode: 'markers',
                    marker: { color: '#1E3A8A', size: 9, opacity: 0.85 },
                    name: 'Organoid Wells',
                  },
                ]}
                layout={{
                  xaxis: { title: 'CellTiter-Glo 3D Viability (%)' },
                  yaxis: { title: 'Image Live/Dead Viability (%)' },
                  margin: { t: 20, r: 20, b: 45, l: 55 },
                }}
              />
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

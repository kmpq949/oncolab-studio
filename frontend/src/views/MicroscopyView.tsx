import React, { useState } from 'react';
import { Microscope, Play, Upload } from 'lucide-react';
import { api } from '../api/client';

interface MicroscopyViewProps {
  onRefreshWorkspace: () => void;
}

export const MicroscopyView: React.FC<MicroscopyViewProps> = ({ onRefreshWorkspace }) => {
  const [applyDeconv, setApplyDeconv] = useState(false);
  const [zProj, setZProj] = useState<'max' | 'mean' | 'middle'>('max');
  const [threshMult, setThreshMult] = useState(1.0);
  const [excludedIds, setExcludedIds] = useState<number[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [result, setResult] = useState<any | null>(null);

  const runSynthetic = async (overrideExcluded?: number[]) => {
    setLoading(true);
    setError('');
    const excl = overrideExcluded ?? excludedIds;
    try {
      const res = await api.microscopyRunSynthetic({
        config: {
          apply_deconvolution: applyDeconv,
          z_projection: zProj,
          threshold_multiplier: threshMult,
          excluded_cell_ids: excl,
        },
      });
      setResult(res.results);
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
      const res = await api.microscopyAnalyzeUpload(file, {
        apply_deconvolution: applyDeconv,
        z_projection: zProj,
        threshold_multiplier: threshMult,
        excluded_cell_ids: excludedIds,
      });
      setResult(res.results);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  const toggleExcludeCell = (cellId: number) => {
    const next = excludedIds.includes(cellId)
      ? excludedIds.filter((id) => id !== cellId)
      : [...excludedIds, cellId];
    setExcludedIds(next);
    void runSynthetic(next);
  };

  return (
    <div className="space-y-5 max-w-7xl mx-auto">
      <div className="sci-card p-5 flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-tealbrand-600 dark:text-tealbrand-200">
            <Microscope className="w-4 h-4" />
            <span>Phase 6A · Microscopy Image Analysis</span>
          </div>
          <h1 className="text-xl font-bold text-navybrand-800 dark:text-white mt-0.5">
            5D Multichannel Z-Stack, Deconvolution, γH2AX Foci &amp; ADC Internalization
          </h1>
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-1">
            Canonical 5D (T, C, Z, Y, X) TIFF/OME-TIFF reader (defusedxml metadata), physics-calibrated
            Richardson-Lucy deconvolution, raw-pixel intensity &amp; Pearson/Manders colocalization integrity,
            and audited manual cell exclusions.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <label className="sci-btn-secondary cursor-pointer">
            <Upload className="w-4 h-4" />
            Upload TIFF / OME-TIFF
            <input type="file" accept=".tif,.tiff" className="hidden" onChange={handleUpload} />
          </label>
          <button
            type="button"
            onClick={() => runSynthetic()}
            disabled={loading}
            className="sci-btn-primary"
            data-testid="microscopy-run-btn"
          >
            <Play className="w-4 h-4" />
            {loading ? 'Analyzing 5D Z-Stack...' : 'Run Synthetic 5D Z-Stack'}
          </button>
        </div>
      </div>

      {/* Controls */}
      <div className="sci-card p-4 grid grid-cols-1 sm:grid-cols-4 gap-4 text-xs items-end">
        <label className="space-y-1">
          <span className="font-semibold text-slate-600 dark:text-slate-300">Z-Projection</span>
          <select
            value={zProj}
            onChange={(e) => setZProj(e.target.value as any)}
            className="sci-input w-full"
          >
            <option value="max">Maximum Intensity Projection (MIP)</option>
            <option value="mean">Mean Intensity Projection</option>
            <option value="middle">Middle Optical Slice</option>
          </select>
        </label>
        <label className="space-y-1">
          <span className="font-semibold text-slate-600 dark:text-slate-300">Nuclear Threshold Scale</span>
          <input
            type="number"
            step="0.1"
            min="0.4"
            max="2.2"
            value={threshMult}
            onChange={(e) => setThreshMult(Number(e.target.value) || 1.0)}
            className="sci-input w-full"
          />
        </label>
        <label className="flex items-center gap-2 py-2 cursor-pointer">
          <input
            type="checkbox"
            checked={applyDeconv}
            onChange={(e) => setApplyDeconv(e.target.checked)}
            className="rounded border-slate-300 text-tealbrand-600"
          />
          <span className="font-semibold text-slate-700 dark:text-slate-200">
            Physics Richardson-Lucy Deconvolution
          </span>
        </label>
        <div className="text-right text-slate-500">
          Excluded Cells: <strong className="font-mono">{excludedIds.length}</strong>
          {excludedIds.length > 0 && (
            <button
              type="button"
              onClick={() => {
                setExcludedIds([]);
                void runSynthetic([]);
              }}
              className="ml-2 text-tealbrand-600 underline"
            >
              Reset
            </button>
          )}
        </div>
      </div>

      {error && (
        <div className="p-3 rounded-lg bg-rose-50 dark:bg-rose-950/40 border border-rose-200 dark:border-rose-800 text-xs text-rose-700 dark:text-rose-200">
          {error}
        </div>
      )}

      {result && (
        <div className="space-y-5" data-testid="microscopy-results">
          <div className="p-3 rounded-lg bg-emerald-50 dark:bg-emerald-950/30 border border-emerald-200 dark:border-emerald-800 text-xs text-emerald-800 dark:text-emerald-200">
            <strong>Measurement Integrity:</strong> {result.measurement_integrity_note} · Canonical 5D Shape:{' '}
            <code className="font-mono">({result.canonical_shape_tczyx.join(', ')})</code> · NA{' '}
            {result.optical_metadata.numerical_aperture}, dx {result.optical_metadata.pixel_size_um} µm/px.
          </div>

          <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
            <div className="sci-card p-4">
              <div className="text-xs text-slate-500">Segmented Nuclei</div>
              <div className="text-xl font-bold text-navybrand-800 dark:text-white mt-1">
                {result.summary.n_nuclei_segmented}
              </div>
              <div className="text-[11px] text-slate-500">User excluded: {result.summary.n_excluded_by_user}</div>
            </div>
            <div className="sci-card p-4">
              <div className="text-xs text-slate-500">Mean γH2AX Foci / Nucleus</div>
              <div className="text-xl font-bold text-tealbrand-700 dark:text-tealbrand-200 mt-1">
                {result.summary.mean_foci_per_nucleus}
              </div>
              <div className="text-[11px] text-slate-500">
                {result.summary.pct_foci_positive_cells}% foci-positive (≥3)
              </div>
            </div>
            <div className="sci-card p-4">
              <div className="text-xs text-slate-500">Mean ADC Internalization Ratio</div>
              <div className="text-xl font-bold text-navybrand-800 dark:text-white mt-1">
                {result.summary.mean_adc_internalization_ratio ?? 'N/A'}
              </div>
              <div className="text-[11px] text-slate-500">Cytoplasmic ring / membrane halo</div>
            </div>
            <div className="sci-card p-4">
              <div className="text-xs text-slate-500">Colocalization (Pearson / Manders)</div>
              <div className="text-xl font-bold text-navybrand-800 dark:text-white mt-1">
                r = {result.colocalization?.pearson_r ?? 'N/A'}
              </div>
              <div className="text-[11px] text-slate-500">
                M1={result.colocalization?.manders_m1 ?? '-'} · M2={result.colocalization?.manders_m2 ?? '-'}
              </div>
            </div>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-5 gap-4">
            <div className="sci-card p-4 lg:col-span-2 flex flex-col items-center justify-center">
              <h2 className="text-sm font-bold text-navybrand-800 dark:text-white mb-2 self-start">
                Multichannel Composite (DAPI / γH2AX / ADC)
              </h2>
              {result.composite_overlay_png && (
                <img
                  src={result.composite_overlay_png}
                  alt="Multichannel microscopy composite"
                  className="w-full max-w-md rounded-lg border border-slate-200 dark:border-slate-700"
                />
              )}
            </div>

            <div className="sci-card p-4 lg:col-span-3 overflow-x-auto">
              <h2 className="text-sm font-bold text-navybrand-800 dark:text-white mb-2">
                Per-Cell Measurements (Click Exclude for Audited Review)
              </h2>
              <table className="w-full text-xs text-left border-collapse">
                <thead>
                  <tr className="border-b border-slate-200 dark:border-slate-800 text-slate-500">
                    <th className="py-2 pr-2">Cell ID</th>
                    <th className="py-2 pr-2">Area (µm²)</th>
                    <th className="py-2 pr-2">Raw DAPI Mean</th>
                    <th className="py-2 pr-2">γH2AX Foci</th>
                    <th className="py-2 pr-2">ADC Ratio</th>
                    <th className="py-2">Audit Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                  {result.cells.map((c: any) => (
                    <tr key={c.cell_id}>
                      <td className="py-1.5 font-mono">#{c.cell_id}</td>
                      <td className="py-1.5">{c.nuclear_area_um2}</td>
                      <td className="py-1.5">{c.raw_nuclear_mean_intensity}</td>
                      <td className="py-1.5 font-semibold">
                        {c.dna_damage_foci_count} {c.foci_positive ? '●' : ''}
                      </td>
                      <td className="py-1.5">{c.adc_internalization_ratio ?? '—'}</td>
                      <td className="py-1.5">
                        <button
                          type="button"
                          onClick={() => toggleExcludeCell(c.cell_id)}
                          className="text-[11px] px-2 py-0.5 rounded border border-slate-300 dark:border-slate-700 hover:bg-rose-50 dark:hover:bg-rose-950/40 text-rose-700 dark:text-rose-300"
                        >
                          Exclude Cell
                        </button>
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

import React, { useState } from 'react';
import { BarChart3, Download, Play } from 'lucide-react';
import { api } from '../api/client';

export const FigureStudioView: React.FC = () => {
  const [title, setTitle] = useState('OncoLab Studio — Multi-Modal In Vitro Oncology Figure');
  const [layoutGrid, setLayoutGrid] = useState<'1x1' | '1x2' | '2x2' | '2x3'>('2x2');
  const [palette, setPalette] = useState<'oncolab_teal' | 'okabe_ito' | 'nature_muted'>('oncolab_teal');
  const [dpi, setDpi] = useState(300);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [previewPng, setPreviewPng] = useState('');
  const [metaInfo, setMetaInfo] = useState<{ n_runs: number; size_bytes: number } | null>(null);

  const buildConfig = (fmt: 'svg' | 'pdf' | 'png' | 'tiff') => ({
    title,
    layout_grid: layoutGrid,
    palette,
    dpi,
    fmt,
    width_in: layoutGrid === '2x3' ? 13.5 : 10.5,
    height_in: layoutGrid === '1x2' ? 4.8 : 7.5,
  });

  const handleCompose = async () => {
    setLoading(true);
    setError('');
    try {
      const res = await api.figureStudioCompose({ config: buildConfig('png') });
      setPreviewPng(res.preview_png);
      setMetaInfo({ n_runs: res.n_runs_available, size_bytes: res.size_bytes });
    } catch (err: any) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  const handleDownload = async (fmt: 'svg' | 'pdf' | 'png' | 'tiff') => {
    setError('');
    try {
      await api.figureStudioDownload(
        { config: buildConfig(fmt) },
        `oncolab_publication_figure.${fmt}`,
      );
    } catch (err: any) {
      setError(err.message);
    }
  };

  return (
    <div className="space-y-5 max-w-7xl mx-auto">
      <div className="sci-card p-5 flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-tealbrand-600 dark:text-tealbrand-200">
            <BarChart3 className="w-4 h-4" />
            <span>Phase 8A · Scientific Figure Studio</span>
          </div>
          <h1 className="text-xl font-bold text-navybrand-800 dark:text-white mt-0.5">
            Multi-Panel Publication Figure Composer (Editable SVG, PDF, PNG &amp; TIFF)
          </h1>
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-1">
            Automatically assembles saved workspace analyses (Pharmacology, Synergy, Organoids, Microscopy with
            calibrated scale bars, ELISpot, Single-Cell, QC) with bold A/B/C/D labels and colorblind-safe palettes.
          </p>
        </div>

        <button
          type="button"
          onClick={handleCompose}
          disabled={loading}
          className="sci-btn-primary"
          data-testid="figure-compose-btn"
        >
          <Play className="w-4 h-4" />
          {loading ? 'Composing Figure...' : 'Compose Multi-Panel Figure'}
        </button>
      </div>

      <div className="sci-card p-4 grid grid-cols-1 sm:grid-cols-4 gap-4 text-xs">
        <label className="space-y-1 sm:col-span-2">
          <span className="font-semibold text-slate-600 dark:text-slate-300">Figure Title</span>
          <input
            type="text"
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            className="sci-input w-full"
          />
        </label>
        <label className="space-y-1">
          <span className="font-semibold text-slate-600 dark:text-slate-300">Panel Grid Layout</span>
          <select
            value={layoutGrid}
            onChange={(e) => setLayoutGrid(e.target.value as any)}
            className="sci-input w-full"
          >
            <option value="1x2">1 × 2 (Panels A–B)</option>
            <option value="2x2">2 × 2 (Panels A–D)</option>
            <option value="2x3">2 × 3 (Panels A–F)</option>
            <option value="1x1">1 × 1 (Single Panel A)</option>
          </select>
        </label>
        <div className="grid grid-cols-2 gap-2">
          <label className="space-y-1">
            <span className="font-semibold text-slate-600 dark:text-slate-300">Palette</span>
            <select
              value={palette}
              onChange={(e) => setPalette(e.target.value as any)}
              className="sci-input w-full"
            >
              <option value="oncolab_teal">OncoLab Teal</option>
              <option value="okabe_ito">Okabe-Ito</option>
              <option value="nature_muted">Nature Muted</option>
            </select>
          </label>
          <label className="space-y-1">
            <span className="font-semibold text-slate-600 dark:text-slate-300">DPI</span>
            <select value={dpi} onChange={(e) => setDpi(Number(e.target.value))} className="sci-input w-full">
              <option value={150}>150 DPI</option>
              <option value={300}>300 DPI</option>
              <option value={600}>600 DPI</option>
            </select>
          </label>
        </div>
      </div>

      {error && (
        <div className="p-3 rounded-lg bg-rose-50 dark:bg-rose-950/40 border border-rose-200 dark:border-rose-800 text-xs text-rose-700 dark:text-rose-200">
          {error}
        </div>
      )}

      {previewPng && (
        <div className="sci-card p-5 space-y-4" data-testid="figure-preview">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="text-xs text-slate-500">
              Rendered from <strong>{metaInfo?.n_runs ?? 0}</strong> saved analysis run(s) · Preview ready for vector/raster export
            </div>
            <div className="flex flex-wrap items-center gap-2">
              {(['svg', 'pdf', 'png', 'tiff'] as const).map((fmt) => (
                <button
                  key={fmt}
                  type="button"
                  onClick={() => handleDownload(fmt)}
                  className="sci-btn-secondary !text-xs uppercase"
                  data-testid={`figure-export-${fmt}`}
                >
                  <Download className="w-3.5 h-3.5" />
                  Export {fmt}
                </button>
              ))}
            </div>
          </div>
          <div className="bg-white p-3 rounded-xl border border-slate-200 flex justify-center">
            <img src={previewPng} alt="Composed multi-panel scientific figure" className="max-w-full rounded" />
          </div>
        </div>
      )}
    </div>
  );
};

import React, { useMemo, useState } from 'react';
import { Sliders } from 'lucide-react';
import { PlotlyChart } from './PlotlyChart';

const PALETTES: Record<string, string[]> = {
  oncolab: ['#0F4C5C', '#1D4ED8', '#D97706', '#BE123C', '#047857', '#6D28D9', '#0E7490', '#B45309'],
  colorblind_okabe: ['#0072B2', '#D55E00', '#009E73', '#CC79A7', '#E69F00', '#56B4E9', '#000000', '#F0E442'],
  navy_slate: ['#1B2A4A', '#0F766E', '#4F46E5', '#B91C1C', '#0369A1', '#A16207', '#334155', '#7C3AED'],
};

interface PharmacologyVisualizationsProps {
  results: Record<string, any>;
  darkMode: boolean;
}

type PlotMode =
  | 'dose_response'
  | 'gr_curves'
  | 'residuals'
  | 'waterfall'
  | 'potency_heatmap'
  | 'efficacy_heatmap'
  | 'potency_vs_efficacy'
  | 'selectivity'
  | 'plate_heatmap';

export const PharmacologyVisualizations: React.FC<PharmacologyVisualizationsProps> = ({
  results,
  darkMode,
}) => {
  const curves: any[] = useMemo(() => results?.curves || [], [results]);
  const plates: any[] = useMemo(() => results?.qc_summary?.plates || [], [results]);
  const ranking: any[] = useMemo(() => results?.ranking_table || [], [results]);
  const selectivity: any[] = useMemo(() => results?.selectivity_comparisons || [], [results]);
  const displayUnit: string = results?.display_unit || 'uM';

  const [plotMode, setPlotMode] = useState<PlotMode>('dose_response');
  const [selectedSeriesIds, setSelectedSeriesIds] = useState<string[]>([]);
  const [selectedPlateId, setSelectedPlateId] = useState<string>('');
  const [plateMetric, setPlateMetric] = useState<'normalized_response' | 'raw_response'>(
    'normalized_response',
  );

  // Publication customization controls
  const [showCustomize, setShowCustomize] = useState(false);
  const [paletteKey, setPaletteKey] = useState<string>('oncolab');
  const [errorBarMode, setErrorBarMode] = useState<'sd' | 'sem' | 'none'>('sd');
  const [showReplicates, setShowReplicates] = useState(true);
  const [showCiBand, setShowCiBand] = useState(true);
  const [markerSize, setMarkerSize] = useState(7);
  const [fontSize, setFontSize] = useState(12);
  const [fontFamily, setFontFamily] = useState('Inter, Segoe UI, sans-serif');
  const [figHeight, setFigHeight] = useState(470);
  const [customTitle, setCustomTitle] = useState('');
  const [customXLabel, setCustomXLabel] = useState('');
  const [customYLabel, setCustomYLabel] = useState('');
  const [yMin, setYMin] = useState('');
  const [yMax, setYMax] = useState('');

  const palette = PALETTES[paletteKey] || PALETTES.oncolab;

  const activeCurves = useMemo(() => {
    if (selectedSeriesIds.length === 0) return curves;
    return curves.filter((c) => selectedSeriesIds.includes(c.series_id));
  }, [curves, selectedSeriesIds]);

  const toggleSeries = (sid: string) => {
    setSelectedSeriesIds((prev) =>
      prev.includes(sid) ? prev.filter((x) => x !== sid) : [...prev, sid],
    );
  };

  const { traces, layout } = useMemo(() => {
    const normLabel = String(results?.config?.normalization_method || 'percent_viability')
      .replace(/_/g, ' ')
      .replace(/\b\w/g, (m) => m.toUpperCase());

    const yRange =
      yMin !== '' && yMax !== '' && !Number.isNaN(Number(yMin)) && !Number.isNaN(Number(yMax))
        ? [Number(yMin), Number(yMax)]
        : undefined;

    const baseFont = { family: fontFamily, size: fontSize };

    if (plotMode === 'dose_response') {
      const t: any[] = [];
      activeCurves.forEach((c, idx) => {
        const color = palette[idx % palette.length];
        const label = `${c.compound}${c.cell_line ? ` (${c.cell_line})` : ''} — ${c.potency_label}: ${c.metrics?.relative_ic50?.display_text || 'N/A'}`;
        const grid = c.prediction_grid || [];

        if (showCiBand && grid.length > 0 && grid.every((g: any) => g.ci95_low != null && g.ci95_high != null)) {
          const gx = grid.map((g: any) => g.concentration_display);
          t.push({
            x: [...gx, ...[...gx].reverse()],
            y: [...grid.map((g: any) => g.ci95_high), ...[...grid].reverse().map((g: any) => g.ci95_low)],
            fill: 'toself',
            fillcolor: `${color}22`,
            line: { color: 'transparent' },
            type: 'scatter',
            mode: 'lines',
            showlegend: false,
            hoverinfo: 'skip',
            name: `${label} 95% CI`,
          });
        }

        if (grid.length > 0) {
          t.push({
            x: grid.map((g: any) => g.concentration_display),
            y: grid.map((g: any) => g.predicted),
            type: 'scatter',
            mode: 'lines',
            line: { color, width: 2.3 },
            name: label,
          });
        }

        const rs = c.replicate_summaries || [];
        if (rs.length > 0) {
          t.push({
            x: rs.map((s: any) => s.concentration_display),
            y: rs.map((s: any) => s.mean),
            error_y:
              errorBarMode === 'none'
                ? undefined
                : {
                    type: 'data',
                    array: rs.map((s: any) => (errorBarMode === 'sd' ? s.sd || 0 : s.sem || 0)),
                    visible: true,
                    color,
                    thickness: 1.2,
                  },
            type: 'scatter',
            mode: 'markers',
            marker: { color, size: markerSize, line: { width: 1, color: '#ffffff' } },
            showlegend: grid.length === 0,
            name: `${label} (Mean ± ${errorBarMode.toUpperCase()})`,
          });
        }

        if (showReplicates) {
          const pts = (c.well_points || []).filter(
            (w: any) => !w.is_excluded && w.concentration_display && w.concentration_display > 0,
          );
          if (pts.length > 0) {
            t.push({
              x: pts.map((w: any) => w.concentration_display),
              y: pts.map((w: any) => w.normalized_response),
              text: pts.map((w: any) => `${w.plate_id}:${w.well} (Rep ${w.biological_replicate || 1})`),
              type: 'scatter',
              mode: 'markers',
              marker: { color, size: Math.max(4, markerSize - 3), opacity: 0.42 },
              showlegend: false,
              hovertemplate: '%{text}<br>Conc: %{x:.4g} ' + displayUnit + '<br>Resp: %{y:.2f}<extra></extra>',
            });
          }
        }
      });

      return {
        traces: t,
        layout: {
          title: customTitle || 'Concentration-Response Curves',
          font: baseFont,
          xaxis: { title: customXLabel || `Concentration (${displayUnit})`, type: 'log' },
          yaxis: { title: customYLabel || normLabel, range: yRange },
          legend: { orientation: 'h', y: -0.2 },
        },
      };
    }

    if (plotMode === 'gr_curves') {
      const t: any[] = [];
      activeCurves.forEach((c, idx) => {
        const g = c.metrics?.growth;
        if (!g?.enabled) return;
        const color = palette[idx % palette.length];
        const lbl = `${c.compound}${c.cell_line ? ` (${c.cell_line})` : ''} — GR50: ${g.gr50?.display_text || 'N/A'}`;
        if (g.gr_curve_points?.length) {
          t.push({
            x: g.gr_curve_points.map((p: any) => p.concentration_display),
            y: g.gr_curve_points.map((p: any) => p.gr_predicted),
            type: 'scatter',
            mode: 'lines',
            line: { color, width: 2.3 },
            name: lbl,
          });
        }
        if (g.gr_observed_points?.length) {
          t.push({
            x: g.gr_observed_points.map((p: any) => p.concentration_display),
            y: g.gr_observed_points.map((p: any) => p.gr_mean),
            type: 'scatter',
            mode: 'markers',
            marker: { color, size: markerSize },
            showlegend: !g.gr_curve_points?.length,
            name: lbl,
          });
        }
      });
      return {
        traces: t,
        layout: {
          title: customTitle || 'Hafner Growth-Rate (GR) Curves (Cytostatic GR=0, Cytotoxic GR<0)',
          font: baseFont,
          xaxis: { title: customXLabel || `Concentration (${displayUnit})`, type: 'log' },
          yaxis: { title: customYLabel || 'GR(c)', range: yRange || [-1.15, 1.25] },
          shapes: [
            { type: 'line', xref: 'paper', x0: 0, x1: 1, y0: 0, y1: 0, line: { dash: 'dash', color: '#94a3b8' } },
            { type: 'line', xref: 'paper', x0: 0, x1: 1, y0: 0.5, y1: 0.5, line: { dash: 'dot', color: '#0F4C5C' } },
          ],
          legend: { orientation: 'h', y: -0.2 },
        },
      };
    }

    if (plotMode === 'residuals') {
      const t = activeCurves.map((c, idx) => ({
        x: (c.residuals || []).map((r: any) => r.concentration_display),
        y: (c.residuals || []).map((r: any) => r.standardized_residual),
        text: (c.residuals || []).map((r: any) => `${r.plate_id}:${r.well} (raw resid: ${r.residual})`),
        type: 'scatter',
        mode: 'markers',
        marker: { color: palette[idx % palette.length], size: markerSize },
        name: `${c.compound}${c.cell_line ? ` (${c.cell_line})` : ''}`,
      }));
      return {
        traces: t,
        layout: {
          title: customTitle || 'Standardized Fit Residuals (|z| > 3 indicates candidate outlier)',
          font: baseFont,
          xaxis: { title: customXLabel || `Concentration (${displayUnit})`, type: 'log' },
          yaxis: { title: customYLabel || 'Standardized Residual (z)', range: yRange },
          shapes: [
            { type: 'line', xref: 'paper', x0: 0, x1: 1, y0: 0, y1: 0, line: { color: '#64748b' } },
            { type: 'line', xref: 'paper', x0: 0, x1: 1, y0: 3, y1: 3, line: { dash: 'dash', color: '#be123c' } },
            { type: 'line', xref: 'paper', x0: 0, x1: 1, y0: -3, y1: -3, line: { dash: 'dash', color: '#be123c' } },
          ],
          legend: { orientation: 'h', y: -0.2 },
        },
      };
    }

    if (plotMode === 'waterfall') {
      const sorted = [...ranking].sort(
        (a, b) => (b.activity_area ?? -999) - (a.activity_area ?? -999),
      );
      return {
        traces: [
          {
            x: sorted.map((r) => `${r.compound}\n(${r.cell_line})`),
            y: sorted.map((r) => r.activity_area ?? 0),
            type: 'bar',
            marker: {
              color: sorted.map((r) =>
                r.growth_phenotype === 'cytotoxic'
                  ? '#BE123C'
                  : r.growth_phenotype === 'cytostatic'
                    ? '#D97706'
                    : '#0F4C5C',
              ),
            },
            text: sorted.map((r) => r.relative_potency_display),
            textposition: 'outside',
          },
        ],
        layout: {
          title: customTitle || 'Waterfall Plot — Activity Area (AOC) Ranked Across Series',
          font: baseFont,
          xaxis: { title: customXLabel || 'Compound / Model' },
          yaxis: { title: customYLabel || 'Activity Area (Baseline − Norm AUC)', range: yRange },
        },
      };
    }

    if (plotMode === 'potency_heatmap' || plotMode === 'efficacy_heatmap') {
      const comps = Array.from(new Set(ranking.map((r) => r.compound)));
      const models = Array.from(new Set(ranking.map((r) => r.cell_line)));
      const z = comps.map((comp) =>
        models.map((mod) => {
          const hit = ranking.find((r) => r.compound === comp && r.cell_line === mod);
          if (!hit) return null;
          return plotMode === 'potency_heatmap' ? hit.p_metric : hit.emax_observed;
        }),
      );
      return {
        traces: [
          {
            x: models,
            y: comps,
            z,
            type: 'heatmap',
            colorscale: plotMode === 'potency_heatmap' ? 'Teal' : 'RdBu',
            hoverongaps: false,
          },
        ],
        layout: {
          title:
            customTitle ||
            (plotMode === 'potency_heatmap'
              ? 'Potency Heatmap (pIC50 / pEC50)'
              : 'Efficacy Heatmap (Observed Emax)'),
          font: baseFont,
          xaxis: { title: customXLabel || 'Biological Model / Cell Line' },
          yaxis: { title: customYLabel || 'Compound' },
        },
      };
    }

    if (plotMode === 'potency_vs_efficacy') {
      const valid = ranking.filter((r) => r.p_metric != null && r.emax_observed != null);
      return {
        traces: [
          {
            x: valid.map((r) => r.p_metric),
            y: valid.map((r) => r.emax_observed),
            text: valid.map((r) => `${r.compound} (${r.cell_line})`),
            type: 'scatter',
            mode: 'markers+text',
            textposition: 'top center',
            marker: {
              size: markerSize + 4,
              color: valid.map((_, i) => palette[i % palette.length]),
            },
          },
        ],
        layout: {
          title: customTitle || 'Potency (pIC50) vs Observed Efficacy (Emax)',
          font: baseFont,
          xaxis: { title: customXLabel || 'pIC50 / pEC50 (−log10 M)' },
          yaxis: { title: customYLabel || 'Observed Emax', range: yRange },
        },
      };
    }

    if (plotMode === 'selectivity') {
      const t = selectivity.map((s, i) => ({
        x: s.models.map((m: any) => m.cell_line),
        y: s.models.map((m: any) => m.p_metric),
        type: 'bar',
        name: `${s.compound} (${s.fold_selectivity}× fold)`,
        marker: { color: palette[i % palette.length] },
      }));
      return {
        traces: t,
        layout: {
          barmode: 'group',
          title: customTitle || 'Biological Model Selectivity Comparison (pIC50)',
          font: baseFont,
          xaxis: { title: customXLabel || 'Cell Line / Model' },
          yaxis: { title: customYLabel || 'pIC50 (−log10 M)', range: yRange },
        },
      };
    }

    // Plate Heatmap
    const chosenPlate = plates.find((p) => p.plate_id === selectedPlateId) || plates[0];
    if (!chosenPlate) return { traces: [], layout: { title: 'No plate geometry available' } };
    const nr = chosenPlate.n_rows || 8;
    const nc = chosenPlate.n_cols || 12;
    const zMat: (number | null)[][] = Array.from({ length: nr }, () => Array(nc).fill(null));
    const textMat: string[][] = Array.from({ length: nr }, () => Array(nc).fill(''));
    for (const w of chosenPlate.heatmap_wells || []) {
      if (w.row < nr && w.col < nc) {
        const val = w[plateMetric];
        zMat[w.row][w.col] = val != null ? Number(val) : null;
        textMat[w.row][w.col] = `${w.well} | ${w.compound} (${w.control_type})<br>Conc: ${w.concentration_display ?? 0} ${w.display_unit || ''}<br>Val: ${val != null ? Number(val).toFixed(2) : 'N/A'}`;
      }
    }
    const rowLabels = Array.from({ length: nr }, (_, i) =>
      i < 26 ? String.fromCharCode(65 + i) : `A${String.fromCharCode(65 + (i - 26))}`,
    );
    const colLabels = Array.from({ length: nc }, (_, i) => String(i + 1));

    return {
      traces: [
        {
          z: zMat,
          x: colLabels,
          y: rowLabels,
          text: textMat,
          hoverinfo: 'text',
          type: 'heatmap',
          colorscale: 'Viridis',
        },
      ],
      layout: {
        title: customTitle || `Plate Heatmap — ${chosenPlate.plate_id} (${plateMetric.replace('_', ' ')})`,
        font: baseFont,
        xaxis: { title: 'Column', side: 'top' },
        yaxis: { title: 'Row', autorange: 'reversed' },
      },
    };
  }, [
    plotMode,
    activeCurves,
    ranking,
    selectivity,
    plates,
    selectedPlateId,
    plateMetric,
    palette,
    errorBarMode,
    showReplicates,
    showCiBand,
    markerSize,
    fontSize,
    fontFamily,
    customTitle,
    customXLabel,
    customYLabel,
    yMin,
    yMax,
    displayUnit,
    results,
  ]);

  return (
    <div className="space-y-4">
      {/* Plot Mode Bar */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap gap-1.5">
          {(
            [
              ['dose_response', 'Dose-Response'],
              ['gr_curves', 'GR Curves'],
              ['residuals', 'Residuals'],
              ['waterfall', 'Waterfall'],
              ['potency_heatmap', 'Potency Heatmap'],
              ['efficacy_heatmap', 'Efficacy Heatmap'],
              ['potency_vs_efficacy', 'Potency vs Efficacy'],
              ['selectivity', 'Selectivity'],
              ['plate_heatmap', 'Plate Heatmap'],
            ] as [PlotMode, string][]
          ).map(([mode, lbl]) => (
            <button
              key={mode}
              type="button"
              onClick={() => setPlotMode(mode)}
              className={`px-3 py-1.5 rounded-lg text-xs font-medium border transition-colors ${
                plotMode === mode
                  ? 'bg-tealbrand-600 text-white border-tealbrand-600'
                  : 'bg-white dark:bg-slate-900 border-slate-200 dark:border-slate-700 text-slate-700 dark:text-slate-200 hover:border-tealbrand-500'
              }`}
            >
              {lbl}
            </button>
          ))}
        </div>
        <button
          type="button"
          onClick={() => setShowCustomize((s) => !s)}
          className="sci-btn-secondary !text-xs"
        >
          <Sliders className="w-3.5 h-3.5" /> Customize Figure
        </button>
      </div>

      {/* Series Overlay Filter or Plate Selector */}
      {plotMode === 'plate_heatmap' ? (
        <div className="flex flex-wrap items-center gap-3 text-xs">
          <label className="flex items-center gap-2">
            <span className="font-medium text-slate-500">Plate:</span>
            <select
              className="sci-input !w-auto"
              value={selectedPlateId || plates[0]?.plate_id || ''}
              onChange={(e) => setSelectedPlateId(e.target.value)}
            >
              {plates.map((p) => (
                <option key={p.plate_id} value={p.plate_id}>
                  {p.plate_id} (Z&apos;={p.z_prime ?? 'N/A'})
                </option>
              ))}
            </select>
          </label>
          <label className="flex items-center gap-2">
            <span className="font-medium text-slate-500">Metric:</span>
            <select
              className="sci-input !w-auto"
              value={plateMetric}
              onChange={(e) => setPlateMetric(e.target.value as any)}
            >
              <option value="normalized_response">Normalized Response</option>
              <option value="raw_response">Raw Unmodified Signal</option>
            </select>
          </label>
        </div>
      ) : (
        <div className="flex flex-wrap items-center gap-1.5 text-xs">
          <span className="text-slate-500 font-medium mr-1">Series Overlay:</span>
          <button
            type="button"
            onClick={() => setSelectedSeriesIds([])}
            className={`px-2 py-0.5 rounded border ${
              selectedSeriesIds.length === 0
                ? 'bg-navybrand-700 text-white border-navybrand-700'
                : 'border-slate-300 dark:border-slate-700'
            }`}
          >
            All ({curves.length})
          </button>
          {curves.map((c) => {
            const on = selectedSeriesIds.includes(c.series_id);
            return (
              <button
                key={c.series_id}
                type="button"
                onClick={() => toggleSeries(c.series_id)}
                className={`px-2 py-0.5 rounded border ${
                  on
                    ? 'bg-tealbrand-600 text-white border-tealbrand-600'
                    : 'border-slate-300 dark:border-slate-700 text-slate-600 dark:text-slate-300'
                }`}
              >
                {c.compound}
                {c.cell_line ? ` (${c.cell_line})` : ''}
              </button>
            );
          })}
        </div>
      )}

      {/* Figure Customization Drawer */}
      {showCustomize && (
        <div className="p-4 rounded-xl bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
          <div>
            <label className="block text-slate-500 mb-1">Color Palette</label>
            <select className="sci-input" value={paletteKey} onChange={(e) => setPaletteKey(e.target.value)}>
              <option value="oncolab">OncoLab Teal/Navy</option>
              <option value="colorblind_okabe">Okabe-Ito Colorblind Safe</option>
              <option value="navy_slate">Publication Navy/Slate</option>
            </select>
          </div>
          <div>
            <label className="block text-slate-500 mb-1">Error Bars</label>
            <select
              className="sci-input"
              value={errorBarMode}
              onChange={(e) => setErrorBarMode(e.target.value as any)}
            >
              <option value="sd">Mean ± SD</option>
              <option value="sem">Mean ± SEM</option>
              <option value="none">None</option>
            </select>
          </div>
          <div>
            <label className="block text-slate-500 mb-1">Marker Size</label>
            <input
              type="number"
              min={3}
              max={16}
              className="sci-input"
              value={markerSize}
              onChange={(e) => setMarkerSize(Number(e.target.value))}
            />
          </div>
          <div>
            <label className="block text-slate-500 mb-1">Font Size / Height (px)</label>
            <div className="flex gap-1.5">
              <input
                type="number"
                min={9}
                max={20}
                className="sci-input"
                value={fontSize}
                onChange={(e) => setFontSize(Number(e.target.value))}
              />
              <input
                type="number"
                min={320}
                max={800}
                className="sci-input"
                value={figHeight}
                onChange={(e) => setFigHeight(Number(e.target.value))}
              />
            </div>
          </div>
          <div>
            <label className="block text-slate-500 mb-1">Custom Title</label>
            <input
              className="sci-input"
              value={customTitle}
              onChange={(e) => setCustomTitle(e.target.value)}
              placeholder="Auto"
            />
          </div>
          <div>
            <label className="block text-slate-500 mb-1">X / Y Axis Labels</label>
            <div className="flex gap-1.5">
              <input
                className="sci-input"
                value={customXLabel}
                onChange={(e) => setCustomXLabel(e.target.value)}
                placeholder="X label"
              />
              <input
                className="sci-input"
                value={customYLabel}
                onChange={(e) => setCustomYLabel(e.target.value)}
                placeholder="Y label"
              />
            </div>
          </div>
          <div>
            <label className="block text-slate-500 mb-1">Y-Axis Range (Min / Max)</label>
            <div className="flex gap-1.5">
              <input
                className="sci-input"
                value={yMin}
                onChange={(e) => setYMin(e.target.value)}
                placeholder="Auto"
              />
              <input
                className="sci-input"
                value={yMax}
                onChange={(e) => setYMax(e.target.value)}
                placeholder="Auto"
              />
            </div>
          </div>
          <div>
            <label className="block text-slate-500 mb-1">Typography &amp; Overlays</label>
            <select className="sci-input mb-1.5" value={fontFamily} onChange={(e) => setFontFamily(e.target.value)}>
              <option value="Inter, Segoe UI, sans-serif">Inter / Sans-Serif</option>
              <option value="Arial, Helvetica, sans-serif">Arial / Helvetica (Nature/Cell)</option>
              <option value="Georgia, Times New Roman, serif">Serif (Publication)</option>
            </select>
            <div className="flex items-center gap-3">
              <label className="inline-flex items-center gap-1">
                <input
                  type="checkbox"
                  checked={showReplicates}
                  onChange={(e) => setShowReplicates(e.target.checked)}
                />
                Replicates
              </label>
              <label className="inline-flex items-center gap-1">
                <input
                  type="checkbox"
                  checked={showCiBand}
                  onChange={(e) => setShowCiBand(e.target.checked)}
                />
                95% CI
              </label>
            </div>
          </div>
        </div>
      )}

      <div className="sci-card p-3">
        <PlotlyChart data={traces} layout={layout} height={figHeight} darkMode={darkMode} />
      </div>
    </div>
  );
};

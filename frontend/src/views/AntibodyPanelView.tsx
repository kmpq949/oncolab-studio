import React, { useState } from 'react';
import { Layers, Play, Plus, Trash2 } from 'lucide-react';
import { api } from '../api/client';
import { PlotlyChart } from '../components/PlotlyChart';

interface AntibodyPanelViewProps {
  darkMode: boolean;
}

const FLUOROPHORES = ['DAPI', 'BV421', 'BV510', 'FITC', 'AF488', 'PE', 'PerCP-Cy5.5', 'AF594', 'PE-Cy7', 'AF647', 'APC', 'APC-Cy7'];

export const AntibodyPanelView: React.FC<AntibodyPanelViewProps> = ({ darkMode }) => {
  const [modality, setModality] = useState<'flow_cytometry' | 'multiplex_if'>('flow_cytometry');
  const [entries, setEntries] = useState([
    { target: 'DNA / Nuclei', fluorophore: 'DAPI', antigen_density: 'high', host_species: 'Directly_Conjugated' },
    { target: 'γH2AX (Ser139)', fluorophore: 'AF488', antigen_density: 'medium', host_species: 'Directly_Conjugated' },
    { target: 'Cleaved Caspase-3', fluorophore: 'PE', antigen_density: 'low', host_species: 'Directly_Conjugated' },
    { target: 'HER2 / ADC', fluorophore: 'AF647', antigen_density: 'high', host_species: 'Directly_Conjugated' },
  ]);
  const [result, setResult] = useState<any | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const evaluate = async () => {
    setLoading(true);
    setError('');
    try {
      const res = await api.antibodyPanelEvaluate({ modality, entries });
      setResult(res);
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
            <Layers className="w-4 h-4" />
            <span>Phase 9 · Antibody Panel Designer</span>
          </div>
          <h1 className="text-xl font-bold text-navybrand-800 dark:text-white mt-0.5">
            Multiplex IF &amp; Flow Fluorophore Spectral Overlap, Brightness Pairing &amp; Host Audit
          </h1>
        </div>
        <button type="button" onClick={evaluate} disabled={loading} className="sci-btn-primary" data-testid="panel-evaluate-btn">
          <Play className="w-4 h-4" />
          Evaluate Spectral Compatibility
        </button>
      </div>

      <div className="sci-card p-4 space-y-3 text-xs">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <label className="flex items-center gap-2">
            <span className="font-semibold">Modality:</span>
            <select value={modality} onChange={(e) => setModality(e.target.value as any)} className="sci-input">
              <option value="flow_cytometry">Flow Cytometry (4-Laser 405/488/561/638 nm)</option>
              <option value="multiplex_if">Multiplex Immunofluorescence (IF)</option>
            </select>
          </label>
          <button
            type="button"
            onClick={() =>
              setEntries([...entries, { target: 'Ki-67', fluorophore: 'PE-Cy7', antigen_density: 'medium', host_species: 'Directly_Conjugated' }])
            }
            className="sci-btn-secondary !text-xs"
          >
            <Plus className="w-3.5 h-3.5" />
            Add Marker
          </button>
        </div>

        <div className="space-y-2">
          {entries.map((ent, idx) => (
            <div key={idx} className="grid grid-cols-1 sm:grid-cols-5 gap-2 items-center">
              <input
                type="text"
                value={ent.target}
                onChange={(e) => {
                  const next = [...entries];
                  next[idx] = { ...ent, target: e.target.value };
                  setEntries(next);
                }}
                className="sci-input"
              />
              <select
                value={ent.fluorophore}
                onChange={(e) => {
                  const next = [...entries];
                  next[idx] = { ...ent, fluorophore: e.target.value };
                  setEntries(next);
                }}
                className="sci-input"
              >
                {FLUOROPHORES.map((fl) => (
                  <option key={fl} value={fl}>{fl}</option>
                ))}
              </select>
              <select
                value={ent.antigen_density}
                onChange={(e) => {
                  const next = [...entries];
                  next[idx] = { ...ent, antigen_density: e.target.value };
                  setEntries(next);
                }}
                className="sci-input"
              >
                <option value="low">Low Expression</option>
                <option value="medium">Medium Expression</option>
                <option value="high">High Expression</option>
              </select>
              <select
                value={ent.host_species}
                onChange={(e) => {
                  const next = [...entries];
                  next[idx] = { ...ent, host_species: e.target.value };
                  setEntries(next);
                }}
                className="sci-input"
              >
                <option value="Directly_Conjugated">Directly Conjugated</option>
                <option value="Mouse">Mouse</option>
                <option value="Rabbit">Rabbit</option>
                <option value="Rat">Rat</option>
                <option value="Goat">Goat</option>
              </select>
              <button
                type="button"
                onClick={() => setEntries(entries.filter((_, i) => i !== idx))}
                className="p-2 text-slate-400 hover:text-rose-600 justify-self-end"
                aria-label="Remove marker"
              >
                <Trash2 className="w-4 h-4" />
              </button>
            </div>
          ))}
        </div>
      </div>

      {error && (
        <div className="p-3 rounded-lg bg-rose-50 dark:bg-rose-950/40 border border-rose-200 dark:border-rose-800 text-xs text-rose-700 dark:text-rose-200">
          {error}
        </div>
      )}

      {result && (
        <div className="space-y-4" data-testid="panel-results">
          <div className="grid grid-cols-2 sm:grid-cols-3 gap-3 text-xs">
            <div className="sci-card p-4">
              <div className="text-slate-500">Panel Status</div>
              <div className="text-xl font-bold uppercase text-tealbrand-700 dark:text-tealbrand-200 mt-1">
                {result.panel_status}
              </div>
            </div>
            <div className="sci-card p-4">
              <div className="text-slate-500">Mean Off-Diagonal Spillover</div>
              <div className="text-xl font-bold text-navybrand-800 dark:text-white mt-1">
                {result.mean_off_diagonal_spillover_pct}%
              </div>
            </div>
            <div className="sci-card p-4">
              <div className="text-slate-500">Detected Warnings</div>
              <div className="text-xl font-bold text-navybrand-800 dark:text-white mt-1">
                {result.warnings.length}
              </div>
            </div>
          </div>

          {result.warnings.length > 0 && (
            <div className="sci-card p-4 space-y-2 text-xs">
              <div className="font-bold text-navybrand-800 dark:text-white">Panel Audit Findings</div>
              {result.warnings.map((w: any, i: number) => (
                <div key={i} className="p-2.5 rounded bg-amber-50 dark:bg-amber-950/30 border border-amber-200 dark:border-amber-800 text-amber-900 dark:text-amber-200">
                  <strong>[{w.category}]</strong> {w.message}
                </div>
              ))}
            </div>
          )}

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <div className="sci-card p-4">
              <h3 className="text-sm font-bold text-navybrand-800 dark:text-white mb-2">
                Simulated Fluorophore Emission Spectra (nm)
              </h3>
              <PlotlyChart
                darkMode={darkMode}
                height={300}
                data={result.spectra.map((s: any) => ({
                  x: result.wavelengths_nm,
                  y: s.emission_curve,
                  type: 'scatter',
                  mode: 'lines',
                  fill: 'tozeroy',
                  name: s.label,
                  line: { color: s.color, width: 2 },
                }))}
                layout={{
                  xaxis: { title: 'Wavelength (nm)' },
                  yaxis: { title: 'Normalized Emission' },
                  margin: { t: 20, r: 20, b: 45, l: 55 },
                }}
              />
            </div>

            <div className="sci-card p-4">
              <h3 className="text-sm font-bold text-navybrand-800 dark:text-white mb-2">
                Pairwise Spectral Spillover Risk Matrix (%)
              </h3>
              <PlotlyChart
                darkMode={darkMode}
                height={300}
                data={[
                  {
                    z: result.spillover_matrix.values,
                    x: result.spillover_matrix.labels,
                    y: result.spillover_matrix.labels,
                    type: 'heatmap',
                    colorscale: 'YlOrRd',
                    zmin: 0,
                    zmax: 100,
                  },
                ]}
                layout={{
                  margin: { t: 20, r: 20, b: 80, l: 130 },
                }}
              />
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

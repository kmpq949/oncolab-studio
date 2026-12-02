import React, { useEffect, useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  Download,
  Grid3X3,
  Save,
  Shuffle,
  Sparkles,
} from 'lucide-react';
import { api } from '../api/client';
import type { Project } from '../types/oncolab';

const CONTROL_COLORS: Record<string, string> = {
  empty: 'bg-slate-100 dark:bg-slate-900 border-slate-200 dark:border-slate-800 text-slate-400',
  treatment: 'bg-tealbrand-500/20 border-tealbrand-600 text-tealbrand-900 dark:text-tealbrand-100',
  vehicle: 'bg-emerald-500/20 border-emerald-600 text-emerald-900 dark:text-emerald-100',
  positive: 'bg-rose-500/20 border-rose-600 text-rose-900 dark:text-rose-100',
  blank: 'bg-slate-300/60 dark:bg-slate-700 border-slate-400 text-slate-700 dark:text-slate-200',
  time_zero: 'bg-amber-500/25 border-amber-600 text-amber-900 dark:text-amber-100',
  buffer_edge: 'bg-sky-500/20 border-sky-500 text-sky-900 dark:text-sky-100',
};

interface PlateDesignerViewProps {
  onRefreshWorkspace: () => void;
}

export const PlateDesignerView: React.FC<PlateDesignerViewProps> = ({ onRefreshWorkspace }) => {
  const [plateFormat, setPlateFormat] = useState<number>(96);
  const [plateId, setPlateId] = useState('Plate_01');
  const [wellVol, setWellVol] = useState(100);
  const [maxDmso, setMaxDmso] = useState(0.5);
  const [layout, setLayout] = useState<any | null>(null);
  const [validation, setValidation] = useState<any | null>(null);
  const [selectedWell, setSelectedWell] = useState<any | null>(null);

  // Dilution builder
  const [compound, setCompound] = useState('ONC-101_ATRi');
  const [topConc, setTopConc] = useState(30);
  const [fold, setFold] = useState(3);
  const [nPoints, setNPoints] = useState(8);
  const [nReps, setNReps] = useState(2);
  const [startRow, setStartRow] = useState(0);
  const [startCol, setStartCol] = useState(2);
  const [stockMm, setStockMm] = useState(10);

  // Combo matrix builder
  const [drugA, setDrugA] = useState('Olaparib');
  const [drugB, setDrugB] = useState('ATRi_ONC101');

  // Seeding & save to project
  const [cellsPerWell, setCellsPerWell] = useState(2500);
  const [stockDensity, setStockDensity] = useState(500000);
  const [overagePct, setOveragePct] = useState(15);
  const [projects, setProjects] = useState<Project[]>([]);
  const [targetProjectId, setTargetProjectId] = useState('');
  const [msg, setMsg] = useState('');
  const [err, setErr] = useState('');

  const runValidate = async (lay: any) => {
    try {
      const v = await api.plateValidate({
        layout: lay,
        cells_per_well: cellsPerWell,
        cell_stock_density_per_mL: stockDensity,
        overage_pct: overagePct,
        max_dmso_pct: maxDmso,
      });
      setValidation(v);
    } catch (e: any) {
      setErr(e.message);
    }
  };

  const initPlate = async (fmt = plateFormat) => {
    setErr('');
    const res = await api.plateCreate({
      plate_format: fmt,
      plate_id: plateId,
      well_volume_uL: wellVol,
      target_dmso_pct: maxDmso,
    });
    setLayout(res.layout);
    setSelectedWell(null);
    await runValidate(res.layout);
  };

  useEffect(() => {
    initPlate(96);
    api.listProjects().then((r) => {
      setProjects(r.projects);
      if (r.projects[0]) setTargetProjectId(r.projects[0].id);
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleApplyDilution = async () => {
    if (!layout) return;
    setErr('');
    const res = await api.plateSerialDilution(layout, {
      compound,
      start_row: startRow,
      start_col: startCol,
      orientation: 'horizontal',
      top_concentration: topConc,
      concentration_unit: 'uM',
      fold_dilution: fold,
      n_points: nPoints,
      n_replicates: nReps,
      stock_conc_mM: stockMm,
    });
    setLayout(res.layout);
    await runValidate(res.layout);
    setMsg(`Placed ${nPoints}-point ${fold}-fold serial dilution of ${compound} (${nReps} reps).`);
  };

  const handlePlaceStandardControls = async () => {
    if (!layout) return;
    let cur = layout;
    const nc = cur.n_cols;
    cur = (await api.plateControls(cur, { control_type: 'blank', cols: [0] })).layout;
    cur = (await api.plateControls(cur, { control_type: 'time_zero', cols: [1] })).layout;
    cur = (await api.plateControls(cur, { control_type: 'vehicle', cols: [nc - 2] })).layout;
    cur = (
      await api.plateControls(cur, {
        control_type: 'positive',
        label: 'Staurosporine',
        concentration: 10,
        cols: [nc - 1],
      })
    ).layout;
    setLayout(cur);
    await runValidate(cur);
    setMsg('Placed Blank (Col 1), Day-0 T0 (Col 2), Vehicle DMSO, and Positive Staurosporine controls.');
  };

  const handlePlaceComboMatrix = async () => {
    if (!layout) return;
    const res = await api.plateComboMatrix(layout, {
      drug_a: drugA,
      drug_b: drugB,
      start_row: 1,
      start_col: 2,
      concs_a: [0, 0.03, 0.1, 0.3, 1.0, 3.0],
      concs_b: [0, 0.03, 0.1, 0.3, 1.0, 3.0],
    });
    setLayout(res.layout);
    await runValidate(res.layout);
    setMsg(`Placed 6×6 combination matrix: ${drugA} × ${drugB}.`);
  };

  const handleRandomize = async () => {
    if (!layout) return;
    const res = await api.plateRandomize(layout, {
      seed: 42,
      preserve_controls: true,
      avoid_edge_wells: false,
    });
    setLayout(res.layout);
    await runValidate(res.layout);
    setMsg('Deterministically randomized treatment wells (seed=42) while preserving controls.');
  };

  const handleExport = async (adapter: 'plate_map_csv' | 'echo_acoustic' | 'tecan_biomek') => {
    if (!layout) return;
    const res = await fetch('/api/plate-designer/export', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ layout, adapter }),
    });
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${layout.plate_id}_${adapter}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleSaveToProject = async () => {
    if (!layout) return;
    setErr('');
    let pid = targetProjectId;
    if (!pid) {
      const created = await api.createProject({ name: 'Designed Plate Project', code: 'PLT-01' });
      pid = created.project.id;
      setTargetProjectId(pid);
    }
    try {
      const res = await api.plateSaveToProject({
        project_id: pid,
        dataset_name: `${layout.plate_id} Plate Map`,
        layout,
      });
      onRefreshWorkspace();
      setMsg(`Saved plate map directly to Project as dataset "${res.dataset.name}" (${res.dataset.row_count} wells). Ready for Universal Pharmacology Analyzer!`);
    } catch (e: any) {
      setErr(e.message);
    }
  };

  const handleUpdateSelectedWell = async (patch: Record<string, any>) => {
    if (!layout || !selectedWell) return;
    const updated = {
      ...layout,
      wells: layout.wells.map((w: any) =>
        w.well === selectedWell.well ? { ...w, ...patch } : w,
      ),
    };
    setLayout(updated);
    setSelectedWell({ ...selectedWell, ...patch });
    await runValidate(updated);
  };

  return (
    <div className="space-y-4 max-w-7xl mx-auto">
      <div className="sci-card p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h1 className="text-lg font-bold text-navybrand-800 dark:text-white flex items-center gap-2">
              <Grid3X3 className="w-5 h-5 text-tealbrand-600" />
              Smart Plate Designer (6 – 1536 Well)
            </h1>
            <p className="text-xs text-slate-500">
              Design serial dilutions, combination matrices, control blocks, DMSO backfill checks, cell seeding mixes, and export Echo/Tecan worklists or hand off directly to Pharmacology.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <select
              className="sci-input !w-28"
              value={plateFormat}
              onChange={(e) => {
                const fmt = Number(e.target.value);
                setPlateFormat(fmt);
                initPlate(fmt);
              }}
              data-testid="plate-format-select"
            >
              {[6, 12, 24, 48, 96, 384, 1536].map((f) => (
                <option key={f} value={f}>
                  {f}-well
                </option>
              ))}
            </select>
            <input
              className="sci-input !w-28"
              value={plateId}
              onChange={(e) => setPlateId(e.target.value)}
              placeholder="Plate ID"
            />
            <button type="button" onClick={() => initPlate(plateFormat)} className="sci-btn-secondary !text-xs">
              Reset Plate
            </button>
          </div>
        </div>

        {msg && (
          <div className="p-2.5 rounded-lg bg-emerald-50 dark:bg-emerald-950/40 border border-emerald-200 dark:border-emerald-800 text-xs text-emerald-800 dark:text-emerald-200 flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4 shrink-0" /> {msg}
          </div>
        )}
        {err && (
          <div className="p-2.5 rounded-lg bg-rose-50 dark:bg-rose-950/40 border border-rose-200 dark:border-rose-800 text-xs text-rose-800 dark:text-rose-200 flex items-center gap-2">
            <AlertTriangle className="w-4 h-4 shrink-0" /> {err}
          </div>
        )}

        {/* Quick Design Toolbar */}
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-3 text-xs">
          <div className="p-3.5 rounded-xl bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 space-y-2">
            <div className="font-semibold text-navybrand-800 dark:text-white">Serial Dilution Builder</div>
            <div className="grid grid-cols-2 gap-1.5">
              <input className="sci-input" value={compound} onChange={(e) => setCompound(e.target.value)} placeholder="Compound" />
              <input type="number" className="sci-input" value={topConc} onChange={(e) => setTopConc(Number(e.target.value))} placeholder="Top uM" />
              <input type="number" step="0.5" className="sci-input" value={fold} onChange={(e) => setFold(Number(e.target.value))} placeholder="Fold (e.g. 3)" />
              <input type="number" className="sci-input" value={nPoints} onChange={(e) => setNPoints(Number(e.target.value))} placeholder="Points" />
              <input type="number" className="sci-input" value={nReps} onChange={(e) => setNReps(Number(e.target.value))} placeholder="Reps" />
              <input type="number" className="sci-input" value={stockMm} onChange={(e) => setStockMm(Number(e.target.value))} placeholder="Stock mM" />
              <input type="number" className="sci-input" value={startRow} onChange={(e) => setStartRow(Number(e.target.value))} placeholder="Start Row (0=A)" />
              <input type="number" className="sci-input" value={startCol} onChange={(e) => setStartCol(Number(e.target.value))} placeholder="Start Col (0=1)" />
            </div>
            <button type="button" onClick={handleApplyDilution} className="sci-btn-primary w-full justify-center !text-xs" data-testid="apply-dilution-btn">
              <Sparkles className="w-3.5 h-3.5" /> Apply Serial Dilution
            </button>
          </div>

          <div className="p-3.5 rounded-xl bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 space-y-2">
            <div className="font-semibold text-navybrand-800 dark:text-white">Controls, Synergy Matrix &amp; Randomization</div>
            <div className="grid grid-cols-2 gap-1.5">
              <input className="sci-input" value={drugA} onChange={(e) => setDrugA(e.target.value)} placeholder="Drug A" />
              <input className="sci-input" value={drugB} onChange={(e) => setDrugB(e.target.value)} placeholder="Drug B" />
            </div>
            <div className="grid grid-cols-1 gap-1.5">
              <button type="button" onClick={handlePlaceStandardControls} className="sci-btn-secondary justify-center !text-xs" data-testid="place-controls-btn">
                Place Standard Controls (Blank, T0, DMSO, Staurosporine)
              </button>
              <button type="button" onClick={handlePlaceComboMatrix} className="sci-btn-secondary justify-center !text-xs">
                Place 6×6 Synergy Checkerboard Matrix
              </button>
              <button type="button" onClick={handleRandomize} className="sci-btn-secondary justify-center !text-xs">
                <Shuffle className="w-3.5 h-3.5" /> Randomize Treatments (Seed 42)
              </button>
            </div>
          </div>

          <div className="p-3.5 rounded-xl bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 space-y-2">
            <div className="font-semibold text-navybrand-800 dark:text-white">Assay Parameters, Seeding &amp; Project Handoff</div>
            <div className="grid grid-cols-2 gap-1.5">
              <label>
                <span className="text-[10px] text-slate-500">Well Vol (µL)</span>
                <input type="number" className="sci-input" value={wellVol} onChange={(e) => setWellVol(Number(e.target.value))} />
              </label>
              <label>
                <span className="text-[10px] text-slate-500">Max DMSO (%)</span>
                <input type="number" step="0.1" className="sci-input" value={maxDmso} onChange={(e) => setMaxDmso(Number(e.target.value))} />
              </label>
              <label>
                <span className="text-[10px] text-slate-500">Cells / Well</span>
                <input type="number" className="sci-input" value={cellsPerWell} onChange={(e) => setCellsPerWell(Number(e.target.value))} />
              </label>
              <label>
                <span className="text-[10px] text-slate-500">Overage (%)</span>
                <input type="number" className="sci-input" value={overagePct} onChange={(e) => setOveragePct(Number(e.target.value))} />
              </label>
              <label className="col-span-2">
                <span className="text-[10px] text-slate-500">Cell Stock Density (cells/mL)</span>
                <input type="number" className="sci-input" value={stockDensity} onChange={(e) => setStockDensity(Number(e.target.value))} />
              </label>
            </div>
            <select className="sci-input" value={targetProjectId} onChange={(e) => setTargetProjectId(e.target.value)}>
              <option value="">Auto-create project...</option>
              {projects.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.code} — {p.name}
                </option>
              ))}
            </select>
            <button type="button" onClick={handleSaveToProject} className="sci-btn-primary w-full justify-center !text-xs" data-testid="save-platemap-project-btn">
              <Save className="w-3.5 h-3.5" /> Save Plate Map to Project (Pharmacology Handoff)
            </button>
          </div>
        </div>
      </div>

      {/* Interactive Visual Plate Map */}
      {layout && (
        <div className="sci-card p-5 space-y-3 overflow-x-auto">
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
            <div className="font-semibold text-navybrand-800 dark:text-white">
              Interactive {layout.plate_format}-Well Plate Map ({layout.n_rows}×{layout.n_cols}) — Click any well to edit
            </div>
            <div className="flex flex-wrap gap-2">
              {['treatment', 'vehicle', 'positive', 'blank', 'time_zero'].map((ct) => (
                <span key={ct} className={`px-2 py-0.5 rounded border text-[10px] font-semibold ${CONTROL_COLORS[ct]}`}>
                  {ct}
                </span>
              ))}
            </div>
          </div>

          <div
            className="grid gap-1 min-w-max"
            style={{ gridTemplateColumns: `repeat(${layout.n_cols}, minmax(${layout.n_cols > 24 ? '20px' : layout.n_cols > 12 ? '32px' : '64px'}, 1fr))` }}
          >
            {layout.wells.map((w: any) => (
              <button
                key={w.well}
                type="button"
                onClick={() => setSelectedWell(w)}
                title={`${w.well} | ${w.compound || 'Empty'} ${w.concentration ?? ''} ${w.concentration_unit} (${w.control_type})`}
                className={`p-1 rounded border text-left transition-all ${
                  CONTROL_COLORS[w.control_type] || CONTROL_COLORS.empty
                } ${selectedWell?.well === w.well ? 'ring-2 ring-navybrand-700' : ''}`}
              >
                <div className="text-[9px] font-mono font-bold leading-tight">{w.well}</div>
                {layout.n_cols <= 12 && (
                  <div className="text-[9px] truncate leading-tight">
                    {w.compound ? w.compound.slice(0, 9) : '—'}
                  </div>
                )}
                {layout.n_cols <= 12 && w.concentration != null && w.concentration > 0 && (
                  <div className="text-[8px] font-mono opacity-80">
                    {w.concentration} {w.concentration_unit}
                  </div>
                )}
              </button>
            ))}
          </div>

          {selectedWell && (
            <div className="p-3 rounded-lg bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 grid grid-cols-2 sm:grid-cols-5 gap-2 text-xs items-end">
              <div>
                <div className="text-[10px] text-slate-500">Selected Well</div>
                <div className="font-mono font-bold text-sm">{selectedWell.well}</div>
              </div>
              <div>
                <label className="text-[10px] text-slate-500">Role</label>
                <select
                  className="sci-input"
                  value={selectedWell.control_type}
                  onChange={(e) => handleUpdateSelectedWell({ control_type: e.target.value })}
                >
                  {['empty', 'treatment', 'vehicle', 'positive', 'blank', 'time_zero', 'buffer_edge'].map((r) => (
                    <option key={r} value={r}>
                      {r}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="text-[10px] text-slate-500">Compound</label>
                <input
                  className="sci-input"
                  value={selectedWell.compound}
                  onChange={(e) => handleUpdateSelectedWell({ compound: e.target.value })}
                />
              </div>
              <div>
                <label className="text-[10px] text-slate-500">Conc ({selectedWell.concentration_unit})</label>
                <input
                  type="number"
                  className="sci-input"
                  value={selectedWell.concentration ?? 0}
                  onChange={(e) => handleUpdateSelectedWell({ concentration: Number(e.target.value) })}
                />
              </div>
              <div>
                <label className="text-[10px] text-slate-500">Cell Line</label>
                <input
                  className="sci-input"
                  value={selectedWell.cell_line}
                  onChange={(e) => handleUpdateSelectedWell({ cell_line: e.target.value })}
                />
              </div>
            </div>
          )}
        </div>
      )}

      {/* Validation, Solvent Safety, Seeding Mix & Liquid-Handler Exports */}
      {validation && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
          <div className="sci-card p-4 space-y-2">
            <div className="font-bold text-navybrand-800 dark:text-white">
              Solvent / DMSO Safety &amp; Cell Seeding Mix
            </div>
            <div className="grid grid-cols-2 gap-2">
              <div className="p-2.5 rounded bg-slate-50 dark:bg-slate-950">
                <div className="text-slate-500">Max Observed DMSO</div>
                <div className={`text-base font-bold font-mono ${validation.dmso_check.passed ? 'text-emerald-700' : 'text-rose-700'}`}>
                  {validation.dmso_check.max_observed_pct}% (limit {validation.dmso_check.max_allowed_pct}%)
                </div>
              </div>
              <div className="p-2.5 rounded bg-slate-50 dark:bg-slate-950">
                <div className="text-slate-500">Total Cell Suspension (+{overagePct}%)</div>
                <div className="text-base font-bold font-mono">
                  {validation.seeding_master_mix.total_suspension_mL} mL ({validation.seeding_master_mix.seeded_wells} wells)
                </div>
              </div>
              <div className="p-2.5 rounded bg-slate-50 dark:bg-slate-950">
                <div className="text-slate-500">Cell Stock Volume (at {(stockDensity / 1e5).toFixed(1)}×10⁵/mL)</div>
                <div className="font-mono font-bold">{validation.seeding_master_mix.cell_stock_volume_mL} mL</div>
              </div>
              <div className="p-2.5 rounded bg-slate-50 dark:bg-slate-950">
                <div className="text-slate-500">Fresh Media Volume</div>
                <div className="font-mono font-bold">{validation.seeding_master_mix.fresh_media_volume_mL} mL</div>
              </div>
            </div>
            {validation.warnings?.length > 0 && (
              <ul className="list-disc pl-4 text-amber-800 dark:text-amber-200 space-y-0.5">
                {validation.warnings.map((w: string, i: number) => (
                  <li key={i}>{w}</li>
                ))}
              </ul>
            )}
          </div>

          <div className="sci-card p-4 space-y-3">
            <div className="font-bold text-navybrand-800 dark:text-white">
              Liquid-Handling &amp; Plate Map Exports
            </div>
            <p className="text-slate-500">
              Export canonical CSV plate maps for OncoLab import, or transfer worklists with automated DMSO backfill equalization.
            </p>
            <div className="flex flex-wrap gap-2">
              <button type="button" onClick={() => handleExport('plate_map_csv')} className="sci-btn-secondary !text-xs">
                <Download className="w-3.5 h-3.5" /> Plate Map CSV
              </button>
              <button type="button" onClick={() => handleExport('echo_acoustic')} className="sci-btn-primary !text-xs">
                <Download className="w-3.5 h-3.5" /> Echo Acoustic Picklist CSV
              </button>
              <button type="button" onClick={() => handleExport('tecan_biomek')} className="sci-btn-secondary !text-xs">
                <Download className="w-3.5 h-3.5" /> Tecan / Biomek Worklist CSV
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

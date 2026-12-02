import React, { useState } from 'react';
import { Calculator } from 'lucide-react';
import { api } from '../api/client';
import { PlotlyChart } from '../components/PlotlyChart';

type CalcTab =
  | 'molarity'
  | 'serial_dilution'
  | 'cell_seeding'
  | 'doubling_time'
  | 'master_mix'
  | 'antibody_dilution'
  | 'compound_dispensing';

export const LabCalculatorView: React.FC<{ darkMode: boolean }> = ({ darkMode }) => {
  const [tab, setTab] = useState<CalcTab>('molarity');
  const [result, setResult] = useState<any | null>(null);
  const [err, setErr] = useState('');

  // Molarity state
  const [mw, setMw] = useState(434.46); // Olaparib MW
  const [volVal, setVolVal] = useState(1.0);
  const [concVal, setConcVal] = useState(10.0);
  const [concUnit, setConcUnit] = useState('mM');

  // Serial dilution state
  const [sdStock, setSdStock] = useState(10);
  const [sdTop, setSdTop] = useState(30);
  const [sdFold, setSdFold] = useState(3);
  const [sdPoints, setSdPoints] = useState(8);
  const [sdVol, setSdVol] = useState(300);

  // Cell seeding
  const [curDens, setCurDens] = useState(650000);
  const [cellsWell, setCellsWell] = useState(2500);
  const [nWells, setNWells] = useState(96);
  const [volWell, setVolWell] = useState(100);
  const [overage, setOverage] = useState(15);

  // Doubling time
  const [timesStr, setTimesStr] = useState('0, 24, 48, 72');
  const [countsStr, setCountsStr] = useState('25000, 48000, 94000, 185000');

  // Master mix
  const [nRxn, setNRxn] = useState(96);
  const [mmOverage, setMmOverage] = useState(10);

  // Antibody
  const [abTotalVol, setAbTotalVol] = useState(5000);
  const [abRatio1, setAbRatio1] = useState(500);
  const [abRatio2, setAbRatio2] = useState(1000);

  // Compound dispensing
  const [dispStock, setDispStock] = useState(10);
  const [dispWellVol, setDispWellVol] = useState(100);
  const [dispTargetDmso, setDispTargetDmso] = useState(0.5);
  const [dispConcsStr, setDispConcsStr] = useState('30, 10, 3.33, 1.11, 0.37, 0.12, 0.04, 0');

  const compute = async () => {
    setErr('');
    try {
      let res: any;
      if (tab === 'molarity') {
        res = await api.runCalculator('molarity', {
          molecular_weight_g_mol: mw,
          volume_value: volVal,
          volume_unit: 'mL',
          concentration_value: concVal,
          concentration_unit: concUnit,
          mass_unit: 'mg',
        });
      } else if (tab === 'serial_dilution') {
        res = await api.runCalculator('serial_dilution', {
          stock_conc: sdStock,
          stock_unit: 'mM',
          top_conc: sdTop,
          top_unit: 'uM',
          fold_factor: sdFold,
          n_points: sdPoints,
          final_volume_per_step_uL: sdVol,
        });
      } else if (tab === 'cell_seeding') {
        res = await api.runCalculator('cell_seeding', {
          current_density_per_mL: curDens,
          target_cells_per_well: cellsWell,
          n_wells: nWells,
          volume_per_well_uL: volWell,
          overage_pct: overage,
        });
      } else if (tab === 'doubling_time') {
        const times_hours = timesStr.split(',').map((s) => Number(s.trim()));
        const cell_counts = countsStr.split(',').map((s) => Number(s.trim()));
        res = await api.runCalculator('doubling_time', { times_hours, cell_counts });
      } else if (tab === 'master_mix') {
        res = await api.runCalculator('master_mix', {
          n_reactions: nRxn,
          overage_pct: mmOverage,
          components: [
            { name: '2× Assay Buffer / Master Mix', volume_per_rxn_uL: 10.0 },
            { name: 'Forward + Reverse Primer / Probe', volume_per_rxn_uL: 1.0 },
            { name: 'Nuclease-Free Water', volume_per_rxn_uL: 7.0 },
          ],
        });
      } else if (tab === 'antibody_dilution') {
        res = await api.runCalculator('antibody_dilution', {
          total_volume_uL: abTotalVol,
          antibodies: [
            { name: 'Anti-γH2AX (Mouse IgG1)', mode: 'ratio', dilution_factor: abRatio1 },
            { name: 'Anti-Cleaved Caspase-3 (Rabbit)', mode: 'ratio', dilution_factor: abRatio2 },
          ],
        });
      } else {
        const target_concs_uM = dispConcsStr.split(',').map((s) => Number(s.trim()));
        res = await api.runCalculator('compound_dispensing', {
          stock_conc_mM: dispStock,
          target_concs_uM,
          well_volume_uL: dispWellVol,
          target_dmso_pct: dispTargetDmso,
          replicates: 3,
        });
      }
      setResult(res);
    } catch (e: any) {
      setErr(e.message);
    }
  };

  return (
    <div className="space-y-4 max-w-6xl mx-auto">
      <div className="sci-card p-5 space-y-4">
        <div className="flex items-center gap-2">
          <Calculator className="w-5 h-5 text-tealbrand-600" />
          <h1 className="text-lg font-bold text-navybrand-800 dark:text-white">
            Laboratory Calculator Suite
          </h1>
        </div>
        <div className="flex flex-wrap gap-1.5">
          {(
            [
              ['molarity', 'Molarity & Mass'],
              ['serial_dilution', 'Serial Dilution'],
              ['cell_seeding', 'Cell Seeding'],
              ['doubling_time', 'Doubling Time'],
              ['master_mix', 'Master Mix'],
              ['antibody_dilution', 'Antibody Dilution'],
              ['compound_dispensing', 'Compound & DMSO'],
            ] as [CalcTab, string][]
          ).map(([k, lbl]) => (
            <button
              key={k}
              type="button"
              onClick={() => {
                setTab(k);
                setResult(null);
                setErr('');
              }}
              className={`px-3 py-1.5 rounded-lg text-xs font-medium border ${
                tab === k
                  ? 'bg-tealbrand-600 text-white border-tealbrand-600'
                  : 'bg-white dark:bg-slate-900 border-slate-200 dark:border-slate-700'
              }`}
            >
              {lbl}
            </button>
          ))}
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 text-xs pt-2">
          {tab === 'molarity' && (
            <>
              <label>
                <span className="text-slate-500">Molecular Weight (g/mol)</span>
                <input type="number" step="0.01" className="sci-input mt-1" value={mw} onChange={(e) => setMw(Number(e.target.value))} />
              </label>
              <label>
                <span className="text-slate-500">Target Volume (mL)</span>
                <input type="number" step="0.1" className="sci-input mt-1" value={volVal} onChange={(e) => setVolVal(Number(e.target.value))} />
              </label>
              <label>
                <span className="text-slate-500">Target Concentration</span>
                <input type="number" step="0.1" className="sci-input mt-1" value={concVal} onChange={(e) => setConcVal(Number(e.target.value))} />
              </label>
              <label>
                <span className="text-slate-500">Unit</span>
                <select className="sci-input mt-1" value={concUnit} onChange={(e) => setConcUnit(e.target.value)}>
                  {['M', 'mM', 'uM', 'nM'].map((u) => <option key={u} value={u}>{u}</option>)}
                </select>
              </label>
            </>
          )}
          {tab === 'serial_dilution' && (
            <>
              <label><span className="text-slate-500">Stock (mM)</span><input type="number" className="sci-input mt-1" value={sdStock} onChange={(e) => setSdStock(Number(e.target.value))} /></label>
              <label><span className="text-slate-500">Top Conc (µM)</span><input type="number" className="sci-input mt-1" value={sdTop} onChange={(e) => setSdTop(Number(e.target.value))} /></label>
              <label><span className="text-slate-500">Fold Factor</span><input type="number" step="0.5" className="sci-input mt-1" value={sdFold} onChange={(e) => setSdFold(Number(e.target.value))} /></label>
              <label><span className="text-slate-500">Points / Usable Vol (µL)</span><div className="flex gap-1 mt-1"><input type="number" className="sci-input" value={sdPoints} onChange={(e) => setSdPoints(Number(e.target.value))} /><input type="number" className="sci-input" value={sdVol} onChange={(e) => setSdVol(Number(e.target.value))} /></div></label>
            </>
          )}
          {tab === 'cell_seeding' && (
            <>
              <label><span className="text-slate-500">Stock Density (cells/mL)</span><input type="number" className="sci-input mt-1" value={curDens} onChange={(e) => setCurDens(Number(e.target.value))} /></label>
              <label><span className="text-slate-500">Cells / Well</span><input type="number" className="sci-input mt-1" value={cellsWell} onChange={(e) => setCellsWell(Number(e.target.value))} /></label>
              <label><span className="text-slate-500">Wells / Vol (µL)</span><div className="flex gap-1 mt-1"><input type="number" className="sci-input" value={nWells} onChange={(e) => setNWells(Number(e.target.value))} /><input type="number" className="sci-input" value={volWell} onChange={(e) => setVolWell(Number(e.target.value))} /></div></label>
              <label><span className="text-slate-500">Overage (%)</span><input type="number" className="sci-input mt-1" value={overage} onChange={(e) => setOverage(Number(e.target.value))} /></label>
            </>
          )}
          {tab === 'doubling_time' && (
            <>
              <label className="sm:col-span-2"><span className="text-slate-500">Time Points (hours, comma-separated)</span><input className="sci-input mt-1 font-mono" value={timesStr} onChange={(e) => setTimesStr(e.target.value)} /></label>
              <label className="sm:col-span-2"><span className="text-slate-500">Cell Counts (comma-separated)</span><input className="sci-input mt-1 font-mono" value={countsStr} onChange={(e) => setCountsStr(e.target.value)} /></label>
            </>
          )}
          {tab === 'master_mix' && (
            <>
              <label><span className="text-slate-500">Reactions (N)</span><input type="number" className="sci-input mt-1" value={nRxn} onChange={(e) => setNRxn(Number(e.target.value))} /></label>
              <label><span className="text-slate-500">Dead-Volume Overage (%)</span><input type="number" className="sci-input mt-1" value={mmOverage} onChange={(e) => setMmOverage(Number(e.target.value))} /></label>
            </>
          )}
          {tab === 'antibody_dilution' && (
            <>
              <label><span className="text-slate-500">Total Cocktail Volume (µL)</span><input type="number" className="sci-input mt-1" value={abTotalVol} onChange={(e) => setAbTotalVol(Number(e.target.value))} /></label>
              <label><span className="text-slate-500">Anti-γH2AX Ratio (1:X)</span><input type="number" className="sci-input mt-1" value={abRatio1} onChange={(e) => setAbRatio1(Number(e.target.value))} /></label>
              <label><span className="text-slate-500">Anti-Caspase-3 Ratio (1:X)</span><input type="number" className="sci-input mt-1" value={abRatio2} onChange={(e) => setAbRatio2(Number(e.target.value))} /></label>
            </>
          )}
          {tab === 'compound_dispensing' && (
            <>
              <label><span className="text-slate-500">Stock (mM)</span><input type="number" className="sci-input mt-1" value={dispStock} onChange={(e) => setDispStock(Number(e.target.value))} /></label>
              <label><span className="text-slate-500">Well Vol (µL) / Target DMSO (%)</span><div className="flex gap-1 mt-1"><input type="number" className="sci-input" value={dispWellVol} onChange={(e) => setDispWellVol(Number(e.target.value))} /><input type="number" step="0.1" className="sci-input" value={dispTargetDmso} onChange={(e) => setDispTargetDmso(Number(e.target.value))} /></div></label>
              <label className="sm:col-span-2"><span className="text-slate-500">Assay Concentrations (µM, comma-separated)</span><input className="sci-input mt-1 font-mono" value={dispConcsStr} onChange={(e) => setDispConcsStr(e.target.value)} /></label>
            </>
          )}
        </div>

        <button type="button" onClick={compute} className="sci-btn-primary !text-xs" data-testid="calc-compute-btn">
          Calculate
        </button>

        {err && <div className="p-3 rounded-lg bg-rose-50 text-rose-800 text-xs">{err}</div>}
      </div>

      {result && (
        <div className="sci-card p-5 space-y-3 text-xs">
          {result.formula && (
            <div className="font-mono text-[11px] px-3 py-1.5 rounded bg-slate-100 dark:bg-slate-950 text-tealbrand-700 dark:text-tealbrand-200">
              Formula: {result.formula}
            </div>
          )}
          {result.instruction && <div className="text-sm font-semibold">{result.instruction}</div>}
          {tab === 'doubling_time' && (
            <PlotlyChart
              darkMode={darkMode}
              height={320}
              data={[
                {
                  x: timesStr.split(',').map((s) => Number(s.trim())),
                  y: countsStr.split(',').map((s) => Number(s.trim())),
                  type: 'scatter',
                  mode: 'lines+markers',
                  line: { color: '#0F4C5C', width: 2.5 },
                  name: `Td = ${result.doubling_time_hours ?? 'N/A'} h (R²=${result.r_squared ?? '—'})`,
                },
              ]}
              layout={{
                title: `Proliferation Curve — Doubling Time: ${result.doubling_time_hours ?? 'Not growing'} h`,
                xaxis: { title: 'Time (hours)' },
                yaxis: { title: 'Cell Count', type: 'log' },
              }}
            />
          )}
          <pre className="p-3 rounded-lg bg-slate-50 dark:bg-slate-950 overflow-auto max-h-96 font-mono text-[11px]">
            {JSON.stringify(result, null, 2)}
          </pre>
        </div>
      )}
    </div>
  );
};

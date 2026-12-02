import React, { useState } from 'react';
import { Calendar, Play } from 'lucide-react';
import { api } from '../api/client';
import { PlotlyChart } from '../components/PlotlyChart';

interface ExperimentalPlannerViewProps {
  darkMode: boolean;
}

export const ExperimentalPlannerView: React.FC<ExperimentalPlannerViewProps> = ({ darkMode }) => {
  const [design, setDesign] = useState<'two_sample_t' | 'paired_t' | 'one_way_anova' | 'two_proportion'>('two_sample_t');
  const [alpha, setAlpha] = useState(0.05);
  const [targetPower, setTargetPower] = useState(0.8);
  const [effectSize, setEffectSize] = useState(1.5);
  const [nGroups, setNGroups] = useState(4);

  const [studyTitle, setStudyTitle] = useState('72h Oncology GR50 & Apoptosis Study');
  const [modality, setModality] = useState('ctg_2d_gr50');
  const [cellModel, setCellModel] = useState('MDA-MB-231');
  const [nBioReps, setNBioReps] = useState(3);

  const [powerRes, setPowerRes] = useState<any | null>(null);
  const [timelineRes, setTimelineRes] = useState<any | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const runPower = async () => {
    setLoading(true);
    setError('');
    try {
      const res = await api.plannerPower({
        design,
        alpha,
        target_power: targetPower,
        effect_size_d: effectSize,
        n_groups: nGroups,
      });
      setPowerRes(res);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  const runTimeline = async () => {
    setLoading(true);
    setError('');
    try {
      const res = await api.plannerTimeline({
        study_title: studyTitle,
        assay_modality: modality,
        cell_model: cellModel,
        n_bio_replicates: nBioReps,
      });
      setTimelineRes(res);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-5 max-w-7xl mx-auto">
      <div className="sci-card p-5">
        <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-tealbrand-600 dark:text-tealbrand-200">
          <Calendar className="w-4 h-4" />
          <span>Phase 9 · Experimental Planner</span>
        </div>
        <h1 className="text-xl font-bold text-navybrand-800 dark:text-white mt-0.5">
          Statistical Biological-Replicate Power Analysis &amp; Assay Protocol Timelines
        </h1>
        <p className="text-xs text-slate-500 dark:text-slate-400 mt-1">
          Exact SciPy non-central t / F power curves strictly scoped to independent biological replicates,
          paired with QC-gated day-by-day bench protocol schedules.
        </p>
      </div>

      {error && (
        <div className="p-3 rounded-lg bg-rose-50 dark:bg-rose-950/40 border border-rose-200 dark:border-rose-800 text-xs text-rose-700 dark:text-rose-200">
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        {/* Power Calculator */}
        <div className="sci-card p-5 space-y-4">
          <h2 className="text-sm font-bold text-navybrand-800 dark:text-white">
            1. Biological Replicate Power Analysis
          </h2>
          <div className="grid grid-cols-2 gap-3 text-xs">
            <label className="space-y-1 col-span-2">
              <span className="font-semibold text-slate-600 dark:text-slate-300">Statistical Design</span>
              <select value={design} onChange={(e) => setDesign(e.target.value as any)} className="sci-input w-full">
                <option value="two_sample_t">Two-Sample t-test (Treatment vs Vehicle)</option>
                <option value="paired_t">Paired t-test (Matched Donor / Pre-Post)</option>
                <option value="one_way_anova">One-Way ANOVA (Multi-Group Comparison)</option>
                <option value="two_proportion">Two-Proportion Test (Responder Rate)</option>
              </select>
            </label>
            <label className="space-y-1">
              <span className="font-semibold text-slate-600 dark:text-slate-300">Significance α</span>
              <input type="number" step="0.01" value={alpha} onChange={(e) => setAlpha(Number(e.target.value) || 0.05)} className="sci-input w-full" />
            </label>
            <label className="space-y-1">
              <span className="font-semibold text-slate-600 dark:text-slate-300">Target Power (1−β)</span>
              <input type="number" step="0.05" value={targetPower} onChange={(e) => setTargetPower(Number(e.target.value) || 0.8)} className="sci-input w-full" />
            </label>
            <label className="space-y-1">
              <span className="font-semibold text-slate-600 dark:text-slate-300">Effect Size (Cohen&apos;s d)</span>
              <input type="number" step="0.1" value={effectSize} onChange={(e) => setEffectSize(Number(e.target.value) || 1.5)} className="sci-input w-full" />
            </label>
            <label className="space-y-1">
              <span className="font-semibold text-slate-600 dark:text-slate-300">Groups (ANOVA)</span>
              <input type="number" min="2" max="12" value={nGroups} onChange={(e) => setNGroups(Number(e.target.value) || 4)} className="sci-input w-full" />
            </label>
          </div>
          <button type="button" onClick={runPower} disabled={loading} className="sci-btn-primary" data-testid="planner-power-btn">
            <Play className="w-4 h-4" />
            Compute Required Biological n
          </button>

          {powerRes && (
            <div className="space-y-3" data-testid="planner-power-results">
              <div className="grid grid-cols-2 gap-3">
                <div className="p-3 rounded-lg bg-tealbrand-50 dark:bg-tealbrand-950/30 border border-tealbrand-200 dark:border-tealbrand-800">
                  <div className="text-[11px] text-slate-500">Required Bio-Reps / Group</div>
                  <div className="text-2xl font-bold text-tealbrand-700 dark:text-tealbrand-200">
                    n = {powerRes.required_bio_replicates_per_group}
                  </div>
                </div>
                <div className="p-3 rounded-lg bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800">
                  <div className="text-[11px] text-slate-500">Achieved Power</div>
                  <div className="text-2xl font-bold text-navybrand-800 dark:text-white">
                    {(powerRes.achieved_power * 100).toFixed(1)}%
                  </div>
                </div>
              </div>
              <p className="text-[11px] text-slate-600 dark:text-slate-300">{powerRes.guardrail}</p>
              <PlotlyChart
                darkMode={darkMode}
                height={240}
                data={[
                  {
                    x: powerRes.power_curve.map((p: any) => p.n_per_group),
                    y: powerRes.power_curve.map((p: any) => p.power * 100),
                    type: 'scatter',
                    mode: 'lines+markers',
                    name: 'Power (%)',
                    line: { color: '#0F766E', width: 2.5 },
                  },
                ]}
                layout={{
                  xaxis: { title: 'Independent Biological Replicates (n / group)' },
                  yaxis: { title: 'Statistical Power (%)', range: [0, 105] },
                  shapes: [{ type: 'line', x0: 2, x1: 60, y0: targetPower * 100, y1: targetPower * 100, line: { color: '#DC2626', dash: 'dash' } }],
                  margin: { t: 15, r: 15, b: 45, l: 55 },
                }}
              />
            </div>
          )}
        </div>

        {/* Protocol Timeline Builder */}
        <div className="sci-card p-5 space-y-4">
          <h2 className="text-sm font-bold text-navybrand-800 dark:text-white">
            2. Assay Protocol &amp; QC Timeline Generator
          </h2>
          <div className="grid grid-cols-2 gap-3 text-xs">
            <label className="space-y-1 col-span-2">
              <span className="font-semibold text-slate-600 dark:text-slate-300">Study Title</span>
              <input type="text" value={studyTitle} onChange={(e) => setStudyTitle(e.target.value)} className="sci-input w-full" />
            </label>
            <label className="space-y-1">
              <span className="font-semibold text-slate-600 dark:text-slate-300">Assay Modality</span>
              <select value={modality} onChange={(e) => setModality(e.target.value)} className="sci-input w-full">
                <option value="ctg_2d_gr50">CTG 2D + T0 GR50</option>
                <option value="organoid_3d_ctg">3D Organoid + CTG 3D</option>
                <option value="synergy_checkerboard">Drug Synergy Checkerboard</option>
                <option value="flow_apoptosis">Flow Cytometry Apoptosis</option>
                <option value="western_protac_dc50">Western Blot PROTAC DC50</option>
                <option value="elispot_pbmc">PBMC IFN-γ ELISpot</option>
              </select>
            </label>
            <label className="space-y-1">
              <span className="font-semibold text-slate-600 dark:text-slate-300">Biological Model</span>
              <input type="text" value={cellModel} onChange={(e) => setCellModel(e.target.value)} className="sci-input w-full" />
            </label>
            <label className="space-y-1">
              <span className="font-semibold text-slate-600 dark:text-slate-300">Bio Replicates</span>
              <input type="number" min="1" max="12" value={nBioReps} onChange={(e) => setNBioReps(Number(e.target.value) || 3)} className="sci-input w-full" />
            </label>
          </div>
          <button type="button" onClick={runTimeline} disabled={loading} className="sci-btn-secondary" data-testid="planner-timeline-btn">
            <Play className="w-4 h-4" />
            Generate Protocol Timeline
          </button>

          {timelineRes && (
            <div className="space-y-2.5 text-xs" data-testid="planner-timeline-results">
              {timelineRes.steps.map((s: any, i: number) => (
                <div key={i} className="p-3 rounded-lg bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 space-y-1">
                  <div className="flex items-center justify-between font-bold text-navybrand-800 dark:text-white">
                    <span>{s.day} · {s.phase}</span>
                    <span className="font-mono text-tealbrand-600 dark:text-tealbrand-200">{s.time}</span>
                  </div>
                  <div className="text-slate-700 dark:text-slate-300">{s.action}</div>
                  <div className="text-[11px] text-emerald-700 dark:text-emerald-300">QC Gate: {s.qc_gate}</div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};

import React, { useEffect, useState } from 'react';
import {
  Database,
  Download,
  FlaskConical,
  FolderPlus,
  History,
  Plus,
  RefreshCw,
  Upload,
} from 'lucide-react';
import { api } from '../api/client';
import { VirtualizedDataTable } from '../components/VirtualizedDataTable';
import type { AnalysisRun, Dataset, Experiment, Project } from '../types/oncolab';

interface WorkspaceViewsProps {
  activeView: 'projects' | 'experiments' | 'data_library' | 'analysis_history';
  onOpenPharmacology: (opts: {
    projectId?: string;
    experimentId?: string;
    datasetId?: string;
    runId?: string;
    title?: string;
  }) => void;
  onRefreshWorkspace: () => void;
}

export const WorkspaceViews: React.FC<WorkspaceViewsProps> = ({
  activeView,
  onOpenPharmacology,
  onRefreshWorkspace,
}) => {
  const [projects, setProjects] = useState<Project[]>([]);
  const [experiments, setExperiments] = useState<Experiment[]>([]);
  const [datasets, setDatasets] = useState<Dataset[]>([]);
  const [runs, setRuns] = useState<AnalysisRun[]>([]);
  const [selectedDatasetId, setSelectedDatasetId] = useState<string>('');
  const [statusMsg, setStatusMsg] = useState<string>('');
  const [errorMsg, setErrorMsg] = useState<string>('');

  // Project creation form
  const [projName, setProjName] = useState('');
  const [projCode, setProjCode] = useState('');
  const [projLead, setProjLead] = useState('');
  const [projDesc, setProjDesc] = useState('');

  // Experiment creation form
  const [expProjId, setExpProjId] = useState('');
  const [expName, setExpName] = useState('');
  const [expScientist, setExpScientist] = useState('');
  const [expCellLine, setExpCellLine] = useState('');
  const [expTissue, setExpTissue] = useState('');
  const [expGenotype, setExpGenotype] = useState('');
  const [expPassage, setExpPassage] = useState('');
  const [expAssay, setExpAssay] = useState('CellTiter-Glo');
  const [expEndpoint, setExpEndpoint] = useState('Luminescence (RLU)');
  const [expInstrument, setExpInstrument] = useState('');
  const [expLot, setExpLot] = useState('');
  const [expNotes, setExpNotes] = useState('');

  const loadAll = async () => {
    try {
      const [pRes, eRes, dRes, rRes] = await Promise.all([
        api.listProjects(),
        api.listExperiments(),
        api.listDatasets(),
        api.listRuns(),
      ]);
      setProjects(pRes.projects);
      setExperiments(eRes.experiments);
      setDatasets(dRes.datasets);
      setRuns(rRes.runs);
      if (!expProjId && pRes.projects.length > 0) {
        setExpProjId(pRes.projects[0].id);
      }
      if (!selectedDatasetId && dRes.datasets.length > 0) {
        setSelectedDatasetId(dRes.datasets[0].id);
      }
    } catch (err: any) {
      setErrorMsg(err.message);
    }
  };

  useEffect(() => {
    loadAll();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeView]);

  const handleCreateProject = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!projName.trim()) return;
    setErrorMsg('');
    try {
      const res = await api.createProject({
        name: projName,
        code: projCode,
        lead_scientist: projLead,
        description: projDesc,
      });
      setProjName('');
      setProjCode('');
      setProjDesc('');
      setStatusMsg(`Created project ${res.project.code}: ${res.project.name}`);
      await loadAll();
      onRefreshWorkspace();
    } catch (err: any) {
      setErrorMsg(err.message);
    }
  };

  const handleImportArchive = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setErrorMsg('');
    try {
      const res = await api.importProjectArchive(file);
      setStatusMsg(`Reopened project archive: ${res.project.name} (${res.project.code})`);
      await loadAll();
      onRefreshWorkspace();
    } catch (err: any) {
      setErrorMsg(err.message);
    }
    e.target.value = '';
  };

  const handleCreateExperiment = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!expProjId || !expName.trim()) return;
    setErrorMsg('');
    try {
      const res = await api.createExperiment(expProjId, {
        name: expName,
        scientist: expScientist,
        cell_line: expCellLine,
        tissue_origin: expTissue,
        genotype: expGenotype,
        passage_number: expPassage,
        assay_type: expAssay,
        endpoint: expEndpoint,
        instrument: expInstrument,
        reagent_lot: expLot,
        notes: expNotes,
        experiment_date: new Date().toISOString().slice(0, 10),
      });
      setExpName('');
      setExpNotes('');
      setStatusMsg(`Created experiment ${res.experiment.code}: ${res.experiment.name}`);
      await loadAll();
      onRefreshWorkspace();
    } catch (err: any) {
      setErrorMsg(err.message);
    }
  };

  const handleReproduce = async (runId: string) => {
    setErrorMsg('');
    try {
      const res = await api.reproduceRun(runId);
      setStatusMsg(`Reproduced analysis as new versioned run ${res.run.id}`);
      await loadAll();
      onRefreshWorkspace();
      onOpenPharmacology({
        projectId: res.run.project_id,
        experimentId: res.run.experiment_id || undefined,
        datasetId: res.run.input_dataset_id || undefined,
        runId: res.run.id,
        title: res.run.name,
      });
    } catch (err: any) {
      setErrorMsg(err.message);
    }
  };

  return (
    <div className="space-y-5 max-w-7xl mx-auto">
      {statusMsg && (
        <div className="p-3 rounded-lg bg-emerald-50 dark:bg-emerald-950/50 border border-emerald-200 dark:border-emerald-800 text-sm text-emerald-800 dark:text-emerald-200">
          {statusMsg}
        </div>
      )}
      {errorMsg && (
        <div className="p-3 rounded-lg bg-rose-50 dark:bg-rose-950/50 border border-rose-200 dark:border-rose-800 text-sm text-rose-800 dark:text-rose-200">
          {errorMsg}
        </div>
      )}

      {activeView === 'projects' && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
          <form onSubmit={handleCreateProject} className="sci-card p-5 space-y-3 h-fit">
            <div className="flex items-center gap-2 font-semibold text-navybrand-800 dark:text-white">
              <FolderPlus className="w-4 h-4 text-tealbrand-600" />
              New Research Project
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">
                Project Name *
              </label>
              <input
                className="sci-input"
                value={projName}
                onChange={(e) => setProjName(e.target.value)}
                placeholder="e.g., KRAS-G12C Resistance Screen"
                required
                data-testid="project-name-input"
              />
            </div>
            <div className="grid grid-cols-2 gap-2">
              <div>
                <label className="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">
                  Project Code
                </label>
                <input
                  className="sci-input"
                  value={projCode}
                  onChange={(e) => setProjCode(e.target.value)}
                  placeholder="ONC-2026"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">
                  Lead Scientist
                </label>
                <input
                  className="sci-input"
                  value={projLead}
                  onChange={(e) => setProjLead(e.target.value)}
                  placeholder="Dr. A. Researcher"
                />
              </div>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">
                Description
              </label>
              <textarea
                className="sci-input"
                rows={3}
                value={projDesc}
                onChange={(e) => setProjDesc(e.target.value)}
                placeholder="Biological objective, models, and assay endpoints..."
              />
            </div>
            <button type="submit" className="sci-btn-primary w-full justify-center" data-testid="create-project-btn">
              <Plus className="w-4 h-4" /> Create Project
            </button>

            <div className="pt-3 border-t border-slate-200 dark:border-slate-800">
              <label className="sci-btn-secondary w-full justify-center cursor-pointer">
                <Upload className="w-4 h-4" /> Reopen Project Archive (.zip)
                <input type="file" accept=".zip" onChange={handleImportArchive} className="hidden" />
              </label>
            </div>
          </form>

          <div className="lg:col-span-2 sci-card p-5 space-y-3">
            <h2 className="text-base font-semibold text-navybrand-800 dark:text-white">
              Research Projects ({projects.length})
            </h2>
            {projects.length === 0 ? (
              <p className="text-sm text-slate-500 py-8 text-center">No projects created yet.</p>
            ) : (
              <div className="space-y-3">
                {projects.map((p) => (
                  <div
                    key={p.id}
                    className="p-4 rounded-lg border border-slate-200 dark:border-slate-800 flex flex-wrap items-center justify-between gap-3"
                  >
                    <div>
                      <div className="font-semibold text-slate-900 dark:text-white">
                        <span className="font-mono text-xs px-1.5 py-0.5 rounded bg-tealbrand-50 dark:bg-tealbrand-900/40 text-tealbrand-700 dark:text-tealbrand-200 mr-2">
                          {p.code}
                        </span>
                        {p.name}
                      </div>
                      <p className="text-xs text-slate-500 dark:text-slate-400 mt-1">{p.description}</p>
                      <div className="text-xs text-slate-500 mt-1">
                        {p.experiment_count ?? 0} experiments · {p.dataset_count ?? 0} datasets ·{' '}
                        {p.run_count ?? 0} runs
                      </div>
                    </div>
                    <div className="flex items-center gap-2">
                      <a
                        href={`/api/projects/${p.id}/export`}
                        className="sci-btn-secondary !text-xs"
                        download
                      >
                        <Download className="w-3.5 h-3.5" /> Export ZIP
                      </a>
                      <button
                        type="button"
                        onClick={() => onOpenPharmacology({ projectId: p.id, title: p.code })}
                        className="sci-btn-primary !text-xs"
                      >
                        Open Analyzer
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}

      {activeView === 'experiments' && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
          <form onSubmit={handleCreateExperiment} className="sci-card p-5 space-y-2.5 h-fit">
            <div className="flex items-center gap-2 font-semibold text-navybrand-800 dark:text-white">
              <FlaskConical className="w-4 h-4 text-tealbrand-600" />
              New Standardized Experiment
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">
                Project *
              </label>
              <select
                className="sci-input"
                value={expProjId}
                onChange={(e) => setExpProjId(e.target.value)}
                required
              >
                <option value="">Select project...</option>
                {projects.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.code} — {p.name}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">
                Experiment Name *
              </label>
              <input
                className="sci-input"
                value={expName}
                onChange={(e) => setExpName(e.target.value)}
                placeholder="e.g., 72h CTG Dose-Response Panel"
                required
                data-testid="experiment-name-input"
              />
            </div>
            <div className="grid grid-cols-2 gap-2">
              <input
                className="sci-input"
                value={expScientist}
                onChange={(e) => setExpScientist(e.target.value)}
                placeholder="Scientist"
              />
              <input
                className="sci-input"
                value={expCellLine}
                onChange={(e) => setExpCellLine(e.target.value)}
                placeholder="Cell Line / Organoid"
              />
              <input
                className="sci-input"
                value={expTissue}
                onChange={(e) => setExpTissue(e.target.value)}
                placeholder="Tissue Origin"
              />
              <input
                className="sci-input"
                value={expGenotype}
                onChange={(e) => setExpGenotype(e.target.value)}
                placeholder="Genotype (e.g. BRCA1-mut)"
              />
              <input
                className="sci-input"
                value={expPassage}
                onChange={(e) => setExpPassage(e.target.value)}
                placeholder="Passage # (e.g. P12)"
              />
              <input
                className="sci-input"
                value={expAssay}
                onChange={(e) => setExpAssay(e.target.value)}
                placeholder="Assay Type"
              />
              <input
                className="sci-input"
                value={expEndpoint}
                onChange={(e) => setExpEndpoint(e.target.value)}
                placeholder="Endpoint"
              />
              <input
                className="sci-input"
                value={expInstrument}
                onChange={(e) => setExpInstrument(e.target.value)}
                placeholder="Instrument"
              />
            </div>
            <input
              className="sci-input"
              value={expLot}
              onChange={(e) => setExpLot(e.target.value)}
              placeholder="Reagent Lot #"
            />
            <textarea
              className="sci-input"
              rows={2}
              value={expNotes}
              onChange={(e) => setExpNotes(e.target.value)}
              placeholder="Experimental notes..."
            />
            <button
              type="submit"
              className="sci-btn-primary w-full justify-center"
              data-testid="create-experiment-btn"
            >
              <Plus className="w-4 h-4" /> Create Experiment
            </button>
          </form>

          <div className="lg:col-span-2 sci-card p-5 space-y-3">
            <h2 className="text-base font-semibold text-navybrand-800 dark:text-white">
              Experiments ({experiments.length})
            </h2>
            <div className="space-y-2.5">
              {experiments.map((ex) => (
                <div
                  key={ex.id}
                  className="p-3.5 rounded-lg border border-slate-200 dark:border-slate-800 flex flex-wrap items-center justify-between gap-2"
                >
                  <div>
                    <div className="font-semibold text-sm text-slate-900 dark:text-white">
                      <span className="font-mono text-xs text-tealbrand-600 dark:text-tealbrand-200 mr-2">
                        {ex.code}
                      </span>
                      {ex.name}
                    </div>
                    <div className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
                      Model: {ex.cell_line || 'Unspecified'} · Assay: {ex.assay_type} ({ex.endpoint}) ·
                      Scientist: {ex.scientist || '—'} · Date: {ex.experiment_date || '—'}
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() =>
                      onOpenPharmacology({
                        projectId: ex.project_id,
                        experimentId: ex.id,
                        title: ex.name,
                      })
                    }
                    className="sci-btn-secondary !text-xs"
                  >
                    Open in Pharmacology
                  </button>
                </div>
              ))}
              {experiments.length === 0 && (
                <p className="text-sm text-slate-500 py-8 text-center">No experiments recorded yet.</p>
              )}
            </div>
          </div>
        </div>
      )}

      {activeView === 'data_library' && (
        <div className="space-y-4">
          <div className="sci-card p-5">
            <div className="flex items-center justify-between mb-3">
              <div className="flex items-center gap-2 font-semibold text-navybrand-800 dark:text-white">
                <Database className="w-4 h-4 text-tealbrand-600" />
                Parquet Data Library ({datasets.length})
              </div>
              <span className="text-xs text-slate-500">
                Original files preserved read-only with SHA-256 verification
              </span>
            </div>
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-2.5">
              {datasets.map((ds) => (
                <button
                  key={ds.id}
                  type="button"
                  onClick={() => setSelectedDatasetId(ds.id)}
                  className={`text-left p-3 rounded-lg border transition-colors ${
                    selectedDatasetId === ds.id
                      ? 'border-tealbrand-600 bg-tealbrand-50/50 dark:bg-tealbrand-900/30'
                      : 'border-slate-200 dark:border-slate-800 hover:border-slate-300'
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-xs text-slate-900 dark:text-white truncate">
                      {ds.name}
                    </span>
                    <span className="text-[10px] uppercase font-mono px-1.5 py-0.5 rounded bg-slate-100 dark:bg-slate-800">
                      {ds.dataset_type}
                    </span>
                  </div>
                  <div className="text-[11px] text-slate-500 mt-1">
                    {ds.row_count.toLocaleString()} rows × {ds.col_count} cols · {ds.original_filename}
                  </div>
                  <div className="text-[10px] font-mono text-slate-400 truncate mt-0.5">
                    SHA-256: {ds.sha256_checksum.slice(0, 16)}…
                  </div>
                </button>
              ))}
            </div>
          </div>

          {selectedDatasetId && (
            <div className="sci-card p-5 space-y-3">
              <h3 className="text-sm font-semibold text-navybrand-800 dark:text-white">
                Virtualized Parquet Table Preview
              </h3>
              <VirtualizedDataTable datasetId={selectedDatasetId} />
            </div>
          )}
        </div>
      )}

      {activeView === 'analysis_history' && (
        <div className="sci-card p-5 space-y-3">
          <div className="flex items-center gap-2 font-semibold text-navybrand-800 dark:text-white">
            <History className="w-4 h-4 text-tealbrand-600" />
            Versioned Analysis History ({runs.length})
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs border-collapse">
              <thead className="bg-slate-100 dark:bg-slate-900 border-b border-slate-200 dark:border-slate-800">
                <tr>
                  <th className="px-3 py-2">Run Name</th>
                  <th className="px-3 py-2">Module</th>
                  <th className="px-3 py-2">Normalization</th>
                  <th className="px-3 py-2">Excluded</th>
                  <th className="px-3 py-2">QC</th>
                  <th className="px-3 py-2">Version</th>
                  <th className="px-3 py-2">Created</th>
                  <th className="px-3 py-2 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {runs.map((r) => (
                  <tr key={r.id}>
                    <td className="px-3 py-2 font-semibold text-slate-900 dark:text-white">
                      {r.name}
                      <div className="font-mono text-[10px] text-slate-400">{r.id}</div>
                    </td>
                    <td className="px-3 py-2">{r.module_id}</td>
                    <td className="px-3 py-2 font-mono">{r.normalization_method}</td>
                    <td className="px-3 py-2">{r.excluded_observations.length}</td>
                    <td className="px-3 py-2 uppercase font-semibold">
                      {r.summary_metrics?.qc_status || '—'}
                    </td>
                    <td className="px-3 py-2 font-mono">v{r.software_version}</td>
                    <td className="px-3 py-2">{new Date(r.created_at).toLocaleString()}</td>
                    <td className="px-3 py-2 text-right space-x-1.5 whitespace-nowrap">
                      <button
                        type="button"
                        className="sci-btn-secondary !text-xs !py-1"
                        onClick={() =>
                          onOpenPharmacology({
                            projectId: r.project_id,
                            experimentId: r.experiment_id || undefined,
                            datasetId: r.input_dataset_id || undefined,
                            runId: r.id,
                            title: r.name,
                          })
                        }
                      >
                        Open
                      </button>
                      <button
                        type="button"
                        className="sci-btn-primary !text-xs !py-1"
                        onClick={() => handleReproduce(r.id)}
                        data-testid={`reproduce-run-${r.id}`}
                      >
                        <RefreshCw className="w-3 h-3" /> Reproduce
                      </button>
                    </td>
                  </tr>
                ))}
                {runs.length === 0 && (
                  <tr>
                    <td colSpan={8} className="px-4 py-8 text-center text-slate-400">
                      No analysis runs recorded yet.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
};

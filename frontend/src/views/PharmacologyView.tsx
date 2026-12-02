import React, { useEffect, useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  Download,
  FileSpreadsheet,
  GitMerge,
  Play,
  Redo2,
  RefreshCw,
  ShieldCheck,
  Undo2,
  Upload,
  XCircle,
} from 'lucide-react';
import { api } from '../api/client';
import { PharmacologyVisualizations } from '../components/PharmacologyVisualizations';
import { VirtualizedDataTable } from '../components/VirtualizedDataTable';
import {
  DEFAULT_PHARMACOLOGY_CONFIG,
  type AnalysisRun,
  type Dataset,
  type ExcludedObservation,
  type Experiment,
  type PharmacologyConfig,
  type Project,
} from '../types/oncolab';

const WORKFLOW_STEPS = [
  { id: 0, key: 'import', label: '1. Import Data' },
  { id: 1, key: 'define', label: '2. Define Experiment' },
  { id: 2, key: 'validate', label: '3. Validate Data' },
  { id: 3, key: 'normalize', label: '4. Normalize' },
  { id: 4, key: 'analyze', label: '5. Analyze' },
  { id: 5, key: 'qc', label: '6. Review Quality' },
  { id: 6, key: 'visualize', label: '7. Visualize' },
  { id: 7, key: 'interpret', label: '8. Interpret' },
  { id: 8, key: 'export', label: '9. Export' },
];

const STANDARD_ROLES = [
  'plate_id',
  'well',
  'compound',
  'concentration',
  'concentration_unit',
  'response',
  'control_type',
  'cell_line',
  'time_point',
  'treatment_duration',
  'biological_replicate',
  'technical_replicate',
  'batch',
  'endpoint',
];

interface PharmacologyViewProps {
  initialProjectId?: string;
  initialExperimentId?: string;
  initialDatasetId?: string;
  initialRunId?: string;
  darkMode: boolean;
  onRefreshWorkspace: () => void;
}

export const PharmacologyView: React.FC<PharmacologyViewProps> = ({
  initialProjectId,
  initialExperimentId,
  initialDatasetId,
  initialRunId,
  darkMode,
  onRefreshWorkspace,
}) => {
  const [step, setStep] = useState<number>(initialRunId ? 6 : 0);
  const [projects, setProjects] = useState<Project[]>([]);
  const [experiments, setExperiments] = useState<Experiment[]>([]);
  const [datasets, setDatasets] = useState<Dataset[]>([]);
  const [templates, setTemplates] = useState<any[]>([]);

  const [projectId, setProjectId] = useState<string>(initialProjectId || '');
  const [experimentId, setExperimentId] = useState<string>(initialExperimentId || '');
  const [assayDatasetId, setAssayDatasetId] = useState<string>(initialDatasetId || '');
  const [plateMapDatasetId, setPlateMapDatasetId] = useState<string>('');
  const [activeDataset, setActiveDataset] = useState<Dataset | null>(null);
  const [mappingDraft, setMappingDraft] = useState<Record<string, string | null>>({});

  // Config with Undo/Redo stacks
  const [config, setConfig] = useState<PharmacologyConfig>(DEFAULT_PHARMACOLOGY_CONFIG);
  const [undoStack, setUndoStack] = useState<PharmacologyConfig[]>([]);
  const [redoStack, setRedoStack] = useState<PharmacologyConfig[]>([]);
  const [runName, setRunName] = useState('Universal Pharmacology Analysis');
  const [runAsyncMode, setRunAsyncMode] = useState(false);

  // Active run & results
  const [activeRun, setActiveRun] = useState<AnalysisRun | null>(null);
  const [results, setResults] = useState<Record<string, any> | null>(null);
  const [activeJob, setActiveJob] = useState<any | null>(null);
  const [selectedOutlierRows, setSelectedOutlierRows] = useState<Record<number, string>>({});

  // Upload states
  const [isDragging, setIsDragging] = useState(false);
  const [adapterId, setAdapterId] = useState('generic_tabular');
  const [templateName, setTemplateName] = useState('');
  const [exportDpi, setExportDpi] = useState(300);

  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');

  const updateConfig = (next: PharmacologyConfig) => {
    setUndoStack((prev) => [...prev.slice(-19), config]);
    setRedoStack([]);
    setConfig(next);
  };

  const handleUndo = () => {
    if (undoStack.length === 0) return;
    const prev = undoStack[undoStack.length - 1];
    setUndoStack((s) => s.slice(0, -1));
    setRedoStack((r) => [...r, config]);
    setConfig(prev);
  };

  const handleRedo = () => {
    if (redoStack.length === 0) return;
    const next = redoStack[redoStack.length - 1];
    setRedoStack((r) => r.slice(0, -1));
    setUndoStack((u) => [...u, config]);
    setConfig(next);
  };

  const refreshContext = async (pid?: string) => {
    const targetPid = pid ?? projectId;
    const [pRes, tRes] = await Promise.all([api.listProjects(), api.listTemplates()]);
    setProjects(pRes.projects);
    setTemplates(tRes.templates);
    const chosenPid = targetPid || pRes.projects[0]?.id || '';
    if (chosenPid && chosenPid !== projectId) setProjectId(chosenPid);
    if (chosenPid) {
      const [eRes, dRes] = await Promise.all([
        api.listExperiments(chosenPid),
        api.listDatasets(chosenPid),
      ]);
      setExperiments(eRes.experiments);
      setDatasets(dRes.datasets);
      if (!experimentId && eRes.experiments[0]) setExperimentId(eRes.experiments[0].id);
    }
  };

  useEffect(() => {
    refreshContext(initialProjectId).catch((e) => setError(e.message));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (!projectId) return;
    Promise.all([api.listExperiments(projectId), api.listDatasets(projectId)])
      .then(([eRes, dRes]) => {
        setExperiments(eRes.experiments);
        setDatasets(dRes.datasets);
      })
      .catch(() => {});
  }, [projectId]);

  useEffect(() => {
    if (!initialRunId) return;
    api
      .getRun(initialRunId)
      .then((res) => {
        setActiveRun(res.run);
        setResults(res.results);
        setConfig(res.run.parameters || DEFAULT_PHARMACOLOGY_CONFIG);
        setProjectId(res.run.project_id);
        if (res.run.experiment_id) setExperimentId(res.run.experiment_id);
        if (res.run.input_dataset_id) {
          setAssayDatasetId(res.run.input_dataset_id);
          api.getDataset(res.run.input_dataset_id).then((d) => {
            setActiveDataset(d.dataset);
            setMappingDraft(d.dataset.mapping || {});
          });
        }
        setStep(6);
      })
      .catch((e) => setError(e.message));
  }, [initialRunId]);

  useEffect(() => {
    if (!assayDatasetId) return;
    const found = datasets.find((d) => d.id === assayDatasetId);
    if (found) {
      setActiveDataset(found);
      setMappingDraft(found.mapping || {});
    }
  }, [assayDatasetId, datasets]);

  // Poll async job if running
  useEffect(() => {
    if (!activeJob || !['queued', 'running'].includes(activeJob.status)) return;
    const timer = setInterval(async () => {
      try {
        const res = await api.getJob(activeJob.id);
        setActiveJob(res.job);
        if (res.job.status === 'completed' && res.job.result?.run) {
          setActiveRun(res.job.result.run);
          setResults(res.job.result.results);
          setMessage(`Background analysis completed: ${res.job.result.run.name}`);
          onRefreshWorkspace();
          setStep(5);
        } else if (res.job.status === 'failed') {
          setError(res.job.error || 'Background job failed.');
        }
      } catch {
        clearInterval(timer);
      }
    }, 500);
    return () => clearInterval(timer);
  }, [activeJob, onRefreshWorkspace]);

  const ensureProject = async (): Promise<string> => {
    if (projectId) return projectId;
    const res = await api.createProject({
      name: 'New Oncology Pharmacology Project',
      lead_scientist: 'Local Scientist',
    });
    setProjectId(res.project.id);
    onRefreshWorkspace();
    return res.project.id;
  };

  const handleFileUpload = async (file: File, datasetType: 'assay_data' | 'plate_map') => {
    setBusy(true);
    setError('');
    setMessage('');
    try {
      const pid = await ensureProject();
      const committed = await api.commitImport({
        file,
        project_id: pid,
        experiment_id: experimentId || undefined,
        dataset_name: file.name.replace(/\.[^.]+$/, ''),
        dataset_type: datasetType,
        adapter_id: adapterId,
        default_unit: config.display_unit,
      });
      await refreshContext(pid);
      if (datasetType === 'assay_data') {
        setAssayDatasetId(committed.dataset.id);
        setActiveDataset(committed.dataset);
        setMappingDraft(committed.dataset.mapping || {});
        setMessage(`Imported assay dataset "${committed.dataset.name}" (${committed.dataset.row_count} rows).`);
      } else {
        setPlateMapDatasetId(committed.dataset.id);
        setMessage(`Imported plate map "${committed.dataset.name}" (${committed.dataset.row_count} wells).`);
      }
      onRefreshWorkspace();
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleMergePlateMap = async () => {
    if (!assayDatasetId || !plateMapDatasetId) return;
    setBusy(true);
    setError('');
    try {
      const res = await api.mergePlateMap({
        assay_dataset_id: assayDatasetId,
        plate_map_dataset_id: plateMapDatasetId,
        default_unit: config.display_unit,
      });
      await refreshContext(projectId);
      setAssayDatasetId(res.dataset.id);
      setActiveDataset(res.dataset);
      setMappingDraft(res.dataset.mapping || {});
      const mr = res.dataset.validation_report?.merge_report;
      setMessage(
        `Merged plate map successfully (${mr?.matched_rows ?? res.dataset.row_count} matched rows, ${mr?.unmatched_assay_rows ?? 0} unmatched).`,
      );
      setStep(1);
      onRefreshWorkspace();
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleSaveMapping = async () => {
    if (!activeDataset) return;
    setBusy(true);
    setError('');
    try {
      const res = await api.updateDatasetMapping(activeDataset.id, mappingDraft, config.display_unit);
      setActiveDataset(res.dataset);
      setMessage('Column mappings validated and saved.');
      setStep(2);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleSaveTemplate = async () => {
    if (!templateName.trim()) return;
    try {
      await api.saveTemplate({
        name: templateName,
        adapter_id: adapterId,
        column_mapping: mappingDraft,
      });
      setTemplateName('');
      const tRes = await api.listTemplates();
      setTemplates(tRes.templates);
      setMessage('Saved reusable import template.');
    } catch (err: any) {
      setError(err.message);
    }
  };

  const handleRunAnalysis = async () => {
    if (!projectId || !activeDataset) {
      setError('Select or import a dataset before running analysis.');
      return;
    }
    setBusy(true);
    setError('');
    setMessage('');
    try {
      const res = await api.runPharmacology({
        project_id: projectId,
        experiment_id: experimentId || null,
        dataset_id: activeDataset.id,
        run_name: runName,
        config,
        run_async: runAsyncMode,
      });
      if (res.mode === 'async') {
        setActiveJob(res.job);
        setMessage(`Submitted background job ${res.job.id}...`);
      } else {
        setActiveRun(res.run);
        setResults(res.results);
        setMessage(`Analysis complete: ${res.run.name} (${res.results.curves.length} series fitted).`);
        onRefreshWorkspace();
        setStep(5);
      }
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleApplyApprovedOutliers = async () => {
    if (!activeRun || !results) return;
    const candidates: any[] = results.qc_summary?.candidate_outliers || [];
    const approved: ExcludedObservation[] = Object.entries(selectedOutlierRows).map(([rid, reason]) => {
      const hit = candidates.find((c) => Number(c.row_id) === Number(rid));
      return {
        row_id: Number(rid),
        plate_id: hit?.plate_id || '',
        well: hit?.well || '',
        compound: hit?.compound || '',
        reason: reason || 'User-approved outlier exclusion',
        approved_by_user: true,
      };
    });
    setBusy(true);
    setError('');
    try {
      const res = await api.applyOutliers(activeRun.id, approved);
      setActiveRun(res.run);
      setResults(res.results);
      updateConfig(res.run.parameters);
      setMessage(`Recorded ${approved.length} user-approved outlier exclusion(s) in new versioned run ${res.run.id}.`);
      onRefreshWorkspace();
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleLoadExampleInline = async () => {
    setBusy(true);
    setError('');
    try {
      const res = await api.loadExample();
      setProjectId(res.project.id);
      setExperimentId(res.experiment.id);
      setAssayDatasetId(res.merged_dataset.id);
      setActiveDataset(res.merged_dataset);
      setMappingDraft(res.merged_dataset.mapping || {});
      setActiveRun(res.run);
      setResults(res.results);
      setConfig(res.run.parameters);
      await refreshContext(res.project.id);
      onRefreshWorkspace();
      setMessage('Loaded synthetic MDA-MB-231 vs MCF-7 72h CellTiter-Glo oncology panel with plate map & baseline fit.');
      setStep(6);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleDownloadCustomFigure = async (fmt: 'svg' | 'pdf' | 'png' | 'tiff') => {
    if (!activeRun) return;
    const res = await fetch(`/api/pharmacology/runs/${activeRun.id}/export-figure`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        fmt,
        dpi: exportDpi,
        title: `${activeRun.name} — OncoLab Studio`,
      }),
    });
    if (!res.ok) {
      setError('Figure export failed.');
      return;
    }
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${activeRun.id}_figure_${exportDpi}dpi.${fmt}`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-4 max-w-7xl mx-auto">
      {/* 9-Step Scientific Analysis Workflow Stepper */}
      <div className="sci-card p-3 overflow-x-auto">
        <div className="flex items-center gap-1 min-w-max">
          {WORKFLOW_STEPS.map((s) => (
            <button
              key={s.id}
              type="button"
              onClick={() => setStep(s.id)}
              data-testid={`workflow-step-${s.key}`}
              className={`px-3 py-1.5 rounded-lg text-xs font-medium transition-colors whitespace-nowrap ${
                step === s.id
                  ? 'bg-tealbrand-600 text-white shadow-sm'
                  : 'text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800'
              }`}
            >
              {s.label}
            </button>
          ))}
        </div>
      </div>

      {message && (
        <div className="p-3 rounded-lg bg-emerald-50 dark:bg-emerald-950/50 border border-emerald-200 dark:border-emerald-800 text-xs text-emerald-800 dark:text-emerald-200 flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4 shrink-0" />
          <span>{message}</span>
        </div>
      )}
      {error && (
        <div className="p-3 rounded-lg bg-rose-50 dark:bg-rose-950/50 border border-rose-200 dark:border-rose-800 text-xs text-rose-800 dark:text-rose-200 flex items-center gap-2">
          <AlertTriangle className="w-4 h-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {/* STEP 1: IMPORT DATA */}
      {step === 0 && (
        <div className="space-y-4">
          <div className="sci-card p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-base font-bold text-navybrand-800 dark:text-white">
                  Step 1 — Universal Data &amp; Plate Map Import
                </h2>
                <p className="text-xs text-slate-500">
                  Import CSV, TSV, Excel (.xlsx), Parquet, or raw 96/384-well microplate matrices. Original files are preserved read-only with SHA-256 verification.
                </p>
              </div>
              <button
                type="button"
                onClick={handleLoadExampleInline}
                disabled={busy}
                className="sci-btn-secondary !text-xs"
              >
                <Play className="w-3.5 h-3.5 text-tealbrand-600" /> Load Synthetic Oncology Dataset
              </button>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-3 gap-3 text-xs">
              <div>
                <label className="block font-medium text-slate-600 dark:text-slate-400 mb-1">
                  Target Project
                </label>
                <select
                  className="sci-input"
                  value={projectId}
                  onChange={(e) => setProjectId(e.target.value)}
                >
                  <option value="">Auto-create project on upload</option>
                  {projects.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.code} — {p.name}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block font-medium text-slate-600 dark:text-slate-400 mb-1">
                  Target Experiment
                </label>
                <select
                  className="sci-input"
                  value={experimentId}
                  onChange={(e) => setExperimentId(e.target.value)}
                >
                  <option value="">Optional experiment link</option>
                  {experiments.map((ex) => (
                    <option key={ex.id} value={ex.id}>
                      {ex.code} — {ex.name}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block font-medium text-slate-600 dark:text-slate-400 mb-1">
                  Import Adapter
                </label>
                <select
                  className="sci-input"
                  value={adapterId}
                  onChange={(e) => setAdapterId(e.target.value)}
                >
                  <option value="generic_tabular">Generic Tabular (CSV / TSV / Excel / Parquet)</option>
                  <option value="microplate_matrix">Raw Microplate Matrix (8×12 / 16×24 Grid)</option>
                </select>
              </div>
            </div>

            {/* Drag-and-drop assay upload + separate plate map upload */}
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div
                onDragOver={(e) => {
                  e.preventDefault();
                  setIsDragging(true);
                }}
                onDragLeave={() => setIsDragging(false)}
                onDrop={(e) => {
                  e.preventDefault();
                  setIsDragging(false);
                  const f = e.dataTransfer.files?.[0];
                  if (f) handleFileUpload(f, 'assay_data');
                }}
                className={`p-6 rounded-xl border-2 border-dashed text-center space-y-2 transition-colors ${
                  isDragging
                    ? 'border-tealbrand-600 bg-tealbrand-50/50 dark:bg-tealbrand-900/20'
                    : 'border-slate-300 dark:border-slate-700'
                }`}
              >
                <Upload className="w-7 h-7 mx-auto text-tealbrand-600" />
                <div className="text-sm font-semibold text-slate-800 dark:text-slate-100">
                  Assay Measurements File
                </div>
                <p className="text-xs text-slate-500">
                  Drag &amp; drop CSV, TSV, Excel (.xlsx), Parquet, or raw plate matrix
                </p>
                <label className="sci-btn-primary cursor-pointer !text-xs">
                  Choose Assay File
                  <input
                    type="file"
                    accept=".csv,.tsv,.txt,.xlsx,.xls,.parquet"
                    className="hidden"
                    data-testid="assay-file-input"
                    onChange={(e) => {
                      const f = e.target.files?.[0];
                      if (f) handleFileUpload(f, 'assay_data');
                      e.target.value = '';
                    }}
                  />
                </label>
              </div>

              <div className="p-6 rounded-xl border-2 border-dashed border-slate-300 dark:border-slate-700 text-center space-y-2">
                <FileSpreadsheet className="w-7 h-7 mx-auto text-navybrand-700 dark:text-tealbrand-200" />
                <div className="text-sm font-semibold text-slate-800 dark:text-slate-100">
                  Optional Experimental Plate Map
                </div>
                <p className="text-xs text-slate-500">
                  Upload a separate plate map CSV/Excel to merge compounds, concentrations &amp; controls by well
                </p>
                <label className="sci-btn-secondary cursor-pointer !text-xs">
                  Choose Plate Map File
                  <input
                    type="file"
                    accept=".csv,.tsv,.txt,.xlsx,.xls,.parquet"
                    className="hidden"
                    data-testid="platemap-file-input"
                    onChange={(e) => {
                      const f = e.target.files?.[0];
                      if (f) handleFileUpload(f, 'plate_map');
                      e.target.value = '';
                    }}
                  />
                </label>
              </div>
            </div>

            {/* Dataset Selection & Plate Map Merge Bar */}
            {datasets.length > 0 && (
              <div className="p-4 rounded-xl bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 space-y-3">
                <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
                  <div>
                    <label className="block font-medium text-slate-600 dark:text-slate-400 mb-1">
                      Active Assay / Merged Dataset
                    </label>
                    <select
                      className="sci-input"
                      value={assayDatasetId}
                      onChange={(e) => setAssayDatasetId(e.target.value)}
                    >
                      <option value="">Select dataset...</option>
                      {datasets.map((d) => (
                        <option key={d.id} value={d.id}>
                          [{d.dataset_type}] {d.name} ({d.row_count} rows)
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="block font-medium text-slate-600 dark:text-slate-400 mb-1">
                      Plate Map to Merge (Optional)
                    </label>
                    <select
                      className="sci-input"
                      value={plateMapDatasetId}
                      onChange={(e) => setPlateMapDatasetId(e.target.value)}
                    >
                      <option value="">Select plate map...</option>
                      {datasets.map((d) => (
                        <option key={d.id} value={d.id}>
                          [{d.dataset_type}] {d.name} ({d.row_count} rows)
                        </option>
                      ))}
                    </select>
                  </div>
                </div>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <button
                    type="button"
                    onClick={handleMergePlateMap}
                    disabled={!assayDatasetId || !plateMapDatasetId || busy}
                    className="sci-btn-secondary !text-xs"
                    data-testid="merge-platemap-btn"
                  >
                    <GitMerge className="w-3.5 h-3.5 text-tealbrand-600" /> Merge Assay Data + Plate Map
                  </button>
                  <button
                    type="button"
                    onClick={() => setStep(1)}
                    disabled={!activeDataset}
                    className="sci-btn-primary !text-xs"
                  >
                    Continue to Column Mapping →
                  </button>
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {/* STEP 2: DEFINE EXPERIMENT & COLUMN MAPPING */}
      {step === 1 && (
        <div className="sci-card p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-base font-bold text-navybrand-800 dark:text-white">
                Step 2 — Review &amp; Correct Column Mappings
              </h2>
              <p className="text-xs text-slate-500">
                Dataset: <strong>{activeDataset?.name || 'None selected'}</strong>. Verify every role before validation.
              </p>
            </div>
            {templates.length > 0 && (
              <select
                className="sci-input !w-auto text-xs"
                defaultValue=""
                onChange={(e) => {
                  const tpl = templates.find((t) => t.id === e.target.value);
                  if (tpl) setMappingDraft({ ...mappingDraft, ...tpl.column_mapping });
                }}
              >
                <option value="">Apply saved import template...</option>
                {templates.map((t) => (
                  <option key={t.id} value={t.id}>
                    {t.name}
                  </option>
                ))}
              </select>
            )}
          </div>

          {!activeDataset ? (
            <p className="text-sm text-slate-500 py-6">Import or select a dataset in Step 1 first.</p>
          ) : (
            <>
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3 text-xs">
                {STANDARD_ROLES.map((role) => (
                  <div key={role}>
                    <label className="block font-medium text-slate-600 dark:text-slate-300 mb-1">
                      {role.replace(/_/g, ' ')}
                      {['compound', 'concentration', 'response'].includes(role) && (
                        <span className="text-rose-500 ml-1">*</span>
                      )}
                    </label>
                    <select
                      className="sci-input"
                      value={mappingDraft[role] || ''}
                      onChange={(e) =>
                        setMappingDraft({ ...mappingDraft, [role]: e.target.value || null })
                      }
                    >
                      <option value="">— Unmapped —</option>
                      {activeDataset.columns.map((c) => (
                        <option key={c.name} value={c.name}>
                          {c.name} ({c.dtype})
                        </option>
                      ))}
                    </select>
                  </div>
                ))}
              </div>

              <div className="flex flex-wrap items-center justify-between gap-3 pt-3 border-t border-slate-200 dark:border-slate-800">
                <div className="flex items-center gap-2">
                  <input
                    className="sci-input !w-52 text-xs"
                    value={templateName}
                    onChange={(e) => setTemplateName(e.target.value)}
                    placeholder="Save mapping as template..."
                  />
                  <button
                    type="button"
                    onClick={handleSaveTemplate}
                    disabled={!templateName.trim()}
                    className="sci-btn-secondary !text-xs"
                  >
                    Save Template
                  </button>
                </div>
                <button
                  type="button"
                  onClick={handleSaveMapping}
                  disabled={busy}
                  className="sci-btn-primary !text-xs"
                  data-testid="save-mapping-btn"
                >
                  Validate Mapping &amp; Continue →
                </button>
              </div>
            </>
          )}
        </div>
      )}

      {/* STEP 3: VALIDATE DATA */}
      {step === 2 && (
        <div className="space-y-4">
          {!activeDataset ? (
            <div className="sci-card p-6 text-sm text-slate-500">Select a dataset first.</div>
          ) : (
            <>
              <div className="sci-card p-5 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h2 className="text-base font-bold text-navybrand-800 dark:text-white">
                    Step 3 — Data Validation Report &amp; Virtualized Table
                  </h2>
                  <span
                    className={`px-2.5 py-0.5 rounded-full text-xs font-semibold uppercase ${
                      activeDataset.validation_report?.status === 'valid'
                        ? 'bg-emerald-100 text-emerald-800'
                        : activeDataset.validation_report?.status === 'errors_detected'
                          ? 'bg-rose-100 text-rose-800'
                          : 'bg-amber-100 text-amber-800'
                    }`}
                  >
                    {activeDataset.validation_report?.status || 'checked'}
                  </span>
                </div>
                <div className="grid grid-cols-2 sm:grid-cols-5 gap-2.5 text-xs">
                  <div className="p-3 rounded-lg bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800">
                    <div className="text-slate-500">Rows</div>
                    <div className="text-lg font-bold">{activeDataset.row_count.toLocaleString()}</div>
                  </div>
                  <div className="p-3 rounded-lg bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800">
                    <div className="text-slate-500">Plates</div>
                    <div className="text-lg font-bold">
                      {activeDataset.validation_report?.plates_detected?.length ?? 1}
                    </div>
                  </div>
                  <div className="p-3 rounded-lg bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800">
                    <div className="text-slate-500">Inferred Format</div>
                    <div className="text-lg font-bold">
                      {activeDataset.validation_report?.plate_format_inferred ?? 96}-well
                    </div>
                  </div>
                  <div className="p-3 rounded-lg bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800">
                    <div className="text-slate-500">Units</div>
                    <div className="text-sm font-mono font-bold mt-1">
                      {(activeDataset.validation_report?.units_detected || ['uM']).join(', ') || 'Default'}
                    </div>
                  </div>
                  <div className="p-3 rounded-lg bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800">
                    <div className="text-slate-500">Controls</div>
                    <div className="text-[11px] font-mono mt-0.5">
                      {Object.entries(activeDataset.validation_report?.control_counts || {})
                        .map(([k, v]) => `${k}:${v}`)
                        .join(' · ') || 'None'}
                    </div>
                  </div>
                </div>
                {activeDataset.validation_report?.warnings?.length > 0 && (
                  <ul className="text-xs text-amber-800 dark:text-amber-200 bg-amber-50 dark:bg-amber-950/40 p-3 rounded-lg list-disc pl-5 space-y-1">
                    {activeDataset.validation_report.warnings.map((w: string, idx: number) => (
                      <li key={idx}>{w}</li>
                    ))}
                  </ul>
                )}
                <VirtualizedDataTable datasetId={activeDataset.id} />
                <div className="flex justify-end">
                  <button
                    type="button"
                    onClick={() => setStep(3)}
                    className="sci-btn-primary !text-xs"
                  >
                    Continue to Normalization →
                  </button>
                </div>
              </div>
            </>
          )}
        </div>
      )}

      {/* STEP 4: NORMALIZE */}
      {step === 3 && (
        <div className="sci-card p-5 space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-base font-bold text-navybrand-800 dark:text-white">
                Step 4 — Data Preparation &amp; Normalization
              </h2>
              <p className="text-xs text-slate-500">
                Raw pixel/readout values are always retained untouched. Negative values and responses &gt;100% are never silently clipped.
              </p>
            </div>
            <div className="flex items-center gap-1.5">
              <button
                type="button"
                onClick={handleUndo}
                disabled={undoStack.length === 0}
                className="sci-btn-secondary !text-xs !py-1"
              >
                <Undo2 className="w-3.5 h-3.5" /> Undo
              </button>
              <button
                type="button"
                onClick={handleRedo}
                disabled={redoStack.length === 0}
                className="sci-btn-secondary !text-xs !py-1"
              >
                <Redo2 className="w-3.5 h-3.5" /> Redo
              </button>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-xs">
            <div>
              <label className="block font-medium text-slate-600 dark:text-slate-300 mb-1">
                Normalization Method
              </label>
              <select
                className="sci-input"
                value={config.normalization_method}
                onChange={(e) =>
                  updateConfig({ ...config, normalization_method: e.target.value as any })
                }
              >
                <option value="percent_viability">Percent Viability (% of Vehicle)</option>
                <option value="percent_inhibition">Percent Inhibition (100 × (1 − x/Veh))</option>
                <option value="pos_neg_control_viability">Pos/Neg Control Viability (0–100%)</option>
                <option value="pos_neg_control_inhibition">Pos/Neg Control Inhibition</option>
                <option value="nci60_percent_growth">NCI-60 Percent Growth (requires T0)</option>
                <option value="gr_value">Hafner GR Value (requires T0)</option>
                <option value="time_zero_ratio">Time-Zero Ratio (N(c) / N_T0)</option>
                <option value="fold_change">Fold Change vs Vehicle</option>
                <option value="log2_transform">Log2 Transform</option>
                <option value="log10_transform">Log10 Transform</option>
                <option value="user_baseline">User-Defined Baseline (%)</option>
                <option value="raw">Raw (Unnormalized)</option>
              </select>
            </div>
            <div>
              <label className="block font-medium text-slate-600 dark:text-slate-300 mb-1">
                Control Reference Statistic
              </label>
              <select
                className="sci-input"
                value={config.control_summary_stat}
                onChange={(e) =>
                  updateConfig({ ...config, control_summary_stat: e.target.value as any })
                }
              >
                <option value="median">Median (Robust to control outliers)</option>
                <option value="mean">Arithmetic Mean</option>
              </select>
            </div>
            <div>
              <label className="block font-medium text-slate-600 dark:text-slate-300 mb-1">
                Response Direction
              </label>
              <select
                className="sci-input"
                value={config.response_direction}
                onChange={(e) =>
                  updateConfig({ ...config, response_direction: e.target.value as any })
                }
              >
                <option value="auto">Auto-detect (Scale-aware)</option>
                <option value="decreasing">Decreasing (Inhibition / Viability IC50)</option>
                <option value="increasing">Increasing (Activation / Biomarker EC50)</option>
              </select>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-5 text-xs">
            <label className="inline-flex items-center gap-2">
              <input
                type="checkbox"
                checked={config.subtract_blank}
                onChange={(e) => updateConfig({ ...config, subtract_blank: e.target.checked })}
              />
              Subtract Blank / Media Background prior to normalization
            </label>
            <label className="inline-flex items-center gap-2">
              <input
                type="checkbox"
                checked={config.plate_specific_normalization}
                onChange={(e) =>
                  updateConfig({ ...config, plate_specific_normalization: e.target.checked })
                }
              />
              Plate-specific control normalization
            </label>
            {config.normalization_method === 'user_baseline' && (
              <label className="inline-flex items-center gap-2">
                <span>User Baseline:</span>
                <input
                  type="number"
                  className="sci-input !w-28"
                  value={config.user_baseline_value ?? ''}
                  onChange={(e) =>
                    updateConfig({
                      ...config,
                      user_baseline_value: e.target.value ? Number(e.target.value) : null,
                    })
                  }
                />
              </label>
            )}
          </div>

          <div className="flex justify-end">
            <button type="button" onClick={() => setStep(4)} className="sci-btn-primary !text-xs">
              Continue to Curve Fitting &amp; Analysis →
            </button>
          </div>
        </div>
      )}

      {/* STEP 5: ANALYZE */}
      {step === 4 && (
        <div className="sci-card p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-base font-bold text-navybrand-800 dark:text-white">
                Step 5 — Dose-Response Curve Fitting &amp; Pharmacology Engine
              </h2>
              <p className="text-xs text-slate-500">
                Multi-start Trust Region Reflective regression with AICc model comparison, biological-replicate statistics, and strict T0-gated GI50/GR50.
              </p>
            </div>
            <div className="flex items-center gap-1.5">
              <button
                type="button"
                onClick={handleUndo}
                disabled={undoStack.length === 0}
                className="sci-btn-secondary !text-xs !py-1"
              >
                <Undo2 className="w-3.5 h-3.5" /> Undo
              </button>
              <button
                type="button"
                onClick={handleRedo}
                disabled={redoStack.length === 0}
                className="sci-btn-secondary !text-xs !py-1"
              >
                <Redo2 className="w-3.5 h-3.5" /> Redo
              </button>
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 text-xs">
            <div>
              <label className="block font-medium text-slate-600 dark:text-slate-300 mb-1">
                Analysis Run Name
              </label>
              <input
                className="sci-input"
                value={runName}
                onChange={(e) => setRunName(e.target.value)}
              />
            </div>
            <div>
              <label className="block font-medium text-slate-600 dark:text-slate-300 mb-1">
                Logistic Model
              </label>
              <select
                className="sci-input"
                value={config.model_type}
                onChange={(e) => updateConfig({ ...config, model_type: e.target.value as any })}
              >
                <option value="4pl">4-Parameter Logistic (4PL)</option>
                <option value="3pl">3-Parameter Logistic (3PL, Hill=1)</option>
                <option value="5pl">5-Parameter Asymmetric (5PL Richards)</option>
                <option value="auto">Auto Select (AICc justified)</option>
              </select>
            </div>
            <div>
              <label className="block font-medium text-slate-600 dark:text-slate-300 mb-1">
                Weighting
              </label>
              <select
                className="sci-input"
                value={config.weighting}
                onChange={(e) => updateConfig({ ...config, weighting: e.target.value as any })}
              >
                <option value="none">Uniform (Unweighted)</option>
                <option value="1_over_y">1 / |Y|</option>
                <option value="1_over_y2">1 / Y²</option>
                <option value="1_over_sd2">1 / SD² (Replicate Variance)</option>
              </select>
            </div>
            <div>
              <label className="block font-medium text-slate-600 dark:text-slate-300 mb-1">
                Robust Regression Loss
              </label>
              <select
                className="sci-input"
                value={config.robust_loss}
                onChange={(e) => updateConfig({ ...config, robust_loss: e.target.value as any })}
              >
                <option value="linear">Standard Least Squares (OLS)</option>
                <option value="soft_l1">Soft-L1 (Outlier Robust)</option>
                <option value="huber">Huber Loss</option>
                <option value="cauchy">Cauchy Loss (Heavy Outliers)</option>
              </select>
            </div>
            <div>
              <label className="block font-medium text-slate-600 dark:text-slate-300 mb-1">
                Hill Slope Bounds [Min, Max]
              </label>
              <div className="flex gap-1.5">
                <input
                  type="number"
                  step="0.1"
                  className="sci-input"
                  value={config.hill_bounds[0]}
                  onChange={(e) =>
                    updateConfig({
                      ...config,
                      hill_bounds: [Number(e.target.value), config.hill_bounds[1]],
                    })
                  }
                />
                <input
                  type="number"
                  step="0.1"
                  className="sci-input"
                  value={config.hill_bounds[1]}
                  onChange={(e) =>
                    updateConfig({
                      ...config,
                      hill_bounds: [config.hill_bounds[0], Number(e.target.value)],
                    })
                  }
                />
              </div>
            </div>
            <div>
              <label className="block font-medium text-slate-600 dark:text-slate-300 mb-1">
                Display Concentration Unit
              </label>
              <select
                className="sci-input"
                value={config.display_unit}
                onChange={(e) => updateConfig({ ...config, display_unit: e.target.value })}
              >
                {['M', 'mM', 'uM', 'nM', 'pM', 'fM'].map((u) => (
                  <option key={u} value={u}>
                    {u}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block font-medium text-slate-600 dark:text-slate-300 mb-1">
                Bio-Replicate Bootstrap Resamples
              </label>
              <input
                type="number"
                min={0}
                max={500}
                className="sci-input"
                value={config.bootstrap_n}
                onChange={(e) => updateConfig({ ...config, bootstrap_n: Number(e.target.value) })}
              />
            </div>
            <div className="flex flex-col justify-end gap-1.5">
              <label className="inline-flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={config.fit_individual_biological_replicates}
                  onChange={(e) =>
                    updateConfig({
                      ...config,
                      fit_individual_biological_replicates: e.target.checked,
                    })
                  }
                />
                Fit individual biological replicates
              </label>
              <label className="inline-flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={runAsyncMode}
                  onChange={(e) => setRunAsyncMode(e.target.checked)}
                />
                Run as async background job
              </label>
            </div>
          </div>

          {activeJob && ['queued', 'running'].includes(activeJob.status) && (
            <div className="p-3.5 rounded-lg bg-tealbrand-50 dark:bg-tealbrand-900/30 border border-tealbrand-200 dark:border-tealbrand-700 space-y-2">
              <div className="flex items-center justify-between text-xs">
                <span className="font-semibold text-tealbrand-700 dark:text-tealbrand-200">
                  Background Job {activeJob.id}: {activeJob.stage} ({Math.round(activeJob.progress)}%)
                </span>
                <button
                  type="button"
                  onClick={() => api.cancelJob(activeJob.id).then((r) => setActiveJob(r.job))}
                  className="inline-flex items-center gap-1 text-rose-700 font-medium"
                >
                  <XCircle className="w-3.5 h-3.5" /> Cancel
                </button>
              </div>
              <div className="w-full bg-slate-200 dark:bg-slate-800 h-2 rounded-full overflow-hidden">
                <div
                  className="bg-tealbrand-600 h-full transition-all"
                  style={{ width: `${activeJob.progress}%` }}
                />
              </div>
            </div>
          )}

          <div className="flex items-center justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={handleRunAnalysis}
              disabled={busy || !activeDataset}
              className="sci-btn-primary"
              data-testid="run-pharmacology-btn"
            >
              <Play className="w-4 h-4" />
              {busy ? 'Running Pharmacology Engine...' : 'Run Dose-Response Analysis'}
            </button>
          </div>
        </div>
      )}

      {/* STEP 6: REVIEW QUALITY */}
      {step === 5 && (
        <div className="space-y-4">
          {!results ? (
            <div className="sci-card p-6 text-sm text-slate-500">
              Run an analysis in Step 5 to inspect Assay Quality Control metrics.
            </div>
          ) : (
            <>
              <div className="sci-card p-5 space-y-3">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2 font-bold text-navybrand-800 dark:text-white">
                    <ShieldCheck className="w-5 h-5 text-tealbrand-600" />
                    Step 6 — Plate &amp; Assay Quality Control
                  </div>
                  <span
                    className={`px-2.5 py-0.5 rounded-full text-xs font-semibold uppercase ${
                      results.qc_summary?.overall_status === 'pass'
                        ? 'bg-emerald-100 text-emerald-800'
                        : results.qc_summary?.overall_status === 'fail'
                          ? 'bg-rose-100 text-rose-800'
                          : 'bg-amber-100 text-amber-800'
                    }`}
                  >
                    Overall QC: {results.qc_summary?.overall_status}
                  </span>
                </div>

                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs border-collapse">
                    <thead className="bg-slate-100 dark:bg-slate-900 border-b border-slate-200 dark:border-slate-800">
                      <tr>
                        <th className="px-3 py-2">Plate ID</th>
                        <th className="px-3 py-2">Z&apos;</th>
                        <th className="px-3 py-2">Robust Z&apos;</th>
                        <th className="px-3 py-2">SSMD</th>
                        <th className="px-3 py-2">Veh %CV</th>
                        <th className="px-3 py-2">S/B</th>
                        <th className="px-3 py-2">Edge Effect</th>
                        <th className="px-3 py-2">Status / Flags</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                      {(results.qc_summary?.plates || []).map((p: any) => (
                        <tr key={p.plate_id}>
                          <td className="px-3 py-2 font-mono font-semibold">{p.plate_id}</td>
                          <td className="px-3 py-2 font-mono">{p.z_prime ?? '—'}</td>
                          <td className="px-3 py-2 font-mono">{p.robust_z_prime ?? '—'}</td>
                          <td className="px-3 py-2 font-mono">{p.ssmd ?? '—'}</td>
                          <td className="px-3 py-2 font-mono">
                            {p.cv_vehicle_pct != null ? `${p.cv_vehicle_pct}%` : '—'}
                          </td>
                          <td className="px-3 py-2 font-mono">{p.signal_to_background ?? '—'}</td>
                          <td className="px-3 py-2">
                            {p.edge_effect?.evaluated
                              ? p.edge_effect.detected
                                ? `Detected (${p.edge_effect.percent_difference}%, p=${p.edge_effect.p_value})`
                                : `None (${p.edge_effect.percent_difference}%)`
                              : 'N/A'}
                          </td>
                          <td className="px-3 py-2">
                            <span className="uppercase font-semibold mr-2">{p.qc_status}</span>
                            <span className="text-slate-500">{(p.flags || []).join(', ')}</span>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>

              {/* Candidate Outliers Panel — Explicit User Approval Required */}
              <div className="sci-card p-5 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h3 className="text-sm font-bold text-navybrand-800 dark:text-white">
                      Candidate Outliers (Never Excluded Automatically)
                    </h3>
                    <p className="text-xs text-slate-500">
                      Review flagged wells below. Check boxes only for observations you explicitly approve to exclude; all approvals are logged in the versioned audit trail.
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={handleApplyApprovedOutliers}
                    disabled={Object.keys(selectedOutlierRows).length === 0 || busy}
                    className="sci-btn-primary !text-xs"
                  >
                    Apply User-Approved Exclusions &amp; Refit ({Object.keys(selectedOutlierRows).length})
                  </button>
                </div>

                {(results.qc_summary?.candidate_outliers || []).length === 0 ? (
                  <p className="text-xs text-emerald-700 dark:text-emerald-300">
                    No candidate outlier wells detected by replicate modified Z-score or curve-fit standardized residuals.
                  </p>
                ) : (
                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-xs border-collapse">
                      <thead className="bg-slate-100 dark:bg-slate-900">
                        <tr>
                          <th className="px-3 py-2">Approve Exclude</th>
                          <th className="px-3 py-2">Plate / Well</th>
                          <th className="px-3 py-2">Compound</th>
                          <th className="px-3 py-2">Normalized</th>
                          <th className="px-3 py-2">Method / Score</th>
                          <th className="px-3 py-2">Reason</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                        {results.qc_summary.candidate_outliers.map((o: any) => {
                          const checked = o.row_id in selectedOutlierRows;
                          return (
                            <tr key={o.row_id}>
                              <td className="px-3 py-2">
                                <input
                                  type="checkbox"
                                  checked={checked}
                                  onChange={(e) => {
                                    const next = { ...selectedOutlierRows };
                                    if (e.target.checked) {
                                      next[o.row_id] = 'Dispensing/readout outlier approved by scientist';
                                    } else {
                                      delete next[o.row_id];
                                    }
                                    setSelectedOutlierRows(next);
                                  }}
                                />
                              </td>
                              <td className="px-3 py-2 font-mono">
                                {o.plate_id}:{o.well}
                              </td>
                              <td className="px-3 py-2">{o.compound}</td>
                              <td className="px-3 py-2 font-mono">{o.normalized_response}</td>
                              <td className="px-3 py-2 font-mono">
                                {o.method} ({o.modified_z_score ?? o.standardized_residual})
                              </td>
                              <td className="px-3 py-2">
                                <input
                                  className="sci-input !py-1 !text-xs"
                                  disabled={!checked}
                                  value={selectedOutlierRows[o.row_id] || ''}
                                  onChange={(e) =>
                                    setSelectedOutlierRows({
                                      ...selectedOutlierRows,
                                      [o.row_id]: e.target.value,
                                    })
                                  }
                                />
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                )}
                <div className="flex justify-end">
                  <button type="button" onClick={() => setStep(6)} className="sci-btn-primary !text-xs">
                    Continue to Interactive Visualizations →
                  </button>
                </div>
              </div>
            </>
          )}
        </div>
      )}

      {/* STEP 7: VISUALIZE */}
      {step === 6 && (
        <div>
          {!results ? (
            <div className="sci-card p-6 text-sm text-slate-500">
              Run an analysis or load the synthetic oncology example to explore interactive Plotly visualizations.
            </div>
          ) : (
            <PharmacologyVisualizations results={results} darkMode={darkMode} />
          )}
        </div>
      )}

      {/* STEP 8: INTERPRET */}
      {step === 7 && (
        <div className="space-y-4">
          {!results ? (
            <div className="sci-card p-6 text-sm text-slate-500">Run an analysis first.</div>
          ) : (
            <>
              <div className="sci-card p-5 space-y-3">
                <h2 className="text-base font-bold text-navybrand-800 dark:text-white">
                  Step 8 — Quantitative Pharmacology Metrics &amp; Compound Ranking
                </h2>
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs border-collapse" data-testid="ranking-table">
                    <thead className="bg-slate-100 dark:bg-slate-900 border-b border-slate-200 dark:border-slate-800">
                      <tr>
                        <th className="px-2.5 py-2">Compound</th>
                        <th className="px-2.5 py-2">Cell Line</th>
                        <th className="px-2.5 py-2">Model</th>
                        <th className="px-2.5 py-2">Rel IC50/EC50</th>
                        <th className="px-2.5 py-2">Abs IC50</th>
                        <th className="px-2.5 py-2">pIC50</th>
                        <th className="px-2.5 py-2">Emax (Obs / Asym)</th>
                        <th className="px-2.5 py-2">GI50</th>
                        <th className="px-2.5 py-2">TGI / LC50</th>
                        <th className="px-2.5 py-2">Gmax%</th>
                        <th className="px-2.5 py-2">GR50</th>
                        <th className="px-2.5 py-2">GRmax / GRinf</th>
                        <th className="px-2.5 py-2">Norm AUC</th>
                        <th className="px-2.5 py-2">Hill / R²</th>
                        <th className="px-2.5 py-2">Flags</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                      {(results.ranking_table || []).map((r: any) => (
                        <tr key={r.series_id} className="hover:bg-slate-50 dark:hover:bg-slate-800/40">
                          <td className="px-2.5 py-2 font-semibold text-navybrand-800 dark:text-white whitespace-nowrap">
                            {r.compound}
                          </td>
                          <td className="px-2.5 py-2 whitespace-nowrap">{r.cell_line}</td>
                          <td className="px-2.5 py-2 font-mono">{r.model}</td>
                          <td className="px-2.5 py-2 font-mono font-semibold text-tealbrand-700 dark:text-tealbrand-200 whitespace-nowrap">
                            {r.relative_potency_display}
                          </td>
                          <td className="px-2.5 py-2 font-mono whitespace-nowrap">
                            {r.absolute_ic50_display}
                          </td>
                          <td className="px-2.5 py-2 font-mono">{r.p_metric ?? '—'}</td>
                          <td className="px-2.5 py-2 font-mono whitespace-nowrap">
                            {r.emax_observed != null ? Number(r.emax_observed).toFixed(1) : '—'} /{' '}
                            {r.emax_asymptotic != null ? Number(r.emax_asymptotic).toFixed(1) : '—'}
                          </td>
                          <td className="px-2.5 py-2 font-mono whitespace-nowrap">{r.gi50_display}</td>
                          <td className="px-2.5 py-2 font-mono whitespace-nowrap">
                            {r.tgi_display} / {r.lc50_display}
                          </td>
                          <td className="px-2.5 py-2 font-mono">
                            {r.gmax_pct != null ? `${Number(r.gmax_pct).toFixed(1)}%` : '—'}
                          </td>
                          <td className="px-2.5 py-2 font-mono whitespace-nowrap">{r.gr50_display}</td>
                          <td className="px-2.5 py-2 font-mono whitespace-nowrap">
                            {r.grmax_observed ?? '—'} / {r.grinf ?? '—'}
                          </td>
                          <td className="px-2.5 py-2 font-mono">
                            {r.auc_normalized != null ? Number(r.auc_normalized).toFixed(1) : '—'}
                          </td>
                          <td className="px-2.5 py-2 font-mono whitespace-nowrap">
                            {r.hill_slope ?? '—'} / {r.r_squared ?? '—'}
                          </td>
                          <td className="px-2.5 py-2 text-[11px] text-amber-700 dark:text-amber-300">
                            {(r.flags || []).join(', ') || 'OK'}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>

              {/* 4-Tier Structured Evidence Separation */}
              {results.structured_summary && (
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
                  <div className="sci-card p-4 space-y-1.5">
                    <div className="font-bold text-navybrand-800 dark:text-white">
                      1. Observed Experimental Evidence
                    </div>
                    <ul className="list-disc pl-4 space-y-1 text-slate-600 dark:text-slate-300">
                      {results.structured_summary.observed_experimental_evidence.map(
                        (s: string, i: number) => (
                          <li key={i}>{s}</li>
                        ),
                      )}
                    </ul>
                  </div>
                  <div className="sci-card p-4 space-y-1.5">
                    <div className="font-bold text-tealbrand-700 dark:text-tealbrand-200">
                      2. Computationally Derived Results
                    </div>
                    <ul className="list-disc pl-4 space-y-1 text-slate-600 dark:text-slate-300">
                      {results.structured_summary.computationally_derived_results.map(
                        (s: string, i: number) => (
                          <li key={i}>{s}</li>
                        ),
                      )}
                    </ul>
                  </div>
                </div>
              )}

              {/* Mathematical Formula Transparency Drawer */}
              <details className="sci-card p-4 text-xs">
                <summary className="cursor-pointer font-semibold text-navybrand-800 dark:text-white">
                  Transparent Mathematical Definitions (3PL, 4PL, 5PL, Absolute vs Relative IC50, GI50, TGI, LC50, Gmax, GR50, Z&apos;, SSMD)
                </summary>
                <div className="mt-3 space-y-2 text-slate-600 dark:text-slate-300">
                  {Object.entries(results.metric_definitions || {}).map(([k, v]) => (
                    <div key={k} className="p-2 rounded bg-slate-50 dark:bg-slate-950">
                      <span className="font-mono font-semibold text-tealbrand-700 dark:text-tealbrand-200">
                        {k}:
                      </span>{' '}
                      {String(v)}
                    </div>
                  ))}
                </div>
              </details>
            </>
          )}
        </div>
      )}

      {/* STEP 9: EXPORT */}
      {step === 8 && (
        <div className="sci-card p-5 space-y-4">
          <h2 className="text-base font-bold text-navybrand-800 dark:text-white">
            Step 9 — Export Tables, Publication Figures &amp; Reproducible Archives
          </h2>
          {!activeRun ? (
            <p className="text-sm text-slate-500">Complete an analysis run first to enable exports.</p>
          ) : (
            <div className="space-y-4">
              <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-2.5">
                {[
                  { fmt: 'xlsx', label: 'Excel Workbook (.xlsx)' },
                  { fmt: 'csv', label: 'Metrics CSV' },
                  { fmt: 'parquet', label: 'Normalized Parquet' },
                  { fmt: 'json', label: 'JSON Repro Manifest' },
                  { fmt: 'methods', label: 'Methods Summary (.md)' },
                ].map((item) => (
                  <a
                    key={item.fmt}
                    href={`/api/pharmacology/runs/${activeRun.id}/export/${item.fmt}`}
                    download
                    className="sci-btn-secondary justify-center !text-xs !py-2.5"
                    data-testid={`export-${item.fmt}`}
                  >
                    <Download className="w-3.5 h-3.5 text-tealbrand-600" /> {item.label}
                  </a>
                ))}
              </div>

              <div className="p-4 rounded-xl bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-xs font-semibold text-navybrand-800 dark:text-white">
                    Publication-Resolution Figure Exports
                  </span>
                  <label className="flex items-center gap-2 text-xs">
                    <span>Resolution (DPI):</span>
                    <select
                      className="sci-input !w-28"
                      value={exportDpi}
                      onChange={(e) => setExportDpi(Number(e.target.value))}
                    >
                      <option value={150}>150 DPI</option>
                      <option value={300}>300 DPI (Journal)</option>
                      <option value={600}>600 DPI (Print)</option>
                    </select>
                  </label>
                </div>
                <div className="flex flex-wrap gap-2">
                  {(['svg', 'pdf', 'png', 'tiff'] as const).map((fmt) => (
                    <button
                      key={fmt}
                      type="button"
                      onClick={() => handleDownloadCustomFigure(fmt)}
                      className="sci-btn-primary !text-xs"
                      data-testid={`export-fig-${fmt}`}
                    >
                      <Download className="w-3.5 h-3.5" /> Export {fmt.toUpperCase()} ({exportDpi} DPI)
                    </button>
                  ))}
                </div>
              </div>

              <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-slate-200 dark:border-slate-800">
                <a
                  href={`/api/projects/${activeRun.project_id}/export`}
                  download
                  className="sci-btn-secondary !text-xs"
                  data-testid="export-project-zip"
                >
                  <Download className="w-3.5 h-3.5" /> Export Self-Contained Project Archive (.zip)
                </a>
                <button
                  type="button"
                  onClick={async () => {
                    const rep = await api.reproduceRun(activeRun.id);
                    setActiveRun(rep.run);
                    setResults(rep.results);
                    setMessage(`Reproduced run ${activeRun.id} → new verified run ${rep.run.id}`);
                    onRefreshWorkspace();
                  }}
                  className="sci-btn-secondary !text-xs"
                  data-testid="reproduce-current-run-btn"
                >
                  <RefreshCw className="w-3.5 h-3.5" /> Reproduce Run Using Recorded Parameters
                </button>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
};

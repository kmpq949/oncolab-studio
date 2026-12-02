import type {
  AnalysisRun,
  Dataset,
  ExcludedObservation,
  Experiment,
  ModuleDescriptor,
  PharmacologyConfig,
  Project,
} from '../types/oncolab';

async function apiJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, init);
  if (!res.ok) {
    let msg = `HTTP ${res.status}`;
    try {
      const data = await res.json();
      msg = data.detail || JSON.stringify(data);
    } catch {
      msg = await res.text();
    }
    throw new Error(msg);
  }
  return res.json() as Promise<T>;
}

export const api = {
  health: () => apiJson<Record<string, any>>('/api/health'),
  systemInfo: () => apiJson<Record<string, any>>('/api/system/info'),
  getSettings: () => apiJson<Record<string, any>>('/api/settings'),
  updateSettings: (patch: Record<string, any>) =>
    apiJson<Record<string, any>>('/api/settings', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(patch),
    }),
  getLogs: (limit = 100) => apiJson<{ entries: any[] }>(`/api/logs?limit=${limit}`),
  getAiStatus: () => apiJson<Record<string, any>>('/api/ai/status'),
  getModules: () => apiJson<{ modules: ModuleDescriptor[] }>('/api/modules'),
  workspaceSummary: () =>
    apiJson<{
      counts: Record<string, number>;
      recent_projects: Project[];
      recent_runs: AnalysisRun[];
      modules: ModuleDescriptor[];
    }>('/api/workspace/summary'),

  // Projects & Experiments
  listProjects: () => apiJson<{ projects: Project[] }>('/api/projects'),
  createProject: (body: { name: string; code?: string; description?: string; lead_scientist?: string }) =>
    apiJson<{ project: Project }>('/api/projects', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }),
  getProject: (id: string) => apiJson<{ project: Project }>(`/api/projects/${id}`),
  importProjectArchive: (file: File) => {
    const fd = new FormData();
    fd.append('file', file);
    return apiJson<{ project: Project }>('/api/projects/import-archive', { method: 'POST', body: fd });
  },
  listExperiments: (projectId?: string) =>
    apiJson<{ experiments: Experiment[] }>(
      projectId ? `/api/projects/${projectId}/experiments` : '/api/experiments',
    ),
  createExperiment: (projectId: string, body: Record<string, any>) =>
    apiJson<{ experiment: Experiment }>(`/api/projects/${projectId}/experiments`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }),
  getExperiment: (id: string) => apiJson<{ experiment: Experiment }>(`/api/experiments/${id}`),
  listAudit: (projectId?: string) =>
    apiJson<{ events: any[] }>(projectId ? `/api/audit?project_id=${projectId}` : '/api/audit'),

  // Import & Datasets
  getAdapters: () => apiJson<{ adapters: any[]; standard_roles: string[] }>('/api/import/adapters'),
  previewImport: (file: File, adapterId = 'generic_tabular', defaultUnit = 'uM') => {
    const fd = new FormData();
    fd.append('file', file);
    fd.append('adapter_id', adapterId);
    fd.append('default_unit', defaultUnit);
    return apiJson<Record<string, any>>('/api/import/preview', { method: 'POST', body: fd });
  },
  commitImport: (params: {
    file: File;
    project_id: string;
    experiment_id?: string;
    dataset_name?: string;
    dataset_type?: string;
    adapter_id?: string;
    mapping?: Record<string, string | null>;
    default_unit?: string;
  }) => {
    const fd = new FormData();
    fd.append('file', params.file);
    fd.append('project_id', params.project_id);
    if (params.experiment_id) fd.append('experiment_id', params.experiment_id);
    fd.append('dataset_name', params.dataset_name || params.file.name);
    fd.append('dataset_type', params.dataset_type || 'assay_data');
    fd.append('adapter_id', params.adapter_id || 'generic_tabular');
    fd.append('mapping_json', JSON.stringify(params.mapping || {}));
    fd.append('default_unit', params.default_unit || 'uM');
    return apiJson<{ dataset: Dataset }>('/api/import/commit', { method: 'POST', body: fd });
  },
  mergePlateMap: (body: {
    assay_dataset_id: string;
    plate_map_dataset_id: string;
    merged_name?: string;
    default_unit?: string;
  }) =>
    apiJson<{ dataset: Dataset }>('/api/import/merge-plate-map', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }),
  listTemplates: () => apiJson<{ templates: any[] }>('/api/import/templates'),
  saveTemplate: (body: {
    name: string;
    adapter_id: string;
    description?: string;
    column_mapping: Record<string, string | null>;
  }) =>
    apiJson<{ template: any }>('/api/import/templates', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }),
  listDatasets: (projectId?: string, experimentId?: string) => {
    const q = new URLSearchParams();
    if (projectId) q.set('project_id', projectId);
    if (experimentId) q.set('experiment_id', experimentId);
    const qs = q.toString();
    return apiJson<{ datasets: Dataset[] }>(`/api/datasets${qs ? `?${qs}` : ''}`);
  },
  getDataset: (id: string) => apiJson<{ dataset: Dataset }>(`/api/datasets/${id}`),
  updateDatasetMapping: (id: string, mapping: Record<string, string | null>, defaultUnit = 'uM') =>
    apiJson<{ dataset: Dataset }>(`/api/datasets/${id}/mapping`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ mapping, default_unit: defaultUnit }),
    }),
  queryDatasetRows: (
    id: string,
    opts: { offset?: number; limit?: number; search?: string; sort_by?: string; sort_dir?: string } = {},
  ) => {
    const q = new URLSearchParams();
    q.set('offset', String(opts.offset ?? 0));
    q.set('limit', String(opts.limit ?? 100));
    if (opts.search) q.set('search', opts.search);
    if (opts.sort_by) q.set('sort_by', opts.sort_by);
    if (opts.sort_dir) q.set('sort_dir', opts.sort_dir);
    return apiJson<{
      total_rows: number;
      filtered_rows: number;
      offset: number;
      limit: number;
      columns: string[];
      rows: Record<string, any>[];
    }>(`/api/datasets/${id}/rows?${q.toString()}`);
  },

  // Pharmacology Module
  loadExample: () =>
    apiJson<{
      project: Project;
      experiment: Experiment;
      assay_dataset: Dataset;
      plate_map_dataset: Dataset;
      merged_dataset: Dataset;
      run: AnalysisRun;
      results: Record<string, any>;
    }>('/api/pharmacology/load-example', { method: 'POST' }),
  runPharmacology: (body: {
    project_id: string;
    experiment_id?: string | null;
    dataset_id: string;
    run_name: string;
    config: PharmacologyConfig;
    run_async?: boolean;
  }) =>
    apiJson<any>('/api/pharmacology/run', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }),
  listRuns: (projectId?: string) =>
    apiJson<{ runs: AnalysisRun[] }>(
      projectId ? `/api/pharmacology/runs?project_id=${projectId}` : '/api/pharmacology/runs',
    ),
  getRun: (runId: string) =>
    apiJson<{ run: AnalysisRun; results: Record<string, any> }>(`/api/pharmacology/runs/${runId}`),
  reproduceRun: (runId: string) =>
    apiJson<{ original_run_id: string; run: AnalysisRun; results: Record<string, any> }>(
      `/api/pharmacology/runs/${runId}/reproduce`,
      { method: 'POST' },
    ),
  applyOutliers: (runId: string, excluded: ExcludedObservation[], runName?: string) =>
    apiJson<{ run: AnalysisRun; results: Record<string, any> }>(
      `/api/pharmacology/runs/${runId}/outliers`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ excluded_observations: excluded, run_name: runName || '' }),
      },
    ),

  // Jobs
  listJobs: () => apiJson<{ jobs: any[] }>('/api/jobs'),
  getJob: (jobId: string) => apiJson<{ job: any }>(`/api/jobs/${jobId}`),
  cancelJob: (jobId: string) => apiJson<{ job: any }>(`/api/jobs/${jobId}/cancel`, { method: 'POST' }),

  // Phase 2A: Smart Plate Designer
  plateCreate: (body: { plate_format: number; plate_id: string; well_volume_uL?: number; target_dmso_pct?: number }) =>
    apiJson<{ layout: any }>('/api/plate-designer/create', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }),
  plateSerialDilution: (layout: any, spec: any) =>
    apiJson<{ layout: any }>('/api/plate-designer/serial-dilution', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ layout, spec }),
    }),
  plateControls: (layout: any, spec: any) =>
    apiJson<{ layout: any }>('/api/plate-designer/controls', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ layout, spec }),
    }),
  plateComboMatrix: (layout: any, spec: any) =>
    apiJson<{ layout: any }>('/api/plate-designer/combination-matrix', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ layout, spec }),
    }),
  plateRandomize: (layout: any, spec: { seed: number; preserve_controls: boolean; avoid_edge_wells: boolean }) =>
    apiJson<{ layout: any }>('/api/plate-designer/randomize', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ layout, spec }),
    }),
  plateValidate: (body: {
    layout: any;
    cells_per_well: number;
    cell_stock_density_per_mL: number;
    overage_pct: number;
    max_dmso_pct: number;
  }) =>
    apiJson<any>('/api/plate-designer/validate', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }),
  plateSaveToProject: (body: {
    project_id: string;
    experiment_id?: string | null;
    dataset_name?: string;
    layout: any;
  }) =>
    apiJson<{ dataset: Dataset }>('/api/plate-designer/save-to-project', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }),

  // Phase 2B: Laboratory Calculator
  runCalculator: (calcType: string, body: Record<string, any>) =>
    apiJson<any>(`/api/lab-calculator/${calcType}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }),

  // Phase 3A: Drug Combination & Synergy
  synergyLoadExample: () =>
    apiJson<any>('/api/synergy/load-example', { method: 'POST' }),
  synergyRun: (body: { dataset_id: string; project_id?: string; run_name?: string; config?: Record<string, any> }) =>
    apiJson<any>('/api/synergy/run', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }),

  // Phase 3B: Cross-Plate Assay QC
  assayQcAnalyze: (datasetId: string, subtractBlank = true) =>
    apiJson<any>('/api/assay-qc/analyze', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ dataset_id: datasetId, subtract_blank: subtractBlank }),
    }),

  // Phase 4: Single-Cell Phenotyping Studio
  singleCellLoadExample: () =>
    apiJson<any>('/api/single-cell/load-example', { method: 'POST' }),
  singleCellRun: (body: { dataset_id: string; project_id?: string; run_name?: string; config?: Record<string, any> }) =>
    apiJson<any>('/api/single-cell/run', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }),

  // Phase 5: Organoid Intelligence
  organoidRunSynthetic: (body: { config?: Record<string, any>; seed?: number; project_id?: string } = {}) =>
    apiJson<any>('/api/organoid/run-synthetic', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }),
  organoidSegmentUpload: (file: File, params: { pixel_size_um?: number; min_organoid_diameter_um?: number; threshold_scale?: number } = {}) => {
    const fd = new FormData();
    fd.append('file', file);
    if (params.pixel_size_um !== undefined) fd.append('pixel_size_um', String(params.pixel_size_um));
    if (params.min_organoid_diameter_um !== undefined) fd.append('min_organoid_diameter_um', String(params.min_organoid_diameter_um));
    if (params.threshold_scale !== undefined) fd.append('threshold_scale', String(params.threshold_scale));
    return apiJson<any>('/api/organoid/segment-upload', { method: 'POST', body: fd });
  },

  // Phase 6A: Microscopy Image Analysis
  microscopyRunSynthetic: (body: { config?: Record<string, any>; seed?: number; project_id?: string } = {}) =>
    apiJson<any>('/api/microscopy/run-synthetic', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }),
  microscopyAnalyzeUpload: (
    file: File,
    params: { apply_deconvolution?: boolean; z_projection?: string; threshold_multiplier?: number; excluded_cell_ids?: number[] } = {},
  ) => {
    const fd = new FormData();
    fd.append('file', file);
    fd.append('apply_deconvolution', String(Boolean(params.apply_deconvolution)));
    fd.append('z_projection', params.z_projection || 'max');
    fd.append('threshold_multiplier', String(params.threshold_multiplier ?? 1.0));
    fd.append('excluded_cell_ids_json', JSON.stringify(params.excluded_cell_ids || []));
    return apiJson<any>('/api/microscopy/analyze-upload', { method: 'POST', body: fd });
  },

  // Phase 6B: ELISpot Analyzer
  elispotRunSynthetic: (body: { config?: Record<string, any>; seed?: number; project_id?: string } = {}) =>
    apiJson<any>('/api/elispot/run-synthetic', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }),
  elispotAnalyzeUpload: (
    file: File,
    params: { stain?: string; od_threshold?: number; cells_plated_per_well?: number; manual_edits?: any[] } = {},
  ) => {
    const fd = new FormData();
    fd.append('file', file);
    fd.append('stain', params.stain || 'BCIP_NBT');
    fd.append('od_threshold', String(params.od_threshold ?? 0.14));
    fd.append('cells_plated_per_well', String(params.cells_plated_per_well ?? 250000));
    fd.append('manual_edits_json', JSON.stringify(params.manual_edits || []));
    return apiJson<any>('/api/elispot/analyze-upload', { method: 'POST', body: fd });
  },

  // Phase 7: Scientific Intelligence
  intelligenceAssistant: (body: { run_id?: string; question?: string } = {}) =>
    apiJson<any>('/api/intelligence/assistant', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }),
  intelligencePlan: (description: string) =>
    apiJson<any>('/api/intelligence/plan', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ description }),
    }),
  intelligenceMoa: (body: { project_id?: string; run_ids?: string[] } = {}) =>
    apiJson<any>('/api/intelligence/moa', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }),
  intelligenceTroubleshoot: (body: { run_id?: string } = {}) =>
    apiJson<any>('/api/intelligence/troubleshoot', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }),

  // Phase 8A: Scientific Figure Studio
  figureStudioCompose: (body: { project_id?: string; run_ids?: string[]; config?: Record<string, any>; download?: boolean }) =>
    apiJson<any>('/api/figure-studio/compose', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ ...body, download: false }),
    }),
  figureStudioDownload: async (body: { project_id?: string; run_ids?: string[]; config: Record<string, any> }, filename: string) => {
    const resp = await fetch('/api/figure-studio/compose', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ ...body, download: true }),
    });
    if (!resp.ok) throw new Error(`Figure export failed (HTTP ${resp.status})`);
    const blob = await resp.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  },

  // Phase 8B: Report Builder
  reportGeneratePreview: (body: { project_id?: string; run_ids?: string[]; config: Record<string, any> }) =>
    apiJson<any>('/api/reports/generate', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ ...body, download: false }),
    }),
  reportDownload: async (body: { project_id?: string; run_ids?: string[]; config: Record<string, any> }, filename: string) => {
    const resp = await fetch('/api/reports/generate', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ ...body, download: true }),
    });
    if (!resp.ok) throw new Error(`Report export failed (HTTP ${resp.status})`);
    const blob = await resp.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  },

  // Phase 9: Experimental Planner, Antibody Panel, Time-Course, Flow Cytometry, Western Blot
  plannerPower: (body: Record<string, any>) =>
    apiJson<any>('/api/experimental-planner/power', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }),
  plannerTimeline: (body: Record<string, any>) =>
    apiJson<any>('/api/experimental-planner/timeline', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }),
  antibodyPanelEvaluate: (body: Record<string, any>) =>
    apiJson<any>('/api/antibody-panel/evaluate', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }),
  timeCourseRunSynthetic: (body: { config?: Record<string, any>; seed?: number } = {}) =>
    apiJson<any>('/api/time-course/run-synthetic', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }),
  timeCourseUploadCsv: (file: File) => {
    const fd = new FormData();
    fd.append('file', file);
    return apiJson<any>('/api/time-course/upload-csv', { method: 'POST', body: fd });
  },
  flowRunSynthetic: (body: { config?: Record<string, any>; seed?: number } = {}) =>
    apiJson<any>('/api/flow-cytometry/run-synthetic', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }),
  flowUploadFcs: (file: File, params: { apply_compensation?: boolean; cofactor?: number } = {}) => {
    const fd = new FormData();
    fd.append('file', file);
    fd.append('apply_compensation', String(params.apply_compensation ?? true));
    fd.append('cofactor', String(params.cofactor ?? 150.0));
    return apiJson<any>('/api/flow-cytometry/upload-fcs', { method: 'POST', body: fd });
  },
  westernRunSynthetic: (body: { config?: Record<string, any>; seed?: number } = {}) =>
    apiJson<any>('/api/western-blot/run-synthetic', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }),
  westernUploadBlot: (file: File, nLanes = 8) => {
    const fd = new FormData();
    fd.append('file', file);
    fd.append('n_lanes', String(nLanes));
    return apiJson<any>('/api/western-blot/upload-blot', { method: 'POST', body: fd });
  },
};

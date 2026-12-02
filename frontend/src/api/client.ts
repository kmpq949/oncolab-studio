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
};

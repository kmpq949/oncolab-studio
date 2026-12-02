export interface ModuleDescriptor {
  module_id: string;
  display_name: string;
  short_name: string;
  category: 'experimental_design' | 'quantitative_analysis' | 'scientific_intelligence';
  version: string;
  status: 'implemented' | 'planned' | 'experimental';
  phase: string;
  description: string;
  api_prefix: string | null;
  frontend_route: string;
  computational_dependencies: string[];
  validation_status: string;
}

export interface Project {
  id: string;
  code: string;
  name: string;
  description: string;
  lead_scientist: string;
  metadata: Record<string, any>;
  created_at: string;
  updated_at: string;
  experiment_count?: number;
  dataset_count?: number;
  run_count?: number;
  studies?: Study[];
  experiments?: Experiment[];
}

export interface Study {
  id: string;
  project_id: string;
  code: string;
  name: string;
  description: string;
  created_at: string;
}

export interface Experiment {
  id: string;
  project_id: string;
  study_id: string | null;
  code: string;
  name: string;
  experiment_date: string;
  scientist: string;
  cell_line: string;
  tissue_origin: string;
  genotype: string;
  passage_number: string;
  assay_type: string;
  endpoint: string;
  instrument: string;
  reagent_lot: string;
  notes: string;
  custom_metadata: Record<string, any>;
  created_at: string;
  updated_at: string;
  datasets?: Dataset[];
  analysis_runs?: AnalysisRun[];
}

export interface Dataset {
  id: string;
  project_id: string;
  experiment_id: string | null;
  name: string;
  dataset_type: 'assay_data' | 'plate_map' | 'merged';
  adapter_id: string;
  original_filename: string;
  raw_file_path: string;
  parquet_path: string;
  sha256_checksum: string;
  row_count: number;
  col_count: number;
  columns: { name: string; dtype: string; non_null: number; unique_count: number }[];
  mapping: Record<string, string | null>;
  validation_report: Record<string, any>;
  created_at: string;
}

export interface ExcludedObservation {
  row_id: number;
  plate_id: string;
  well: string;
  compound: string;
  reason: string;
  approved_by_user: boolean;
}

export interface PharmacologyConfig {
  normalization_method:
    | 'raw'
    | 'percent_viability'
    | 'percent_inhibition'
    | 'pos_neg_control_viability'
    | 'pos_neg_control_inhibition'
    | 'fold_change'
    | 'log2_transform'
    | 'log10_transform'
    | 'user_baseline'
    | 'time_zero_ratio'
    | 'nci60_percent_growth'
    | 'gr_value';
  subtract_blank: boolean;
  control_summary_stat: 'median' | 'mean';
  plate_specific_normalization: boolean;
  user_baseline_value: number | null;
  response_direction: 'auto' | 'decreasing' | 'increasing';
  model_type: '3pl' | '4pl' | '5pl' | 'auto';
  constrain_bottom: [number, number] | null;
  constrain_top: [number, number] | null;
  hill_bounds: [number, number];
  weighting: 'none' | '1_over_y' | '1_over_y2' | '1_over_sd2';
  robust_loss: 'linear' | 'soft_l1' | 'huber' | 'cauchy';
  display_unit: string;
  bootstrap_n: number;
  random_seed: number;
  group_by_cell_line: boolean;
  group_by_time_point: boolean;
  fit_individual_biological_replicates: boolean;
  excluded_observations: ExcludedObservation[];
}

export interface AnalysisRun {
  id: string;
  project_id: string;
  experiment_id: string | null;
  module_id: string;
  module_version: string;
  name: string;
  status: string;
  software_version: string;
  input_dataset_id: string | null;
  input_checksums: Record<string, string>;
  parameters: PharmacologyConfig;
  normalization_method: string;
  excluded_observations: ExcludedObservation[];
  warnings: string[];
  summary_metrics: Record<string, any>;
  results_path: string;
  parent_run_id: string;
  created_at: string;
  completed_at: string;
}

export interface WorkspaceTab {
  id: string;
  title: string;
  view: string;
  projectId?: string;
  experimentId?: string;
  datasetId?: string;
  runId?: string;
  plannedModuleId?: string;
}

export const DEFAULT_PHARMACOLOGY_CONFIG: PharmacologyConfig = {
  normalization_method: 'percent_viability',
  subtract_blank: true,
  control_summary_stat: 'median',
  plate_specific_normalization: true,
  user_baseline_value: null,
  response_direction: 'auto',
  model_type: '4pl',
  constrain_bottom: null,
  constrain_top: null,
  hill_bounds: [0.2, 6.0],
  weighting: 'none',
  robust_loss: 'linear',
  display_unit: 'uM',
  bootstrap_n: 60,
  random_seed: 42,
  group_by_cell_line: true,
  group_by_time_point: true,
  fit_individual_biological_replicates: true,
  excluded_observations: [],
};

import React from 'react';
import {
  Activity,
  BarChart3,
  Brain,
  Calculator,
  Calendar,
  Clock,
  FileText,
  FlaskConical,
  Grid3X3,
  Layers,
  Microscope,
  Play,
  Scan,
  ScatterChart,
  ShieldCheck,
  TrendingUp,
} from 'lucide-react';
import type { AnalysisRun, ModuleDescriptor, Project } from '../types/oncolab';

interface DashboardViewProps {
  counts: Record<string, number>;
  recentProjects: Project[];
  recentRuns: AnalysisRun[];
  modules: ModuleDescriptor[];
  loadingExample: boolean;
  onLoadExample: () => void;
  onOpenPharmacology: (opts?: { projectId?: string; runId?: string; title?: string }) => void;
  onOpenModule: (moduleId: string, displayName: string) => void;
  onOpenPlanned: (moduleId: string) => void;
  onNavigate: (view: string) => void;
}

const MODULE_ICONS: Record<string, React.ReactNode> = {
  smart_plate_designer: <Grid3X3 className="w-6 h-6 text-tealbrand-600 dark:text-tealbrand-200" />,
  laboratory_calculator: <Calculator className="w-6 h-6 text-tealbrand-600 dark:text-tealbrand-200" />,
  experimental_planner: <Calendar className="w-6 h-6 text-tealbrand-600 dark:text-tealbrand-200" />,
  antibody_panel_designer: <Layers className="w-6 h-6 text-tealbrand-600 dark:text-tealbrand-200" />,
  universal_pharmacology: <TrendingUp className="w-6 h-6 text-tealbrand-600 dark:text-tealbrand-200" />,
  drug_synergy: <Grid3X3 className="w-6 h-6 text-tealbrand-600 dark:text-tealbrand-200" />,
  assay_qc: <ShieldCheck className="w-6 h-6 text-tealbrand-600 dark:text-tealbrand-200" />,
  single_cell_phenotyping: <ScatterChart className="w-6 h-6 text-tealbrand-600 dark:text-tealbrand-200" />,
  organoid_intelligence: <Scan className="w-6 h-6 text-tealbrand-600 dark:text-tealbrand-200" />,
  microscopy_image_analysis: <Microscope className="w-6 h-6 text-tealbrand-600 dark:text-tealbrand-200" />,
  elispot_analyzer: <Activity className="w-6 h-6 text-tealbrand-600 dark:text-tealbrand-200" />,
  time_course: <Clock className="w-6 h-6 text-tealbrand-600 dark:text-tealbrand-200" />,
  flow_cytometry: <BarChart3 className="w-6 h-6 text-tealbrand-600 dark:text-tealbrand-200" />,
  western_blot: <FlaskConical className="w-6 h-6 text-tealbrand-600 dark:text-tealbrand-200" />,
  ai_research_assistant: <Brain className="w-6 h-6 text-tealbrand-600 dark:text-tealbrand-200" />,
  moa_explorer: <FlaskConical className="w-6 h-6 text-tealbrand-600 dark:text-tealbrand-200" />,
  experimental_troubleshooter: <ShieldCheck className="w-6 h-6 text-tealbrand-600 dark:text-tealbrand-200" />,
  scientific_figure_studio: <BarChart3 className="w-6 h-6 text-tealbrand-600 dark:text-tealbrand-200" />,
  report_builder: <FileText className="w-6 h-6 text-tealbrand-600 dark:text-tealbrand-200" />,
};

export const DashboardView: React.FC<DashboardViewProps> = ({
  counts,
  recentProjects,
  recentRuns,
  modules,
  loadingExample,
  onLoadExample,
  onOpenPharmacology,
  onOpenModule,
  onOpenPlanned,
  onNavigate,
}) => {
  const byCat = {
    experimental_design: modules.filter((m) => m.category === 'experimental_design'),
    quantitative_analysis: modules.filter((m) => m.category === 'quantitative_analysis'),
    scientific_intelligence: modules.filter((m) => m.category === 'scientific_intelligence'),
  };

  return (
    <div className="space-y-6 max-w-7xl mx-auto">
      {/* Hero Workspace Banner inspired by concept design */}
      <div className="sci-card p-6 bg-gradient-to-br from-slate-50 via-white to-tealbrand-50/40 dark:from-slate-900 dark:via-slate-900 dark:to-tealbrand-900/20">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="space-y-1.5">
            <div className="inline-flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-tealbrand-600 dark:text-tealbrand-200">
              <span>Research Workspace</span>
              <span className="px-2 py-0.5 rounded-full bg-tealbrand-100 dark:bg-tealbrand-900/60 text-tealbrand-700 dark:text-tealbrand-200">
                v1.0.0 — Full Research Suite Active
              </span>
            </div>
            <h1 className="text-2xl font-bold text-navybrand-800 dark:text-white tracking-tight">
              Design experiments. Analyze data. Discover phenotypes.
            </h1>
            <p className="text-sm text-slate-600 dark:text-slate-300 max-w-2xl">
              Local-first quantitative oncology analysis platform. Progress from plate design and raw
              assays to validated pharmacology, drug synergy, single-cell phenotyping, 3D organoids,
              5D microscopy, ELISpot, MOA intelligence, and ELN publication reports — completely offline.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2.5">
            <button
              type="button"
              onClick={onLoadExample}
              disabled={loadingExample}
              className="sci-btn-primary"
              data-testid="load-example-btn"
            >
              <Play className="w-4 h-4" />
              {loadingExample ? 'Loading Synthetic Study...' : 'Load Synthetic Oncology Example'}
            </button>
            <button
              type="button"
              onClick={() => onOpenPharmacology({ title: 'Universal Pharmacology Analyzer' })}
              className="sci-btn-secondary"
            >
              <TrendingUp className="w-4 h-4 text-tealbrand-600 dark:text-tealbrand-200" />
              Open Pharmacology Analyzer
            </button>
          </div>
        </div>

        {/* Workspace KPI Cards */}
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 mt-5">
          {[
            { label: 'Projects', value: counts.projects ?? 0, view: 'projects' },
            { label: 'Experiments', value: counts.experiments ?? 0, view: 'experiments' },
            { label: 'Datasets', value: counts.datasets ?? 0, view: 'data_library' },
            { label: 'Analysis Runs', value: counts.analysis_runs ?? 0, view: 'analysis_history' },
          ].map((tile) => (
            <button
              key={tile.label}
              type="button"
              onClick={() => onNavigate(tile.view)}
              className="text-left p-4 rounded-xl bg-white dark:bg-slate-950 border border-slate-200 dark:border-slate-800 hover:border-tealbrand-500 transition-colors"
            >
              <div className="text-xs font-medium text-slate-500 dark:text-slate-400">{tile.label}</div>
              <div className="text-2xl font-bold text-navybrand-800 dark:text-white mt-1">
                {tile.value}
              </div>
            </button>
          ))}
        </div>
      </div>

      {/* Recent Projects & Recent Runs */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="sci-card p-5">
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-sm font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
              Recent Projects
            </h2>
            <button
              type="button"
              onClick={() => onNavigate('projects')}
              className="text-xs font-medium text-tealbrand-600 dark:text-tealbrand-200 hover:underline"
            >
              View all
            </button>
          </div>
          {recentProjects.length === 0 ? (
            <p className="text-sm text-slate-500 dark:text-slate-400 py-4">
              No projects yet. Create a project or click{' '}
              <strong>Load Synthetic Oncology Example</strong> to explore Module 1 immediately.
            </p>
          ) : (
            <div className="divide-y divide-slate-100 dark:divide-slate-800">
              {recentProjects.map((p) => (
                <div key={p.id} className="py-2.5 flex items-center justify-between gap-2">
                  <div>
                    <div className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                      <span className="font-mono text-xs text-tealbrand-600 dark:text-tealbrand-200 mr-2">
                        {p.code}
                      </span>
                      {p.name}
                    </div>
                    <div className="text-xs text-slate-500 dark:text-slate-400">
                      {p.lead_scientist || 'Local Scientist'} · Updated{' '}
                      {new Date(p.updated_at).toLocaleDateString()}
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => onOpenPharmacology({ projectId: p.id, title: p.code })}
                    className="sci-btn-secondary !text-xs !py-1"
                  >
                    Analyze
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="sci-card p-5">
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-sm font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
              Recent Analysis Runs
            </h2>
            <button
              type="button"
              onClick={() => onNavigate('analysis_history')}
              className="text-xs font-medium text-tealbrand-600 dark:text-tealbrand-200 hover:underline"
            >
              History
            </button>
          </div>
          {recentRuns.length === 0 ? (
            <p className="text-sm text-slate-500 dark:text-slate-400 py-4">
              Completed versioned analysis runs will appear here with SHA-256 input verification.
            </p>
          ) : (
            <div className="divide-y divide-slate-100 dark:divide-slate-800">
              {recentRuns.map((r) => (
                <div key={r.id} className="py-2.5 flex items-center justify-between gap-2">
                  <div>
                    <div className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                      {r.name}
                    </div>
                    <div className="text-xs text-slate-500 dark:text-slate-400">
                      {r.normalization_method} · {r.summary_metrics?.n_curves ?? 0} curves · QC:{' '}
                      <span className="uppercase font-medium">{r.summary_metrics?.qc_status || 'n/a'}</span>
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() =>
                      onOpenPharmacology({
                        projectId: r.project_id,
                        runId: r.id,
                        title: r.name,
                      })
                    }
                    className="sci-btn-secondary !text-xs !py-1"
                  >
                    Reopen
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Categorized Module Suite Grid */}
      {(
        [
          ['EXPERIMENTAL DESIGN', byCat.experimental_design],
          ['QUANTITATIVE ANALYSIS', byCat.quantitative_analysis],
          ['SCIENTIFIC INTELLIGENCE', byCat.scientific_intelligence],
        ] as const
      ).map(([heading, list]) => (
        <section key={heading} className="space-y-2.5">
          <h2 className="text-xs font-bold uppercase tracking-wider text-slate-500 dark:text-slate-400">
            {heading}
          </h2>
          <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-3">
            {list.map((mod) => {
              const isActive = mod.status === 'implemented';
              return (
                <button
                  key={mod.module_id}
                  type="button"
                  onClick={() =>
                    isActive
                      ? onOpenModule(mod.module_id, mod.display_name)
                      : onOpenPlanned(mod.module_id)
                  }
                  className={`text-left p-4 rounded-xl border transition-all flex flex-col justify-between gap-3 ${
                    isActive
                      ? 'bg-white dark:bg-slate-900 border-tealbrand-500/60 ring-1 ring-tealbrand-500/20 hover:shadow-md'
                      : 'bg-white/75 dark:bg-slate-900/60 border-slate-200 dark:border-slate-800 hover:border-slate-300 dark:hover:border-slate-700'
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="p-2 rounded-lg bg-tealbrand-50 dark:bg-tealbrand-900/40">
                      {MODULE_ICONS[mod.module_id] || (
                        <FlaskConical className="w-6 h-6 text-tealbrand-600 dark:text-tealbrand-200" />
                      )}
                    </div>
                    <span
                      className={`text-[10px] font-semibold uppercase px-2 py-0.5 rounded-full ${
                        isActive
                          ? 'bg-emerald-100 text-emerald-800 dark:bg-emerald-900/50 dark:text-emerald-200'
                          : 'bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-400'
                      }`}
                    >
                      {isActive ? `Active v${mod.version}` : `Planned · ${mod.phase}`}
                    </span>
                  </div>
                  <div>
                    <div className="font-semibold text-sm text-navybrand-800 dark:text-slate-100">
                      {mod.display_name}
                    </div>
                    <p className="text-xs text-slate-500 dark:text-slate-400 mt-1 line-clamp-2">
                      {mod.description}
                    </p>
                  </div>
                </button>
              );
            })}
          </div>
        </section>
      ))}

      <div className="flex items-center gap-2 text-xs text-slate-500 dark:text-slate-400 pt-2 border-t border-slate-200 dark:border-slate-800">
        <ShieldCheck className="w-4 h-4 text-emerald-600" />
        <span>
          Local processing · Research use only · Modular architecture · Zero external telemetry · AI disabled by default
        </span>
      </div>
    </div>
  );
};

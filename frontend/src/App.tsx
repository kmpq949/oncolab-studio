import React, { useEffect, useState } from 'react';
import {
  Activity,
  BarChart3,
  BookOpen,
  Bot,
  Brain,
  Calculator,
  Calendar,
  Clock,
  Cpu,
  Database,
  FileText,
  FlaskConical,
  FolderKanban,
  Grid3X3,
  HardDrive,
  HelpCircle,
  History,
  LayoutDashboard,
  Layers,
  Microscope,
  Moon,
  PanelLeftClose,
  PanelLeftOpen,
  Scan,
  ScatterChart,
  Settings,
  ShieldCheck,
  Sun,
  TrendingUp,
  X,
} from 'lucide-react';
import { api } from './api/client';
import type { AnalysisRun, ModuleDescriptor, Project, WorkspaceTab } from './types/oncolab';
import { AdminViews, PlannedModuleView } from './views/AdminAndPlannedViews';
import { AntibodyPanelView } from './views/AntibodyPanelView';
import { AssayQCView } from './views/AssayQCView';
import { DashboardView } from './views/DashboardView';
import { ELISpotView } from './views/ELISpotView';
import { ExperimentalPlannerView } from './views/ExperimentalPlannerView';
import { FigureStudioView } from './views/FigureStudioView';
import { FlowCytometryView } from './views/FlowCytometryView';
import { IntelligenceView } from './views/IntelligenceView';
import { LabCalculatorView } from './views/LabCalculatorView';
import { MicroscopyView } from './views/MicroscopyView';
import { OrganoidView } from './views/OrganoidView';
import { PharmacologyView } from './views/PharmacologyView';
import { PlateDesignerView } from './views/PlateDesignerView';
import { ReportBuilderView } from './views/ReportBuilderView';
import { SingleCellView } from './views/SingleCellView';
import { SynergyView } from './views/SynergyView';
import { TimeCourseView } from './views/TimeCourseView';
import { WesternBlotView } from './views/WesternBlotView';
import { WorkspaceViews } from './views/WorkspaceViews';

interface NavItem {
  id: string;
  label: string;
  icon: React.ReactNode;
  plannedModuleId?: string;
  badge?: string;
}

const NAV_GROUPS: { title: string; items: NavItem[] }[] = [
  {
    title: 'Workspace',
    items: [
      { id: 'dashboard', label: 'Dashboard', icon: <LayoutDashboard className="w-4 h-4" /> },
      { id: 'projects', label: 'Projects', icon: <FolderKanban className="w-4 h-4" /> },
      { id: 'experiments', label: 'Experiments', icon: <FlaskConical className="w-4 h-4" /> },
      { id: 'data_library', label: 'Data Library', icon: <Database className="w-4 h-4" /> },
      { id: 'analysis_history', label: 'Analysis History', icon: <History className="w-4 h-4" /> },
    ],
  },
  {
    title: 'Experimental Design',
    items: [
      {
        id: 'plate_designer',
        label: 'Smart Plate Designer',
        icon: <Grid3X3 className="w-4 h-4" />,
        badge: 'v0.2',
      },
      {
        id: 'lab_calculator',
        label: 'Laboratory Calculator',
        icon: <Calculator className="w-4 h-4" />,
        badge: 'v0.2',
      },
      {
        id: 'experimental_planner',
        label: 'Experimental Planner',
        icon: <Calendar className="w-4 h-4" />,
        badge: 'v1.0',
      },
      {
        id: 'antibody_panel_designer',
        label: 'Antibody Panel Designer',
        icon: <Layers className="w-4 h-4" />,
        badge: 'v1.0',
      },
    ],
  },
  {
    title: 'Quantitative Analysis',
    items: [
      {
        id: 'pharmacology',
        label: 'Universal Pharmacology',
        icon: <TrendingUp className="w-4 h-4" />,
        badge: 'v0.4',
      },
      {
        id: 'drug_synergy',
        label: 'Drug Synergy Analyzer',
        icon: <Grid3X3 className="w-4 h-4" />,
        badge: 'v0.3',
      },
      {
        id: 'assay_qc',
        label: 'Assay Quality Control',
        icon: <ShieldCheck className="w-4 h-4" />,
        badge: 'v0.3',
      },
      {
        id: 'time_course',
        label: 'Time-Course Analyzer',
        icon: <Clock className="w-4 h-4" />,
        badge: 'v1.0',
      },
      {
        id: 'single_cell_phenotyping',
        label: 'Single-Cell Phenotyping',
        icon: <ScatterChart className="w-4 h-4" />,
        badge: 'v0.4',
      },
      {
        id: 'organoid_intelligence',
        label: 'Organoid Intelligence',
        icon: <Scan className="w-4 h-4" />,
        badge: 'v0.5',
      },
      {
        id: 'microscopy_image_analysis',
        label: 'Microscopy Image Analysis',
        icon: <Microscope className="w-4 h-4" />,
        badge: 'v0.6',
      },
      {
        id: 'elispot_analyzer',
        label: 'ELISpot Analyzer',
        icon: <Activity className="w-4 h-4" />,
        badge: 'v0.6',
      },
      {
        id: 'flow_cytometry',
        label: 'Flow Cytometry Analyzer',
        icon: <BarChart3 className="w-4 h-4" />,
        badge: 'v1.0',
      },
      {
        id: 'western_blot',
        label: 'Western Blot Analyzer',
        icon: <FlaskConical className="w-4 h-4" />,
        badge: 'v1.0',
      },
    ],
  },
  {
    title: 'Scientific Intelligence',
    items: [
      {
        id: 'ai_research_assistant',
        label: 'AI Research Assistant',
        icon: <Brain className="w-4 h-4" />,
        badge: 'v0.7',
      },
      {
        id: 'moa_explorer',
        label: 'MOA Explorer',
        icon: <FlaskConical className="w-4 h-4" />,
        badge: 'v0.7',
      },
      {
        id: 'experimental_troubleshooter',
        label: 'Experimental Troubleshooter',
        icon: <HelpCircle className="w-4 h-4" />,
        badge: 'v0.7',
      },
      {
        id: 'scientific_figure_studio',
        label: 'Scientific Figure Studio',
        icon: <BarChart3 className="w-4 h-4" />,
        badge: 'v0.8',
      },
      {
        id: 'report_builder',
        label: 'Report Builder',
        icon: <FileText className="w-4 h-4" />,
        badge: 'v0.8',
      },
    ],
  },
  {
    title: 'Administration',
    items: [
      { id: 'settings', label: 'Settings', icon: <Settings className="w-4 h-4" /> },
      { id: 'data_storage', label: 'Data Storage', icon: <HardDrive className="w-4 h-4" /> },
      { id: 'computational_resources', label: 'Compute Resources', icon: <Cpu className="w-4 h-4" /> },
      { id: 'ai_config', label: 'AI Configuration', icon: <Bot className="w-4 h-4" /> },
      { id: 'software_validation', label: 'Software Validation', icon: <ShieldCheck className="w-4 h-4" /> },
      { id: 'help_docs', label: 'Help & Documentation', icon: <BookOpen className="w-4 h-4" /> },
    ],
  },
];

export default function App() {
  const [darkMode, setDarkMode] = useState<boolean>(() => {
    try {
      return localStorage.getItem('oncolab_theme') === 'dark';
    } catch {
      return false;
    }
  });
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [helpOpen, setHelpOpen] = useState(false);

  const [tabs, setTabs] = useState<WorkspaceTab[]>([
    { id: 'tab_dashboard', title: 'Dashboard', view: 'dashboard' },
  ]);
  const [activeTabId, setActiveTabId] = useState<string>('tab_dashboard');

  const [counts, setCounts] = useState<Record<string, number>>({});
  const [recentProjects, setRecentProjects] = useState<Project[]>([]);
  const [recentRuns, setRecentRuns] = useState<AnalysisRun[]>([]);
  const [modules, setModules] = useState<ModuleDescriptor[]>([]);
  const [loadingExample, setLoadingExample] = useState(false);
  const [toastError, setToastError] = useState('');

  useEffect(() => {
    const root = document.documentElement;
    if (darkMode) root.classList.add('dark');
    else root.classList.remove('dark');
    try {
      localStorage.setItem('oncolab_theme', darkMode ? 'dark' : 'light');
    } catch {
      // ignore storage failure in restricted browsers
    }
  }, [darkMode]);

  const refreshSummary = async () => {
    try {
      const s = await api.workspaceSummary();
      setCounts(s.counts);
      setRecentProjects(s.recent_projects);
      setRecentRuns(s.recent_runs);
      setModules(s.modules);
    } catch {
      // backend may still be starting during tests
    }
  };

  useEffect(() => {
    refreshSummary();
  }, []);

  const openOrFocusTab = (tab: WorkspaceTab) => {
    setTabs((prev) => {
      const existing = prev.find((t) => t.id === tab.id);
      if (existing) {
        return prev.map((t) => (t.id === tab.id ? { ...t, ...tab } : t));
      }
      return [...prev, tab];
    });
    setActiveTabId(tab.id);
  };

  const closeTab = (tabId: string) => {
    if (tabId === 'tab_dashboard') return;
    setTabs((prev) => {
      const next = prev.filter((t) => t.id !== tabId);
      if (activeTabId === tabId) {
        setActiveTabId(next[next.length - 1]?.id || 'tab_dashboard');
      }
      return next;
    });
  };

  const openPharmacology = (opts?: {
    projectId?: string;
    experimentId?: string;
    datasetId?: string;
    runId?: string;
    title?: string;
  }) => {
    const id = opts?.runId
      ? `pharm_run_${opts.runId}`
      : opts?.experimentId
        ? `pharm_exp_${opts.experimentId}`
        : `pharm_${Date.now()}`;
    openOrFocusTab({
      id,
      title: opts?.title || 'Pharmacology Analyzer',
      view: 'pharmacology',
      projectId: opts?.projectId,
      experimentId: opts?.experimentId,
      datasetId: opts?.datasetId,
      runId: opts?.runId,
    });
  };

  const openPlanned = (moduleId: string) => {
    const mod = modules.find((m) => m.module_id === moduleId);
    openOrFocusTab({
      id: `planned_${moduleId}`,
      title: `${mod?.short_name || moduleId} (Planned)`,
      view: 'planned',
      plannedModuleId: moduleId,
    });
  };

  const openModule = (moduleId: string, displayName: string) => {
    const viewMap: Record<string, string> = {
      universal_pharmacology: 'pharmacology',
      smart_plate_designer: 'plate_designer',
      laboratory_calculator: 'lab_calculator',
      experimental_planner: 'experimental_planner',
      antibody_panel_designer: 'antibody_panel_designer',
      drug_synergy: 'drug_synergy',
      assay_qc: 'assay_qc',
      time_course: 'time_course',
      single_cell_phenotyping: 'single_cell_phenotyping',
      organoid_intelligence: 'organoid_intelligence',
      microscopy_image_analysis: 'microscopy_image_analysis',
      elispot_analyzer: 'elispot_analyzer',
      flow_cytometry: 'flow_cytometry',
      western_blot: 'western_blot',
      ai_research_assistant: 'ai_research_assistant',
      moa_explorer: 'moa_explorer',
      experimental_troubleshooter: 'experimental_troubleshooter',
      scientific_figure_studio: 'scientific_figure_studio',
      report_builder: 'report_builder',
    };
    const v = viewMap[moduleId];
    if (!v) {
      openPlanned(moduleId);
      return;
    }
    openOrFocusTab({ id: `tab_${v}`, title: displayName, view: v });
  };

  const handleNavClick = (item: NavItem) => {
    if (item.plannedModuleId) {
      openPlanned(item.plannedModuleId);
      return;
    }
    if (item.id === 'pharmacology') {
      openOrFocusTab({
        id: 'tab_pharmacology_main',
        title: 'Universal Pharmacology',
        view: 'pharmacology',
      });
      return;
    }
    openOrFocusTab({
      id: `tab_${item.id}`,
      title: item.label,
      view: item.id,
    });
  };

  const handleLoadExample = async () => {
    setLoadingExample(true);
    setToastError('');
    try {
      const res = await api.loadExample();
      await refreshSummary();
      openPharmacology({
        projectId: res.project.id,
        experimentId: res.experiment.id,
        datasetId: res.merged_dataset.id,
        runId: res.run.id,
        title: 'Synthetic CTG 72h Screen',
      });
    } catch (err: any) {
      setToastError(err.message);
    } finally {
      setLoadingExample(false);
    }
  };

  const activeTab = tabs.find((t) => t.id === activeTabId) || tabs[0];

  return (
    <div className="h-screen flex flex-col bg-slate-50 dark:bg-slate-950 text-slate-900 dark:text-slate-100 overflow-hidden">
      {/* Top Desktop Application Header */}
      <header className="h-13 shrink-0 bg-white dark:bg-slate-900 border-b border-slate-200 dark:border-slate-800 px-3 py-2 flex items-center justify-between gap-3">
        <div className="flex items-center gap-2.5">
          <button
            type="button"
            onClick={() => setSidebarOpen((s) => !s)}
            className="p-1.5 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800 text-slate-600 dark:text-slate-300"
            aria-label="Toggle navigation sidebar"
          >
            {sidebarOpen ? (
              <PanelLeftClose className="w-4 h-4" />
            ) : (
              <PanelLeftOpen className="w-4 h-4" />
            )}
          </button>
          <div className="w-8 h-8 rounded-lg bg-tealbrand-600 text-white flex items-center justify-center shadow-sm">
            <Microscope className="w-4 h-4" />
          </div>
          <div className="leading-tight">
            <div className="font-bold text-sm text-navybrand-800 dark:text-white tracking-tight">
              OncoLab Studio
            </div>
            <div className="text-[11px] text-slate-500 dark:text-slate-400">
              AI-Assisted In Vitro Research Suite
            </div>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <span
            className="px-2.5 py-1 rounded-full text-[11px] font-semibold bg-amber-100 text-amber-900 dark:bg-amber-900/40 dark:text-amber-200 border border-amber-200 dark:border-amber-800"
            data-testid="ruo-badge"
          >
            Research Use Only · v1.0.0
          </span>
          <button
            type="button"
            onClick={() => setHelpOpen((h) => !h)}
            className="p-1.5 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800 text-slate-600 dark:text-slate-300"
            aria-label="Context-sensitive help"
          >
            <HelpCircle className="w-4 h-4" />
          </button>
          <button
            type="button"
            onClick={() => setDarkMode((d) => !d)}
            className="p-1.5 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800 text-slate-600 dark:text-slate-300"
            aria-label="Toggle light and dark theme"
          >
            {darkMode ? <Sun className="w-4 h-4" /> : <Moon className="w-4 h-4" />}
          </button>
        </div>
      </header>

      <div className="flex-1 flex min-h-0 overflow-hidden">
        {/* Left Navigation Panel */}
        {sidebarOpen && (
          <aside className="w-64 shrink-0 bg-white dark:bg-slate-900 border-r border-slate-200 dark:border-slate-800 overflow-y-auto p-3 space-y-5">
            {NAV_GROUPS.map((group) => (
              <div key={group.title} className="space-y-1">
                <div className="px-2 text-[10px] font-bold uppercase tracking-wider text-slate-400 dark:text-slate-500">
                  {group.title}
                </div>
                {group.items.map((item) => {
                  const isActive =
                    activeTab.view === item.id ||
                    (item.plannedModuleId && activeTab.plannedModuleId === item.plannedModuleId);
                  return (
                    <button
                      key={item.id}
                      type="button"
                      onClick={() => handleNavClick(item)}
                      data-testid={`nav-${item.id}`}
                      className={`w-full flex items-center justify-between gap-2 px-2.5 py-1.5 rounded-lg text-xs font-medium transition-colors ${
                        isActive
                          ? 'bg-tealbrand-50 dark:bg-tealbrand-900/40 text-tealbrand-700 dark:text-tealbrand-200'
                          : 'text-slate-700 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800'
                      }`}
                    >
                      <span className="flex items-center gap-2 truncate">
                        {item.icon}
                        <span className="truncate">{item.label}</span>
                      </span>
                      {item.badge && (
                        <span
                          className={`text-[9px] uppercase px-1.5 py-0.5 rounded font-semibold shrink-0 ${
                            item.badge === 'Planned'
                              ? 'bg-slate-100 dark:bg-slate-800 text-slate-500'
                              : 'bg-emerald-100 dark:bg-emerald-900/50 text-emerald-700 dark:text-emerald-200'
                          }`}
                        >
                          {item.badge}
                        </span>
                      )}
                    </button>
                  );
                })}
              </div>
            ))}
          </aside>
        )}

        {/* Main Workspace with Multi-Tab Bar */}
        <div className="flex-1 flex flex-col min-w-0 overflow-hidden">
          <div className="bg-slate-100 dark:bg-slate-900/70 border-b border-slate-200 dark:border-slate-800 px-3 pt-1.5 flex items-center gap-1 overflow-x-auto shrink-0">
            {tabs.map((tab) => {
              const selected = tab.id === activeTab.id;
              return (
                <div
                  key={tab.id}
                  className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-t-lg text-xs font-medium cursor-pointer border-t border-x transition-colors ${
                    selected
                      ? 'bg-slate-50 dark:bg-slate-950 border-slate-200 dark:border-slate-800 text-tealbrand-700 dark:text-tealbrand-200'
                      : 'bg-transparent border-transparent text-slate-600 dark:text-slate-400 hover:bg-slate-200/60 dark:hover:bg-slate-800/60'
                  }`}
                  onClick={() => setActiveTabId(tab.id)}
                >
                  <span className="max-w-[180px] truncate">{tab.title}</span>
                  {tab.id !== 'tab_dashboard' && (
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        closeTab(tab.id);
                      }}
                      className="p-0.5 rounded hover:bg-slate-300/60 dark:hover:bg-slate-700"
                      aria-label={`Close ${tab.title}`}
                    >
                      <X className="w-3 h-3" />
                    </button>
                  )}
                </div>
              );
            })}
          </div>

          <main className="flex-1 overflow-y-auto p-5">
            {toastError && (
              <div className="max-w-7xl mx-auto mb-4 p-3 rounded-lg bg-rose-50 dark:bg-rose-950/50 border border-rose-200 dark:border-rose-800 text-xs text-rose-800 dark:text-rose-200">
                {toastError}
              </div>
            )}

            {activeTab.view === 'dashboard' && (
              <DashboardView
                counts={counts}
                recentProjects={recentProjects}
                recentRuns={recentRuns}
                modules={modules}
                loadingExample={loadingExample}
                onLoadExample={handleLoadExample}
                onOpenPharmacology={openPharmacology}
                onOpenModule={openModule}
                onOpenPlanned={openPlanned}
                onNavigate={(view) =>
                  openOrFocusTab({ id: `tab_${view}`, title: view.replace(/_/g, ' '), view })
                }
              />
            )}

            {['projects', 'experiments', 'data_library', 'analysis_history'].includes(
              activeTab.view,
            ) && (
              <WorkspaceViews
                activeView={activeTab.view as any}
                onOpenPharmacology={openPharmacology}
                onRefreshWorkspace={refreshSummary}
              />
            )}

            {activeTab.view === 'pharmacology' && (
              <PharmacologyView
                key={activeTab.id}
                initialProjectId={activeTab.projectId}
                initialExperimentId={activeTab.experimentId}
                initialDatasetId={activeTab.datasetId}
                initialRunId={activeTab.runId}
                darkMode={darkMode}
                onRefreshWorkspace={refreshSummary}
              />
            )}

            {activeTab.view === 'plate_designer' && (
              <PlateDesignerView onRefreshWorkspace={refreshSummary} />
            )}

            {activeTab.view === 'lab_calculator' && <LabCalculatorView darkMode={darkMode} />}

            {activeTab.view === 'drug_synergy' && (
              <SynergyView darkMode={darkMode} onRefreshWorkspace={refreshSummary} />
            )}

            {activeTab.view === 'assay_qc' && (
              <AssayQCView darkMode={darkMode} onRefreshWorkspace={refreshSummary} />
            )}

            {activeTab.view === 'single_cell_phenotyping' && (
              <SingleCellView darkMode={darkMode} onRefreshWorkspace={refreshSummary} />
            )}

            {activeTab.view === 'organoid_intelligence' && (
              <OrganoidView darkMode={darkMode} onRefreshWorkspace={refreshSummary} />
            )}

            {activeTab.view === 'microscopy_image_analysis' && (
              <MicroscopyView onRefreshWorkspace={refreshSummary} />
            )}

            {activeTab.view === 'elispot_analyzer' && (
              <ELISpotView darkMode={darkMode} onRefreshWorkspace={refreshSummary} />
            )}

            {activeTab.view === 'ai_research_assistant' && (
              <IntelligenceView initialTab="assistant" darkMode={darkMode} />
            )}

            {activeTab.view === 'moa_explorer' && (
              <IntelligenceView initialTab="moa" darkMode={darkMode} />
            )}

            {activeTab.view === 'experimental_troubleshooter' && (
              <IntelligenceView initialTab="troubleshooter" darkMode={darkMode} />
            )}

            {activeTab.view === 'scientific_figure_studio' && <FigureStudioView />}

            {activeTab.view === 'report_builder' && <ReportBuilderView />}

            {activeTab.view === 'experimental_planner' && (
              <ExperimentalPlannerView darkMode={darkMode} />
            )}

            {activeTab.view === 'antibody_panel_designer' && (
              <AntibodyPanelView darkMode={darkMode} />
            )}

            {activeTab.view === 'time_course' && (
              <TimeCourseView darkMode={darkMode} onRefreshWorkspace={refreshSummary} />
            )}

            {activeTab.view === 'flow_cytometry' && (
              <FlowCytometryView darkMode={darkMode} onRefreshWorkspace={refreshSummary} />
            )}

            {activeTab.view === 'western_blot' && (
              <WesternBlotView darkMode={darkMode} onRefreshWorkspace={refreshSummary} />
            )}

            {activeTab.view === 'planned' && (
              <PlannedModuleView
                module={modules.find((m) => m.module_id === activeTab.plannedModuleId)}
                onReturnDashboard={() => setActiveTabId('tab_dashboard')}
              />
            )}

            {[
              'settings',
              'data_storage',
              'computational_resources',
              'ai_config',
              'software_validation',
              'help_docs',
            ].includes(activeTab.view) && <AdminViews activeView={activeTab.view as any} />}
          </main>
        </div>

        {/* Context-Sensitive Help Drawer */}
        {helpOpen && (
          <aside className="w-72 shrink-0 bg-white dark:bg-slate-900 border-l border-slate-200 dark:border-slate-800 p-4 overflow-y-auto space-y-3 text-xs">
            <div className="flex items-center justify-between font-bold text-navybrand-800 dark:text-white">
              <span>Context-Sensitive Help</span>
              <button type="button" onClick={() => setHelpOpen(false)}>
                <X className="w-4 h-4" />
              </button>
            </div>
            <p className="text-slate-600 dark:text-slate-300">
              Active Workspace View: <strong className="font-mono">{activeTab.view}</strong>
            </p>
            <div className="p-3 rounded-lg bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 space-y-2 text-slate-600 dark:text-slate-300">
              <div className="font-semibold text-tealbrand-700 dark:text-tealbrand-200">
                Scientific Guardrails
              </div>
              <ul className="list-disc pl-4 space-y-1">
                <li>Original raw assay files are immutable and verified by SHA-256.</li>
                <li>Normalized values are never clipped below 0% or above 100%.</li>
                <li>GI50, TGI, LC50, Gmax, and GR50 require valid T0 and growing vehicle controls.</li>
                <li>Out-of-range IC50/EC50 values are reported as &lt; min or &gt; max tested.</li>
                <li>Technical wells are never bootstrapped as independent biological replicates.</li>
              </ul>
            </div>
          </aside>
        )}
      </div>
    </div>
  );
}

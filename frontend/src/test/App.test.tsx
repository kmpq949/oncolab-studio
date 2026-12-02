import { render, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import App from '../App';

vi.mock('plotly.js-dist-min', () => ({
  default: {
    react: vi.fn(),
    purge: vi.fn(),
    Plots: { resize: vi.fn() },
  },
}));

describe('OncoLab Studio Shell', () => {
  it('renders Research Use Only designation, navigation groups, and Active vs Planned modules', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: true,
        json: async () => ({
          counts: { projects: 1, experiments: 2, datasets: 3, analysis_runs: 1 },
          recent_projects: [],
          recent_runs: [],
          modules: [
            {
              module_id: 'universal_pharmacology',
              display_name: 'Universal Pharmacology Analyzer',
              short_name: 'Pharmacology',
              category: 'quantitative_analysis',
              version: '0.1.0',
              status: 'implemented',
              phase: 'Phase 1',
              description: 'Dose-response analysis',
              api_prefix: '/api/pharmacology',
              frontend_route: '/modules/pharmacology',
              computational_dependencies: ['numpy', 'scipy'],
              validation_status: 'software_verified_synthetic_only',
            },
            {
              module_id: 'drug_synergy',
              display_name: 'Drug Combination and Synergy Analyzer',
              short_name: 'Drug Synergy',
              category: 'quantitative_analysis',
              version: '0.0.0',
              status: 'planned',
              phase: 'Phase 3',
              description: 'Synergy modeling',
              api_prefix: null,
              frontend_route: '/planned/drug_synergy',
              computational_dependencies: ['numpy'],
              validation_status: 'not_implemented',
            },
          ],
        }),
      }),
    );

    render(<App />);
    expect(screen.getByTestId('ruo-badge')).toHaveTextContent('Research Use Only · v1.0.0');
    expect(screen.getByText('OncoLab Studio')).toBeInTheDocument();
    expect(screen.getByText('Experimental Design')).toBeInTheDocument();
    expect(screen.getByText('Quantitative Analysis')).toBeInTheDocument();
    expect(screen.getByText('Scientific Intelligence')).toBeInTheDocument();
    expect(screen.getByText('Administration')).toBeInTheDocument();
    expect(screen.getByTestId('nav-organoid_intelligence')).toBeInTheDocument();
    expect(screen.getByTestId('nav-microscopy_image_analysis')).toBeInTheDocument();
    expect(screen.getByTestId('nav-elispot_analyzer')).toBeInTheDocument();
    expect(screen.getByTestId('nav-moa_explorer')).toBeInTheDocument();
    expect(screen.getByTestId('nav-scientific_figure_studio')).toBeInTheDocument();
    expect(screen.getByTestId('nav-report_builder')).toBeInTheDocument();
    expect(screen.getByTestId('nav-experimental_planner')).toBeInTheDocument();
    expect(screen.getByTestId('nav-antibody_panel_designer')).toBeInTheDocument();
    expect(screen.getByTestId('nav-time_course')).toBeInTheDocument();
    expect(screen.getByTestId('nav-flow_cytometry')).toBeInTheDocument();
    expect(screen.getByTestId('nav-western_blot')).toBeInTheDocument();

    await waitFor(() => {
      expect(screen.getByText('Universal Pharmacology Analyzer')).toBeInTheDocument();
      expect(screen.getByText('Active v0.1.0')).toBeInTheDocument();
      expect(screen.getByText('Planned · Phase 3')).toBeInTheDocument();
    });
  });
});

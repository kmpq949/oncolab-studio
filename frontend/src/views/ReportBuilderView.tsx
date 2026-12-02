import React, { useState } from 'react';
import { Download, FileText, Play } from 'lucide-react';
import { api } from '../api/client';

export const ReportBuilderView: React.FC = () => {
  const [title, setTitle] = useState('In Vitro Oncology Quantitative Study Report');
  const [author, setAuthor] = useState('Lead Research Scientist');
  const [interpretation, setInterpretation] = useState(
    'Multi-modal in vitro analyses completed locally in OncoLab Studio. Potency, synergy, organoid morphology, and imaging metrics were reviewed alongside plate QC controls.',
  );
  const [includeFigure, setIncludeFigure] = useState(true);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [previewHtml, setPreviewHtml] = useState('');
  const [nRuns, setNRuns] = useState(0);

  const buildConfig = (fmt: 'html' | 'docx' | 'pdf' | 'xlsx' | 'md') => ({
    title,
    author,
    user_interpretation: interpretation,
    include_figure: includeFigure,
    figure_layout: '2x2',
    fmt,
  });

  const handlePreview = async () => {
    setLoading(true);
    setError('');
    try {
      const res = await api.reportGeneratePreview({ config: buildConfig('html') });
      setPreviewHtml(res.preview_html);
      setNRuns(res.n_runs_included);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  const handleDownload = async (fmt: 'html' | 'docx' | 'pdf' | 'xlsx' | 'md') => {
    setError('');
    try {
      await api.reportDownload(
        { config: buildConfig(fmt) },
        `oncolab_eln_study_report.${fmt}`,
      );
    } catch (err: any) {
      setError(err.message);
    }
  };

  return (
    <div className="space-y-5 max-w-7xl mx-auto">
      <div className="sci-card p-5 flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-tealbrand-600 dark:text-tealbrand-200">
            <FileText className="w-4 h-4" />
            <span>Phase 8B · ELN-Compatible Report Builder</span>
          </div>
          <h1 className="text-xl font-bold text-navybrand-800 dark:text-white mt-0.5">
            Reproducible Scientific Study Reports (HTML, Word .docx, PDF, Excel .xlsx, Markdown)
          </h1>
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-1">
            Packages Research Use Only provenance, quantitative tables across all active modules, embedded
            multi-panel figures, methods, limitations, scientist-reviewed narrative, and SHA-256 audit trails.
          </p>
        </div>

        <button
          type="button"
          onClick={handlePreview}
          disabled={loading}
          className="sci-btn-primary"
          data-testid="report-generate-btn"
        >
          <Play className="w-4 h-4" />
          {loading ? 'Building Report...' : 'Build ELN Study Report'}
        </button>
      </div>

      <div className="sci-card p-4 space-y-3 text-xs">
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <label className="space-y-1 md:col-span-2">
            <span className="font-semibold text-slate-600 dark:text-slate-300">Report Title</span>
            <input
              type="text"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              className="sci-input w-full"
            />
          </label>
          <label className="space-y-1">
            <span className="font-semibold text-slate-600 dark:text-slate-300">Scientist / Author</span>
            <input
              type="text"
              value={author}
              onChange={(e) => setAuthor(e.target.value)}
              className="sci-input w-full"
            />
          </label>
        </div>
        <label className="block space-y-1">
          <span className="font-semibold text-slate-600 dark:text-slate-300">
            Scientist-Reviewed Biological Interpretation (Clearly Separated from Raw Metrics)
          </span>
          <textarea
            rows={3}
            value={interpretation}
            onChange={(e) => setInterpretation(e.target.value)}
            className="sci-input w-full"
          />
        </label>
        <label className="inline-flex items-center gap-2 cursor-pointer">
          <input
            type="checkbox"
            checked={includeFigure}
            onChange={(e) => setIncludeFigure(e.target.checked)}
            className="rounded border-slate-300 text-tealbrand-600"
          />
          <span className="font-semibold text-slate-700 dark:text-slate-200">
            Embed Multi-Panel Composite Scientific Figure
          </span>
        </label>
      </div>

      {error && (
        <div className="p-3 rounded-lg bg-rose-50 dark:bg-rose-950/40 border border-rose-200 dark:border-rose-800 text-xs text-rose-700 dark:text-rose-200">
          {error}
        </div>
      )}

      {previewHtml && (
        <div className="sci-card p-5 space-y-4" data-testid="report-preview">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="text-xs text-slate-500">
              Compiled ELN Report covering <strong>{nRuns}</strong> saved analysis run(s)
            </div>
            <div className="flex flex-wrap items-center gap-2">
              {(['docx', 'pdf', 'html', 'xlsx', 'md'] as const).map((fmt) => (
                <button
                  key={fmt}
                  type="button"
                  onClick={() => handleDownload(fmt)}
                  className="sci-btn-secondary !text-xs uppercase"
                  data-testid={`report-export-${fmt}`}
                >
                  <Download className="w-3.5 h-3.5" />
                  Download .{fmt}
                </button>
              ))}
            </div>
          </div>

          <iframe
            title="ELN Report Preview"
            srcDoc={previewHtml}
            className="w-full h-[560px] rounded-xl border border-slate-200 dark:border-slate-700 bg-white"
          />
        </div>
      )}
    </div>
  );
};

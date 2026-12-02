import React, { useEffect, useRef } from 'react';
import Plotly from 'plotly.js-dist-min';

interface PlotlyChartProps {
  data: any[];
  layout?: Record<string, any>;
  config?: Record<string, any>;
  className?: string;
  height?: number;
  darkMode?: boolean;
}

export const PlotlyChart: React.FC<PlotlyChartProps> = ({
  data,
  layout = {},
  config = {},
  className = '',
  height = 440,
  darkMode = false,
}) => {
  const containerRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;

    const themedLayout: Record<string, any> = {
      autosize: true,
      height,
      paper_bgcolor: darkMode ? '#0f172a' : '#ffffff',
      plot_bgcolor: darkMode ? '#0f172a' : '#ffffff',
      font: {
        family: 'Inter, Segoe UI, system-ui, sans-serif',
        size: 12,
        color: darkMode ? '#e2e8f0' : '#1e293b',
        ...(layout.font || {}),
      },
      margin: { t: 48, r: 28, b: 56, l: 64, ...(layout.margin || {}) },
      ...layout,
      xaxis: {
        gridcolor: darkMode ? '#1e293b' : '#e2e8f0',
        zerolinecolor: darkMode ? '#334155' : '#cbd5e1',
        ...(layout.xaxis || {}),
      },
      yaxis: {
        gridcolor: darkMode ? '#1e293b' : '#e2e8f0',
        zerolinecolor: darkMode ? '#334155' : '#cbd5e1',
        ...(layout.yaxis || {}),
      },
    };

    const plotConfig: Record<string, any> = {
      responsive: true,
      displaylogo: false,
      toImageButtonOptions: {
        format: 'svg',
        filename: 'oncolab_figure',
        scale: 2,
      },
      ...config,
    };

    Plotly.react(el, data, themedLayout, plotConfig);

    const onResize = () => {
      if (containerRef.current) {
        Plotly.Plots.resize(containerRef.current);
      }
    };
    window.addEventListener('resize', onResize);
    return () => {
      window.removeEventListener('resize', onResize);
      if (el) {
        Plotly.purge(el);
      }
    };
  }, [data, layout, config, height, darkMode]);

  return <div ref={containerRef} className={`w-full ${className}`} style={{ minHeight: height }} />;
};

import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  flexRender,
  getCoreRowModel,
  useReactTable,
  type ColumnDef,
} from '@tanstack/react-table';
import { useVirtualizer } from '@tanstack/react-virtual';
import { ArrowUpDown, ChevronLeft, ChevronRight, Search } from 'lucide-react';
import { api } from '../api/client';

interface VirtualizedDataTableProps {
  datasetId: string;
  pageSize?: number;
}

export const VirtualizedDataTable: React.FC<VirtualizedDataTableProps> = ({
  datasetId,
  pageSize = 200,
}) => {
  const [rows, setRows] = useState<Record<string, any>[]>([]);
  const [columnsList, setColumnsList] = useState<string[]>([]);
  const [totalRows, setTotalRows] = useState(0);
  const [filteredRows, setFilteredRows] = useState(0);
  const [offset, setOffset] = useState(0);
  const [search, setSearch] = useState('');
  const [debouncedSearch, setDebouncedSearch] = useState('');
  const [sortBy, setSortBy] = useState<string | undefined>(undefined);
  const [sortDir, setSortDir] = useState<'asc' | 'desc'>('asc');
  const [loading, setLoading] = useState(false);

  const parentRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const t = setTimeout(() => {
      setOffset(0);
      setDebouncedSearch(search);
    }, 250);
    return () => clearTimeout(t);
  }, [search]);

  useEffect(() => {
    let active = true;
    setLoading(true);
    api
      .queryDatasetRows(datasetId, {
        offset,
        limit: pageSize,
        search: debouncedSearch,
        sort_by: sortBy,
        sort_dir: sortDir,
      })
      .then((res) => {
        if (!active) return;
        setRows(res.rows);
        setColumnsList(res.columns);
        setTotalRows(res.total_rows);
        setFilteredRows(res.filtered_rows);
      })
      .catch(() => {
        if (active) setRows([]);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [datasetId, offset, pageSize, debouncedSearch, sortBy, sortDir]);

  const columns = useMemo<ColumnDef<Record<string, any>>[]>(
    () =>
      columnsList.map((col) => ({
        id: col,
        accessorKey: col,
        header: () => (
          <button
            type="button"
            className="inline-flex items-center gap-1 font-semibold hover:text-tealbrand-600 dark:hover:text-tealbrand-200"
            onClick={() => {
              if (sortBy === col) {
                setSortDir((d) => (d === 'asc' ? 'desc' : 'asc'));
              } else {
                setSortBy(col);
                setSortDir('asc');
              }
            }}
          >
            <span>{col}</span>
            <ArrowUpDown className="w-3 h-3 opacity-60" />
          </button>
        ),
        cell: (info) => {
          const val = info.getValue();
          if (val === null || val === undefined) {
            return <span className="text-slate-400 italic">null</span>;
          }
          return <span className="font-mono text-xs">{String(val)}</span>;
        },
      })),
    [columnsList, sortBy],
  );

  const table = useReactTable({
    data: rows,
    columns,
    getCoreRowModel: getCoreRowModel(),
  });

  const tableRows = table.getRowModel().rows;
  const rowVirtualizer = useVirtualizer({
    count: tableRows.length,
    getScrollElement: () => parentRef.current,
    estimateSize: () => 32,
    overscan: 12,
  });

  const virtualItems = rowVirtualizer.getVirtualItems();
  const totalHeight = rowVirtualizer.getTotalSize();

  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="relative flex-1 min-w-[220px] max-w-md">
          <Search className="w-4 h-4 absolute left-3 top-2.5 text-slate-400" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search across all Parquet columns (server-side DuckDB filter)..."
            className="sci-input pl-9"
          />
        </div>
        <div className="flex items-center gap-3 text-xs text-slate-600 dark:text-slate-400">
          <span>
            Showing {rows.length ? offset + 1 : 0}–{Math.min(offset + rows.length, filteredRows)} of{' '}
            <strong>{filteredRows.toLocaleString()}</strong> filtered ({totalRows.toLocaleString()} total)
          </span>
          <div className="inline-flex items-center gap-1">
            <button
              type="button"
              className="sci-btn-secondary !px-2 !py-1"
              disabled={offset === 0 || loading}
              onClick={() => setOffset((o) => Math.max(0, o - pageSize))}
              aria-label="Previous page"
            >
              <ChevronLeft className="w-3.5 h-3.5" />
            </button>
            <button
              type="button"
              className="sci-btn-secondary !px-2 !py-1"
              disabled={offset + pageSize >= filteredRows || loading}
              onClick={() => setOffset((o) => o + pageSize)}
              aria-label="Next page"
            >
              <ChevronRight className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>
      </div>

      <div
        ref={parentRef}
        className="border border-slate-200 dark:border-slate-800 rounded-lg overflow-auto max-h-[380px] bg-white dark:bg-slate-950"
      >
        <table className="w-full text-left border-collapse text-xs">
          <thead className="sticky top-0 z-10 bg-slate-100 dark:bg-slate-900 border-b border-slate-200 dark:border-slate-800">
            {table.getHeaderGroups().map((hg) => (
              <tr key={hg.id}>
                {hg.headers.map((header) => (
                  <th
                    key={header.id}
                    className="px-3 py-2 text-slate-700 dark:text-slate-200 whitespace-nowrap"
                  >
                    {flexRender(header.column.columnDef.header, header.getContext())}
                  </th>
                ))}
              </tr>
            ))}
          </thead>
          <tbody>
            {virtualItems.length > 0 && virtualItems[0].start > 0 && (
              <tr>
                <td style={{ height: virtualItems[0].start }} colSpan={columnsList.length || 1} />
              </tr>
            )}
            {virtualItems.map((vr) => {
              const row = tableRows[vr.index];
              return (
                <tr
                  key={row.id}
                  className="border-b border-slate-100 dark:border-slate-800/70 hover:bg-tealbrand-50/50 dark:hover:bg-slate-800/50"
                >
                  {row.getVisibleCells().map((cell) => (
                    <td key={cell.id} className="px-3 py-1.5 whitespace-nowrap text-slate-800 dark:text-slate-200">
                      {flexRender(cell.column.columnDef.cell, cell.getContext())}
                    </td>
                  ))}
                </tr>
              );
            })}
            {virtualItems.length > 0 && (
              <tr>
                <td
                  style={{
                    height: Math.max(0, totalHeight - virtualItems[virtualItems.length - 1].end),
                  }}
                  colSpan={columnsList.length || 1}
                />
              </tr>
            )}
            {!loading && rows.length === 0 && (
              <tr>
                <td colSpan={Math.max(1, columnsList.length)} className="px-4 py-8 text-center text-slate-400">
                  No matching rows found.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
};

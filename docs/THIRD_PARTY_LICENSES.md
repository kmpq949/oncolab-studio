# Third-Party Dependency & License Inventory — OncoLab Studio v0.8.0

> Note: OncoLab Studio itself has **no** automatically assigned open-source license; licensing remains under institutional/proprietary control. The inventory below catalogs key direct runtime dependencies pinned in `uv.lock` and `frontend/package-lock.json`.

## Python Backend Direct Dependencies (`pyproject.toml` / `uv.lock`)

| Package | License | Purpose |
|---|---|---|
| FastAPI | MIT | Local REST API server |
| Uvicorn | BSD-3-Clause | ASGI HTTP server (`127.0.0.1`) |
| Pydantic / pydantic-settings | MIT | Schema validation & typed configuration |
| NumPy | BSD-3-Clause | Numerical arrays & linear algebra |
| SciPy | BSD-3-Clause | Trust-region nonlinear least-squares & statistical tests |
| Polars | MIT | Lazy columnar ingestion & Parquet I/O |
| Pandas | BSD-3-Clause | Tabular interoperability & Excel I/O |
| DuckDB | MIT | Server-side SQL/Parquet paginated queries |
| PyArrow | Apache-2.0 | Arrow/Parquet memory & storage interchange |
| scikit-learn | BSD-3-Clause | Analytical utilities & single-cell clustering/embeddings |
| statsmodels | BSD-3-Clause | Statistical diagnostics |
| openpyxl | MIT | Multi-sheet Excel `.xlsx` import/export |
| Matplotlib / Pillow | PSF-based / HPND | High-DPI SVG/PDF/PNG/TIFF publication figure rendering |
| psutil | BSD-3-Clause | Workstation CPU/RAM resource telemetry (local only) |
| scikit-image | BSD-3-Clause | Organoid, Microscopy & ELISpot watershed segmentation, LoG foci, Richardson-Lucy deconvolution |
| tifffile | BSD-3-Clause | Scientific TIFF & OME-TIFF multidimensional image reader |
| defusedxml | PSF-2.0 | XXE-safe XML parsing for OME-TIFF optical metadata |
| python-docx | MIT | Native Microsoft Word `.docx` ELN report export |

## Frontend Direct Dependencies (`frontend/package.json` / `frontend/package-lock.json`)

| Package | License | Purpose |
|---|---|---|
| React / ReactDOM (18.3.1) | MIT | Interactive UI framework |
| TypeScript | Apache-2.0 | Static type safety |
| Vite | MIT | Local bundler (zero runtime CDN) |
| Tailwind CSS | MIT | Utility styling & Light/Dark themes |
| plotly.js-dist-min | MIT | Interactive scientific plotting (bundled locally) |
| @tanstack/react-table | MIT | Headless sortable/filterable data tables |
| @tanstack/react-virtual | MIT | Row virtualization for large datasets |
| lucide-react | ISC | Local SVG scientific UI icons |

## SBOM & Vulnerability Auditing Commands

```bash
# Python dependency lock verification
uv export --frozen --no-hashes --format requirements-txt > packaging/requirements-locked.txt

# Frontend vulnerability audit
npm --prefix frontend audit
```

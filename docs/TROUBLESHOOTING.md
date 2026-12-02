# Troubleshooting Guide — OncoLab Studio v0.1.0

## 1. Installation & Launch Issues

- **`uv` or `python` not found on Windows**: Install Python 3.12 from python.org (check "Add python.exe to PATH", user-space install requires no administrator rights) or install `uv`, then re-run `scripts\install_windows.bat`.
- **Port `8765` already in use**: `scripts/launch_local.py` automatically scans ports `8765–8784` and selects the first open localhost port. You can also specify `--port 8790` or `ONCOLAB_PORT=8790`.
- **Corporate proxy blocks `uv` or `npm` during initial source install**: Configure `HTTP_PROXY` / `HTTPS_PROXY` in your shell before running `scripts\install_windows.bat`. Once installed and built (`frontend/dist`), OncoLab Studio runs **100% offline** with zero external network calls.
- **`HTTP 403 Forbidden Origin` error**: OncoLab Studio enforces localhost-only `Origin` headers (`localhost`, `127.0.0.1`, `[::1]`). Always open the app via the `http://127.0.0.1:<port>` URL printed at launch.

## 2. Data Import & Plate Map Merging

- **Plate map rows did not match (`unmatched_assay_rows > 0`)**: Verify well formatting (`A1`, `A01`, `R01C01` are auto-normalized) and verify `plate_id` values match between your assay file and plate map (or use a single template plate map without conflicting plate IDs).
- **Mixed concentration unit dimensions error**: Molar units (`nM`, `uM`, `mM`) convert seamlessly into Molar; mass units (`ng/mL`, `ug/mL`, `mg/mL`) convert into `g/L`. Mixing molar and mass units in the same column without molecular weight is flagged rather than silently corrupted.
- **Large files (>100 MB / >1 GB)**: OncoLab Studio caches imported datasets as compressed Parquet files and browses them via DuckDB server-side pagination so your browser never loads the entire dataset into memory.

## 3. Curve Fitting & Metric Warnings

- **`GI50` / `GR50` shows `N/A (T0 required)`**: Ensure your plate map includes wells labeled `time_zero` (or `T0` / `Day0`) in `control_type` and that vehicle controls grew by more than 5% over T0 (`N_veh > 1.05 × N_T0`).
- **`Relative IC50` shows `> max_tested` or `Not estimable`**: The compound is either inactive (`flat_or_weak_response`) or its inflection point lies outside tested concentrations. Inspect Observed `Emax` and Normalized `AUC` instead of relying on an extrapolated `IC50`.
- **Bootstrap CI disabled**: Biological-replicate bootstrap CIs require at least 3 independent biological replicates/plates (`biological_replicate`, `batch`, or `plate_id`). Technical replicate wells are intentionally never treated as independent biological replicates; Jacobian Wald 95% CIs are still reported in Fit Parameters.
- **Outliers distorting curve fit**: Switch Robust Regression Loss in Step 5 from `OLS` to `Soft-L1` or `Huber`, or review flagged candidate outliers in Step 6 and explicitly approve exclusions with a scientific rationale.

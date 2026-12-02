# Contributing to OncoLab Studio

## Core Engineering & Scientific Standards

1. **Scientific Accuracy First**: Never fabricate metrics, silently clip measurements, substitute endpoint viability for `GI50`/`GR50`, or treat technical replicate wells as independent biological replicates.
2. **Modular Isolation**: New scientific modules must register through `backend/modules/registry.py` and conform to `shared/schemas/module_interface.json`.
3. **Immutable Raw Data**: Never overwrite original imported files; store derived Parquet files and versioned run outputs separately.
4. **Verification Gate**: All changes must pass:
   - `uv run ruff check backend tests examples benchmarks scripts`
   - `uv run pytest -v`
   - `npm --prefix frontend run typecheck && npm --prefix frontend run lint && npm --prefix frontend run test && npm --prefix frontend run build`
5. **Honest Validation Reporting**: Clearly separate software verification (unit/synthetic tests) from scientific validation on real bench data.
6. **Confidentiality**: Never commit proprietary datasets, credentials, or local databases.

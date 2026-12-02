"""Phase 9 — Flow Cytometry Analyzer (FCS 2.0/3.0/3.1 parser, compensation, biexponential gating & EC50)."""

from backend.modules.flow_cytometry.engine import (
    FlowConfig,
    analyze_fcs_events,
    parse_fcs_bytes,
    run_synthetic_flow_study,
    write_fcs30_bytes,
)

__all__ = [
    "FlowConfig",
    "analyze_fcs_events",
    "parse_fcs_bytes",
    "run_synthetic_flow_study",
    "write_fcs30_bytes",
]

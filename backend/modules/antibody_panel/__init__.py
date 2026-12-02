"""Phase 9 — Antibody Panel Designer (multiplex IF & flow fluorophore spectral compatibility)."""

from backend.modules.antibody_panel.engine import (
    FLUOROPHORE_DB,
    AntibodyEntry,
    PanelDesignRequest,
    evaluate_antibody_panel,
)

__all__ = [
    "FLUOROPHORE_DB",
    "AntibodyEntry",
    "PanelDesignRequest",
    "evaluate_antibody_panel",
]

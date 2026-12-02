"""Phase 9 — Western Blot Analyzer (lane/band densitometry, loading-control normalization, PROTAC DC50/Dmax)."""

from backend.modules.western_blot.engine import (
    WesternBlotConfig,
    analyze_western_blot_image,
    generate_synthetic_protac_blot,
    run_synthetic_western_study,
)

__all__ = [
    "WesternBlotConfig",
    "analyze_western_blot_image",
    "generate_synthetic_protac_blot",
    "run_synthetic_western_study",
]

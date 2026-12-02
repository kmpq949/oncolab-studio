"""Provider-independent AI integration shell — disabled by default for enterprise security.

All essential scientific calculations in OncoLab Studio operate 100% locally without AI or internet access.
When an authorized user configures an enterprise-approved AI provider in future Phase 7, interpretations
must operate exclusively on structured analysis outputs and explicitly distinguish:
  1. Observed experimental evidence
  2. Computationally derived results
  3. AI-generated interpretations
  4. Hypotheses requiring experimental confirmation
"""

from __future__ import annotations

import os
from typing import Any

from backend.core.config import AIConfig

SUPPORTED_PROVIDERS = [
    {
        "id": "disabled",
        "label": "Disabled (Default — Local-Only Mode)",
        "description": "No external AI service is contacted. All quantitative pharmacology and QC calculations run locally.",
    },
    {
        "id": "enterprise_openai_compatible",
        "label": "Enterprise Approved OpenAI-Compatible Endpoint",
        "description": "Internal corporate LLM gateway configured via approved HTTPS endpoint and environment-variable API key.",
    },
    {
        "id": "azure_openai",
        "label": "Enterprise Azure OpenAI Service",
        "description": "Institutionally approved Azure OpenAI deployment with environment-variable credential reference.",
    },
    {
        "id": "local_ollama",
        "label": "Local Workstation LLM (Ollama / vLLM on 127.0.0.1)",
        "description": "Zero-egress local model running exclusively on localhost.",
    },
]


def get_ai_status(config: AIConfig) -> dict[str, Any]:
    """Report current AI configuration status without exposing any credential secrets."""
    key_env = config.api_key_env_var.strip()
    key_present = bool(key_env and os.environ.get(key_env))
    return {
        "enabled": config.enabled,
        "provider": config.provider,
        "endpoint_configured": bool(config.endpoint_url.strip()),
        "model_name": config.model_name,
        "api_key_env_var": key_env,
        "api_key_present_in_env": key_present,
        "allow_external_transmission": config.allow_external_transmission,
        "require_user_confirmation": config.require_user_confirmation,
        "phase_status": "Phase 7 Implemented — Local deterministic intelligence active; external AI strictly disabled by default.",
        "supported_providers": SUPPORTED_PROVIDERS,
        "guardrails": [
            "AI is disabled by default until explicitly enabled by an authorized user.",
            "AI never computes primary quantitative pharmacology metrics or modifies raw data.",
            "AI never excludes observations or changes analysis settings without explicit user approval.",
            "Outputs separate observed evidence, computationally derived results, AI interpretation, and testable hypotheses.",
        ],
    }


def summarize_structured_evidence(run_results: dict[str, Any]) -> dict[str, Any]:
    """Deterministic, non-AI structured scientific summary grounded strictly in observed & derived outputs.

    Provides the exact 4-tier evidence separation even when AI is completely disabled.
    """
    curves = run_results.get("curves", [])
    qc = run_results.get("qc_summary", {})
    observed_evidence: list[str] = []
    derived_results: list[str] = []

    n_curves = len(curves)
    n_converged = sum(1 for c in curves if c.get("fit", {}).get("converged"))
    observed_evidence.append(
        f"Evaluated {n_curves} compound/model/time-point concentration-response series across "
        f"{len(qc.get('plates', []))} plate(s)."
    )

    for plate in qc.get("plates", []):
        zp = plate.get("z_prime")
        zp_str = f"{zp:.3f}" if isinstance(zp, (int, float)) else "N/A"
        observed_evidence.append(
            f"Plate {plate.get('plate_id')}: Z'={zp_str}, S/B={plate.get('signal_to_background')}, "
            f"status={plate.get('qc_status')}."
        )

    derived_results.append(f"{n_converged}/{n_curves} series converged under nonlinear regression.")
    active = [
        c
        for c in curves
        if c.get("metrics", {}).get("relative_ic50", {}).get("status") == "in_range"
    ]
    if active:
        ranked = sorted(
            active,
            key=lambda c: c["metrics"]["relative_ic50"]["value_base"] or float("inf"),
        )
        top = ranked[0]
        rel = top["metrics"]["relative_ic50"]
        derived_results.append(
            f"Most potent in-range series: {top.get('compound')} ({top.get('cell_line') or 'All models'}) "
            f"with Relative {top.get('potency_label', 'IC50')} = {rel.get('display_text')} "
            f"(R²={top.get('fit', {}).get('r_squared')})."
        )

    return {
        "mode": "deterministic_local_summary",
        "ai_enabled": False,
        "observed_experimental_evidence": observed_evidence,
        "computationally_derived_results": derived_results,
        "ai_generated_interpretations": [
            "AI Research Assistant is disabled by default (Phase 7). Configure an enterprise-approved provider in Administration → AI Configuration to enable narrative interpretation."
        ],
        "hypotheses_requiring_confirmation": [
            "All biological mechanism hypotheses require independent orthogonal experimental confirmation."
        ],
    }

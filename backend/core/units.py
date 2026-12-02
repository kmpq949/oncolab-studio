"""Plate well coordinate standardization (6–1536 well), concentration unit conversion, and control normalization.

Audited and extended from existing workspace unit-conversion utilities to support 6–1536 well formats
and both molar and non-molar (mass/percent) concentration regimes without fabricating molar pIC50 values.
"""

from __future__ import annotations

import math
import re

PLATE_FORMATS: dict[int, tuple[int, int]] = {
    6: (2, 3),
    12: (3, 4),
    24: (4, 6),
    48: (6, 8),
    96: (8, 12),
    384: (16, 24),
    1536: (32, 48),
}

# Supported molar concentration units -> multiplier to Molar (M)
MOLAR_UNIT_TO_M: dict[str, float] = {
    "M": 1.0,
    "mM": 1e-3,
    "uM": 1e-6,
    "µM": 1e-6,
    "μM": 1e-6,
    "nM": 1e-9,
    "pM": 1e-12,
    "fM": 1e-15,
}

# Supported mass concentration units -> multiplier to g/L (1 mg/mL = 1 g/L)
MASS_UNIT_TO_G_PER_L: dict[str, float] = {
    "g/L": 1.0,
    "mg/mL": 1.0,
    "ug/mL": 1e-3,
    "µg/mL": 1e-3,
    "μg/mL": 1e-3,
    "ng/mL": 1e-6,
    "pg/mL": 1e-9,
}

CANONICAL_UNIT_MAP: dict[str, str] = {
    "m": "M",
    "mol/l": "M",
    "molar": "M",
    "mm": "mM",
    "mmol/l": "mM",
    "um": "uM",
    "µm": "uM",
    "μm": "uM",
    "umol/l": "uM",
    "µmol/l": "uM",
    "micromolar": "uM",
    "nm": "nM",
    "nmol/l": "nM",
    "nanomolar": "nM",
    "pm": "pM",
    "pmol/l": "pM",
    "picomolar": "pM",
    "fm": "fM",
    "fmol/l": "fM",
    "femtomolar": "fM",
    "g/l": "g/L",
    "mg/ml": "mg/mL",
    "ug/ml": "ug/mL",
    "µg/ml": "ug/mL",
    "μg/ml": "ug/mL",
    "ng/ml": "ng/mL",
    "pg/ml": "pg/mL",
    "%": "%",
    "%v/v": "%",
    "%w/v": "%",
}

WELL_REGEX = re.compile(r"^\s*([A-Za-z]{1,2})\s*[-_]?\s*0*([1-9]|[1-4][0-9])\s*$")
ROW_COL_WELL_REGEX = re.compile(r"^\s*R0*([1-9]|[1-3][0-9])\s*C0*([1-9]|[1-4][0-9])\s*$", re.IGNORECASE)
INLINE_CONC_REGEX = re.compile(
    r"^\s*([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?)\s*([A-Za-zµμ/%]+)\s*$"
)


def row_index_to_label(row_idx: int) -> str:
    """Convert 0-based row index (0..31 for up to 1536-well) to Excel-style row letters (A..Z, AA..AF)."""
    if not 0 <= row_idx < 32:
        raise ValueError(f"Row index out of supported 1536-well range (0..31): {row_idx}")
    if row_idx < 26:
        return chr(ord("A") + row_idx)
    first = chr(ord("A") + (row_idx // 26) - 1)
    second = chr(ord("A") + (row_idx % 26))
    return f"{first}{second}"


def row_label_to_index(label: str) -> int:
    """Convert plate row label (A..Z, AA..AF) to 0-based row index."""
    letters = label.strip().upper()
    if not letters or not letters.isalpha() or len(letters) > 2:
        raise ValueError(f"Invalid plate row label: {label!r}")
    idx = 0
    for ch in letters:
        idx = idx * 26 + (ord(ch) - ord("A") + 1)
    idx -= 1
    if not 0 <= idx < 32:
        raise ValueError(f"Row label out of 1536-well range (A..AF): {label!r}")
    return idx


def normalize_well(raw_well: object) -> str | None:
    """Normalize well identifiers ('A1', 'a01', 'A-1', 'R01C02', 'AA24') to canonical zero-padded form ('A01')."""
    if raw_well is None:
        return None
    text = str(raw_well).strip()
    if not text or text.lower() in {"nan", "none", "null", "na", "n/a"}:
        return None
    m = WELL_REGEX.match(text)
    if m:
        try:
            row_idx = row_label_to_index(m.group(1))
        except ValueError:
            return None
        col_num = int(m.group(2))
        if 0 <= row_idx < 32 and 1 <= col_num <= 48:
            return f"{row_index_to_label(row_idx)}{col_num:02d}"
        return None
    m_rc = ROW_COL_WELL_REGEX.match(text)
    if m_rc:
        row_num = int(m_rc.group(1))
        col_num = int(m_rc.group(2))
        if 1 <= row_num <= 32 and 1 <= col_num <= 48:
            return f"{row_index_to_label(row_num - 1)}{col_num:02d}"
    return None


def parse_well_coords(well: str) -> tuple[int, int]:
    """Return 0-based (row_idx, col_idx) for a canonical or raw well string."""
    norm = normalize_well(well)
    if norm is None:
        raise ValueError(f"Invalid well identifier: {well!r}")
    m = WELL_REGEX.match(norm)
    assert m is not None
    return row_label_to_index(m.group(1)), int(m.group(2)) - 1


def infer_plate_format(wells: list[str]) -> int:
    """Infer smallest standard plate format (6, 12, 24, 48, 96, 384, 1536) containing all wells."""
    max_r, max_c = -1, -1
    for w in wells:
        norm = normalize_well(w)
        if norm is None:
            continue
        r, c = parse_well_coords(norm)
        max_r = max(max_r, r)
        max_c = max(max_c, c)
    if max_r < 0:
        return 96
    for fmt in (6, 12, 24, 48, 96, 384, 1536):
        nr, nc = PLATE_FORMATS[fmt]
        if max_r < nr and max_c < nc:
            return fmt
    return 1536


def canonicalize_unit(unit: object) -> str | None:
    """Canonicalize concentration unit string (e.g. 'µM' -> 'uM', 'nmol/L' -> 'nM', 'µg/mL' -> 'ug/mL')."""
    if unit is None:
        return None
    text = str(unit).strip()
    if not text or text.lower() in {"nan", "none", "null", "na", "n/a", "-"}:
        return None
    if text in MOLAR_UNIT_TO_M:
        return "uM" if text in {"µM", "μM"} else text
    if text in MASS_UNIT_TO_G_PER_L:
        return "ug/mL" if text in {"µg/mL", "μg/mL"} else text
    return CANONICAL_UNIT_MAP.get(text.lower())


def unit_dimension(unit: str | None) -> str:
    """Return concentration unit dimension: 'molar', 'mass', 'percent', or 'unknown'."""
    canon = canonicalize_unit(unit)
    if canon in MOLAR_UNIT_TO_M:
        return "molar"
    if canon in MASS_UNIT_TO_G_PER_L:
        return "mass"
    if canon == "%":
        return "percent"
    return "unknown"


def parse_concentration_value(val: object) -> tuple[float | None, str | None, str | None]:
    """Parse numeric or inline-unit concentration ('10 uM', '0.5 nM', '1e-6').

    Returns (numeric_value, inline_unit, error_message).
    """
    if val is None:
        return None, None, None
    if isinstance(val, bool):
        return None, None, f"Boolean concentration value not allowed: {val}"
    if isinstance(val, (int, float)):
        if math.isnan(val) or math.isinf(val):
            return None, None, f"Non-finite concentration: {val}"
        if val < 0:
            return None, None, f"Negative concentration: {val}"
        return float(val), None, None

    text = str(val).strip()
    if not text or text.lower() in {"nan", "none", "null", "na", "n/a", "-"}:
        return None, None, None

    try:
        num = float(text)
        if math.isnan(num) or math.isinf(num):
            return None, None, f"Non-finite concentration: {text!r}"
        if num < 0:
            return None, None, f"Negative concentration: {text!r}"
        return num, None, None
    except ValueError:
        pass

    m = INLINE_CONC_REGEX.match(text)
    if m:
        num = float(m.group(1))
        unit = canonicalize_unit(m.group(2))
        if num < 0:
            return None, None, f"Negative concentration: {text!r}"
        if unit is None:
            return None, None, f"Unrecognized concentration unit in {text!r}"
        return num, unit, None

    return None, None, f"Invalid concentration value: {text!r}"


def to_molar(value: float | None, unit: str | None) -> tuple[float | None, str | None]:
    """Convert a molar concentration value + unit to Molar (M)."""
    if value is None:
        return None, None
    if math.isnan(value) or math.isinf(value) or value < 0:
        return None, f"Invalid numeric concentration: {value}"
    if value == 0.0:
        return 0.0, None
    canon = canonicalize_unit(unit)
    if canon is None or canon not in MOLAR_UNIT_TO_M:
        return None, f"Missing or non-molar concentration unit: {unit!r}"
    return value * MOLAR_UNIT_TO_M[canon], None


def to_base_concentration(
    value: float | None, unit: str | None
) -> tuple[float | None, str, str | None]:
    """Convert concentration to canonical base unit for its dimension (M for molar, g/L for mass, % for percent).

    Returns (base_value, dimension, error_message).
    """
    if value is None:
        return None, "unknown", None
    if math.isnan(value) or math.isinf(value) or value < 0:
        return None, "unknown", f"Invalid numeric concentration: {value}"
    canon = canonicalize_unit(unit)
    if value == 0.0:
        dim = unit_dimension(canon) if canon else "molar"
        return 0.0, dim, None
    if canon is None:
        return None, "unknown", f"Missing or unsupported concentration unit: {unit!r}"
    if canon in MOLAR_UNIT_TO_M:
        return value * MOLAR_UNIT_TO_M[canon], "molar", None
    if canon in MASS_UNIT_TO_G_PER_L:
        return value * MASS_UNIT_TO_G_PER_L[canon], "mass", None
    if canon == "%":
        return value, "percent", None
    return None, "unknown", f"Unsupported concentration unit: {unit!r}"


def from_molar(molar_value: float, target_unit: str = "uM") -> float:
    """Convert Molar (M) concentration into the requested molar display unit."""
    canon = canonicalize_unit(target_unit)
    if canon is None or canon not in MOLAR_UNIT_TO_M:
        raise ValueError(f"Unsupported molar target unit: {target_unit!r}")
    return molar_value / MOLAR_UNIT_TO_M[canon]


def from_base_concentration(base_value: float, dimension: str, target_unit: str) -> float:
    """Convert canonical base concentration into target display unit within the same dimension."""
    canon = canonicalize_unit(target_unit)
    if dimension == "molar":
        if canon not in MOLAR_UNIT_TO_M:
            raise ValueError(f"Target unit {target_unit!r} is not molar.")
        return base_value / MOLAR_UNIT_TO_M[canon]
    if dimension == "mass":
        if canon not in MASS_UNIT_TO_G_PER_L:
            raise ValueError(f"Target unit {target_unit!r} is not mass concentration.")
        return base_value / MASS_UNIT_TO_G_PER_L[canon]
    return base_value


def molar_to_p_metric(molar_value: float | None) -> float | None:
    """Compute pIC50 / pEC50 = -log10(Molar). Strictly for positive molar values."""
    if molar_value is None or molar_value <= 0 or not math.isfinite(molar_value):
        return None
    return -math.log10(molar_value)


def normalize_control_type(raw: object) -> str:
    """Standardize common control type labels while preserving custom labels."""
    if raw is None:
        return "treatment"
    text = str(raw).strip()
    if not text or text.lower() in {"nan", "none", "null", "na", "n/a"}:
        return "treatment"
    low = text.lower().replace("-", "_").replace(" ", "_")
    if low in {
        "vehicle",
        "dmso",
        "neg",
        "negative",
        "negative_control",
        "neg_ctrl",
        "neutral",
        "untreated",
        "ctrl",
        "control",
        "max_signal",
        "high_control",
    }:
        return "vehicle"
    if low in {
        "positive",
        "pos",
        "positive_control",
        "pos_ctrl",
        "kill",
        "staurosporine",
        "cytotoxic",
        "min_signal",
        "low_control",
        "inhibitor_control",
    }:
        return "positive"
    if low in {"blank", "empty", "media", "media_only", "background", "no_cells", "buffer"}:
        return "blank"
    if low in {"t0", "time0", "time_zero", "day0", "day_0", "baseline", "tz"}:
        return "time_zero"
    if low in {"treatment", "compound", "test", "sample", "drug"}:
        return "treatment"
    return low

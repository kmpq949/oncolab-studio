# Scientific & Software Acceptance Criteria — OncoLab Studio v0.1.0

> Established **prior** to running validation suites. Software verification (deterministic synthetic ground truth and code invariants) is strictly separated from scientific validation on real bench experimental data.

## 1. Software Verification Criteria (Automated — Mandatory for v0.1.0 Release)

| ID | Category | Criterion | Tolerance / Requirement |
|---|---|---|---|
| `SV-01` | Unit Conversion | Molar conversion (`M`, `mM`, `uM`/`µM`, `nM`, `pM`, `fM`) and `pIC50 = -log10(M)` | Relative error `< 1e-12` |
| `SV-02` | Normalization Integrity | Raw values retained unmodified; normalized values never silently clipped below `0%` or above `100%` | Exact preservation of `< 0` and `> 100` values |
| `SV-03` | 4PL Strongly Active Curve | Recovery of known `IC50`, `Hill`, `Top`, `Bottom` on noiseless and low-noise (`SD <= 2%`) synthetic curves | `|log10(IC50_est) - log10(IC50_true)| <= 0.05` (<= 12% potency error), `|Top/Bottom err| <= 3%`, `R² >= 0.98` |
| `SV-04` | 3PL / 4PL / 5PL Comparison | Asymmetric 5PL synthetic curve selects 5PL via AICc over 4PL when asymmetry is strong (`s = 2.5`) and recovers true `EC50` midpoint | `|log10(EC50_est) - log10(EC50_true)| <= 0.08`; `AICc(5PL) < AICc(4PL) - 2` |
| `SV-05` | Increasing Response Curve | Agonist / biomarker activation curve (`EC50`) fits with increasing direction | `|log10(EC50_est) - log10(EC50_true)| <= 0.05` |
| `SV-06` | Partial Responder | Curve plateauing at `60%` viability (`40%` max inhibition) distinguishes Relative `IC50` (in-range) from Absolute `IC50` (`not_reached`) | Relative `IC50` accurate within `0.08` log units; Absolute `IC50` status = `not_reached` (never fabricated) |
| `SV-07` | Inactive Compound | Flat response (`100% ± 3%` viability) flagged as `flat_or_weak_response` | Potency status = `not_estimable`; never emits confident `IC50` |
| `SV-08` | Out-of-Range Thresholds | Curve whose `IC50`/`IC90` lies beyond tested concentration range | Reports `above_tested_range` (`> max_tested`) or `below_tested_range` (`< min_tested`) rather than an unqualified precise number |
| `SV-09` | Cytostatic vs Cytotoxic (`GI50`/`TGI`/`LC50`/`GR50`) | With valid background-subtracted `T0` and vehicle growth (`N_veh = 4 * N_T0`): cytostatic compound reaches `TGI`/`GR ≈ 0` (`LC50` = `not_reached`); cytotoxic compound reaches `LC50` (`GR < 0`) | `|log10(GI50_est) - log10(GI50_true)| <= 0.06`, `|log10(GR50_est) - log10(GR50_true)| <= 0.06`, `|GRmax_err| <= 0.05` |
| `SV-10` | Growth Metric Guardrails | Missing `T0` OR non-growing vehicle controls (`N_veh <= N_T0 * 1.05`) | `GI50`, `TGI`, `LC50`, `GR50` strictly disabled with explicit reason; never substitutes endpoint viability |
| `SV-11` | Biological vs Technical Replicates | Multi-plate / multi-biological-replicate dataset | Preserves biological replicate identity; computes per-replicate fits + aggregate summary; never treats technical wells as independent biological replicates in bootstrap CIs |
| `SV-12` | Robust Regression & Outlier Audit | Single extreme outlier well (`+60%` spike) | Detected as candidate outlier; NOT excluded automatically; robust loss (`soft_l1`/`huber`) limits potency bias; explicit user approval records exclusion in audit trail |
| `SV-13` | Assay QC Metrics | Known control distributions & synthetic edge effect | `Z'`, `SSMD`, `%CV`, `S/B` match analytical formulas to `< 1e-9`; edge-effect flag triggers when border wells shift by `>= 15%` (`p < 0.05`) |
| `SV-14` | Import & Plate Map Integrity | CSV, Excel, Parquet, raw 8×12 matrix, plate map merge, mixed units | Zero silent drops; duplicates, missing values, unmatched wells, and unit issues reported in validation report |
| `SV-15` | Reproducibility & Round-Trip | Save project → export ZIP → reopen → reproduce analysis run | Bit-identical normalized tables and fitted parameters (`< 1e-9` drift) with SHA-256 checksum verification |
| `SV-16` | Security Boundaries | Non-localhost `Origin`, path traversal `../`, optional auth token, AI default state | Non-localhost Origin → `403`; traversal → `403`; AI disabled by default (`ai_enabled == False`) |
| `SV-17` | End-to-End Browser Workflow | Full 15-step Definition of Done in headless Chromium | All 15 steps succeed with zero console/page errors |

## 2. Scientific Validation Criteria (Deferred to Institutional Real-Data Phase)

Synthetic verification alone does **not** establish scientific validity on real laboratory data. Full scientific validation requires:
1. Head-to-head cross-validation of at least 25 real oncology CTG / CTG-3D / HCI assay plates against GraphPad Prism (v10+) and the published Hafner et al. `GRmetrics` R/Python reference (`|ΔpIC50| <= 0.05`, `|Δlog10(GR50)| <= 0.05`).
2. Scientist usability review across bench oncology workflows (cytotoxic, cytostatic, partial responder, poor-growth organoid, and noisy primary cell assays).
3. Formal institutional IQ/OQ/PQ sign-off if ever considered for regulated use.

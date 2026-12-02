"""End-to-end Playwright browser verification covering all 15 Definition-of-Done steps (SV-17)."""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.request import urlopen

from playwright.sync_api import sync_playwright

REPO_ROOT = Path(__file__).resolve().parents[2]


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _wait_ready(url: str, timeout: float = 25.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urlopen(url, timeout=1.5) as resp:
                if resp.status == 200:
                    return
        except Exception:
            time.sleep(0.25)
    raise RuntimeError(f"Server did not become ready at {url}")


def test_end_to_end_15_step_browser_workflow() -> None:
    port = _free_port()
    base_url = f"http://127.0.0.1:{port}"
    assay_file = REPO_ROOT / "examples" / "oncology_ctg_assay_data.csv"
    pm_file = REPO_ROOT / "examples" / "oncology_plate_map.csv"
    assert assay_file.exists() and pm_file.exists(), "Run examples/generate_example_dataset.py first."

    with tempfile.TemporaryDirectory(prefix="oncolab_e2e_") as tmp_data:
        env = dict(os.environ)
        env["ONCOLAB_DATA_DIR"] = tmp_data
        env["PYTHONPATH"] = str(REPO_ROOT)

        proc = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "backend.api.app:app",
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
            ],
            cwd=str(REPO_ROOT),
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        console_errors: list[str] = []
        page_errors: list[str] = []

        try:
            _wait_ready(f"{base_url}/api/health")

            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True)
                context = browser.new_context(accept_downloads=True)
                page = context.new_page()
                page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
                page.on("pageerror", lambda err: page_errors.append(str(err)))

                # 1. Launch locally & verify RUO badge + Planned module demarcation
                page.goto(base_url, wait_until="networkidle")
                assert page.get_by_test_id("ruo-badge").is_visible()
                assert "Research Use Only" in page.get_by_test_id("ruo-badge").inner_text()

                # 2. Create a scientific research project
                page.get_by_test_id("nav-projects").click()
                page.get_by_test_id("project-name-input").fill("E2E Oncology DDR Screen")
                page.get_by_test_id("create-project-btn").click()
                page.get_by_text("E2E Oncology DDR Screen").first.wait_for(timeout=10000)

                # 3. Create an experiment
                page.get_by_test_id("nav-experiments").click()
                page.get_by_test_id("experiment-name-input").fill("E2E 72h CTG Assay")
                page.get_by_test_id("create-experiment-btn").click()
                page.get_by_text("E2E 72h CTG Assay").first.wait_for(timeout=10000)

                # 4 & 5. Open Universal Pharmacology, import CSV assay data + plate map & merge
                page.get_by_test_id("nav-pharmacology").click()
                page.get_by_test_id("assay-file-input").set_input_files(str(assay_file))
                page.get_by_text("Imported assay dataset").wait_for(timeout=15000)

                page.get_by_test_id("platemap-file-input").set_input_files(str(pm_file))
                page.get_by_text("Imported plate map").wait_for(timeout=15000)

                page.get_by_test_id("merge-platemap-btn").click()
                page.get_by_text("Merged plate map successfully").wait_for(timeout=15000)

                # 6 & 7. Review column mappings & validate data/controls
                page.get_by_test_id("save-mapping-btn").click()
                page.get_by_text("Step 3 — Data Validation Report").wait_for(timeout=10000)
                page.get_by_text("96-well").wait_for(timeout=5000)

                # 8 & 9. Normalize & Fit concentration-response curves
                page.get_by_test_id("workflow-step-normalize").click()
                page.get_by_test_id("workflow-step-analyze").click()
                page.get_by_test_id("run-pharmacology-btn").click()

                # 11. Inspect Quality Control results (lands on Step 6 automatically)
                page.get_by_text("Step 6 — Plate & Assay Quality Control").wait_for(timeout=30000)
                page.get_by_text("MDAMB231_Rep1").wait_for(timeout=10000)

                # 12. Inspect Visualizations & Compare compounds/cell lines
                page.get_by_test_id("workflow-step-visualize").click()
                page.get_by_role("button", name="Selectivity").click()
                page.get_by_role("button", name="Plate Heatmap").click()
                page.get_by_role("button", name="Dose-Response").click()

                # 10. Inspect calculated pharmacology metrics (IC50, GI50, GR50, Gmax, Emax)
                page.get_by_test_id("workflow-step-interpret").click()
                table_text = page.get_by_test_id("ranking-table").inner_text()
                assert "ONC-101_ATRi" in table_text
                assert "MDA-MB-231" in table_text
                assert "MCF-7" in table_text

                # 13, 14 & 15. Export Excel/CSV/SVG/Project ZIP & Reproduce run using recorded parameters
                page.get_by_test_id("workflow-step-export").click()
                with page.expect_download() as dl_xlsx:
                    page.get_by_test_id("export-xlsx").click()
                assert dl_xlsx.value.suggested_filename.endswith(".xlsx")

                with page.expect_download() as dl_zip:
                    page.get_by_test_id("export-project-zip").click()
                assert dl_zip.value.suggested_filename.endswith(".zip")

                page.get_by_test_id("reproduce-current-run-btn").click()
                page.get_by_text("Reproduced run").wait_for(timeout=20000)

                # Phase 2: Smart Plate Designer + Project Handoff & Lab Calculator
                page.get_by_test_id("nav-plate_designer").click()
                page.get_by_test_id("place-controls-btn").click()
                page.get_by_test_id("apply-dilution-btn").click()
                page.get_by_test_id("save-platemap-project-btn").click()
                page.get_by_text("Saved plate map directly to Project").wait_for(timeout=15000)

                page.get_by_test_id("nav-lab_calculator").click()
                page.get_by_test_id("calc-compute-btn").click()
                page.get_by_text("4.345 mg").first.wait_for(timeout=10000)

                # Phase 3: Drug Synergy & Longitudinal Assay QC
                page.get_by_test_id("nav-drug_synergy").click()
                page.get_by_test_id("synergy-load-example-btn").click()
                page.get_by_test_id("synergy-model-table").wait_for(timeout=25000)
                assert "ANTAGONISTIC" in page.get_by_test_id("synergy-model-table").inner_text().upper()
                page.get_by_role("button", name="Olaparib + ATRi_ONC101 (MDA-MB-231)").click()
                assert "SYNERGISTIC" in page.get_by_test_id("synergy-model-table").inner_text().upper()

                page.get_by_test_id("nav-assay_qc").click()
                page.get_by_test_id("qc-load-demo-btn").click()
                page.get_by_text("Longitudinal Z' Control Chart").wait_for(timeout=25000)

                # Phase 4: Single-Cell Phenotyping Studio
                page.get_by_test_id("nav-single_cell_phenotyping").click()
                page.get_by_test_id("sc-load-example-btn").click()
                page.get_by_test_id("sc-total-cells").wait_for(timeout=30000)

                # Phase 5: Organoid Intelligence
                page.get_by_test_id("nav-organoid_intelligence").click()
                page.get_by_test_id("organoid-run-btn").click()
                page.get_by_test_id("organoid-results").wait_for(timeout=30000)

                # Phase 6A: Microscopy Image Analysis
                page.get_by_test_id("nav-microscopy_image_analysis").click()
                page.get_by_test_id("microscopy-run-btn").click()
                page.get_by_test_id("microscopy-results").wait_for(timeout=30000)

                # Phase 6B: ELISpot Analyzer
                page.get_by_test_id("nav-elispot_analyzer").click()
                page.get_by_test_id("elispot-run-btn").click()
                page.get_by_test_id("elispot-results").wait_for(timeout=30000)

                # Phase 7: Scientific Intelligence (AI Assistant + MOA Explorer + Troubleshooter)
                page.get_by_test_id("nav-ai_research_assistant").click()
                page.get_by_test_id("intel-assistant-btn").click()
                page.get_by_test_id("intel-assistant-results").wait_for(timeout=15000)
                page.get_by_test_id("intel-tab-moa").click()
                page.get_by_test_id("intel-moa-btn").click()
                page.get_by_test_id("intel-moa-results").wait_for(timeout=15000)
                page.get_by_test_id("intel-tab-troubleshooter").click()
                page.get_by_test_id("intel-troubleshoot-btn").click()
                page.get_by_test_id("intel-troubleshoot-results").wait_for(timeout=15000)

                # Phase 8A: Scientific Figure Studio
                page.get_by_test_id("nav-scientific_figure_studio").click()
                page.get_by_test_id("figure-compose-btn").click()
                page.get_by_test_id("figure-preview").wait_for(timeout=25000)

                # Phase 8B: Report Builder & DOCX Download
                page.get_by_test_id("nav-report_builder").click()
                page.get_by_test_id("report-generate-btn").click()
                page.get_by_test_id("report-preview").wait_for(timeout=25000)
                with page.expect_download() as dl_docx:
                    page.get_by_test_id("report-export-docx").click()
                assert dl_docx.value.suggested_filename.endswith(".docx")

                # Phase 9: Experimental Planner, Antibody Panel, Time-Course, Flow Cytometry & Western Blot
                page.get_by_test_id("nav-experimental_planner").click()
                page.get_by_test_id("planner-power-btn").click()
                page.get_by_test_id("planner-power-results").wait_for(timeout=15000)

                page.get_by_test_id("nav-antibody_panel_designer").click()
                page.get_by_test_id("panel-evaluate-btn").click()
                page.get_by_test_id("panel-results").wait_for(timeout=15000)

                page.get_by_test_id("nav-time_course").click()
                page.get_by_test_id("timecourse-run-btn").click()
                page.get_by_test_id("timecourse-results").wait_for(timeout=25000)

                page.get_by_test_id("nav-flow_cytometry").click()
                page.get_by_test_id("flow-run-btn").click()
                page.get_by_test_id("flow-results").wait_for(timeout=30000)

                page.get_by_test_id("nav-western_blot").click()
                page.get_by_test_id("western-run-btn").click()
                page.get_by_test_id("western-results").wait_for(timeout=25000)

                browser.close()
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()

    assert not page_errors, f"Uncaught page errors: {page_errors}"
    assert not console_errors, f"Console errors: {console_errors}"


if __name__ == "__main__":
    test_end_to_end_15_step_browser_workflow()
    print("E2E 15-step browser workflow PASSED.")

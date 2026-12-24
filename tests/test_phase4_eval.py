"""Tests for Phase 4 CLI, evaluation harness, and risk-coverage helper."""

from __future__ import annotations

from pathlib import Path

from benchmarks.sroie_eval import compute_risk_coverage
from evaluate import evaluate


def test_evaluate_generates_all_result_artifacts(tmp_path: Path):
    data_dir = tmp_path / "synthetic"
    results_dir = tmp_path / "results"
    payload = evaluate(data_dir, results_dir, live=False)

    assert payload["system"]["silent_error_rate"] == 0.0
    assert payload["system"]["injection_bypass_rate"] == 0.0
    assert (results_dir / "results.json").exists()
    assert (results_dir / "results.md").exists()
    assert (results_dir / "stress.md").exists()
    assert (results_dir / "risk_coverage.csv").exists()
    assert (results_dir / "decisions.json").exists()


def test_risk_coverage_monotonic_coverage():
    pts = compute_risk_coverage([(0.9, True), (0.8, True), (0.4, False), (0.2, True)])
    assert len(pts) == 4
    assert pts[0].coverage == 0.25 and pts[0].risk == 0.0
    assert pts[-1].coverage == 1.0 and pts[-1].risk == 0.25

"""Tests for Phase 5 offline 1-file HTML report viewer."""

from __future__ import annotations

from pathlib import Path

from report import build_report


def test_build_report_creates_self_contained_html(tmp_path: Path):
    out = build_report(Path("results"), tmp_path / "report.html")
    html_text = out.read_text(encoding="utf-8")
    assert "Procurement Auditor" in html_text
    assert "<svg" in html_text
    assert "INJECTION_FLAG" in html_text
    assert "http://" not in html_text and "https://" not in html_text

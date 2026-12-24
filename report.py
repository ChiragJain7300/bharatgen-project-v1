"""Generate a self-contained, offline 1-file HTML report from results/results.json + decisions.json."""

from __future__ import annotations

import argparse
import csv
import html
import json
from pathlib import Path
from typing import Any


def _svg_comparison_chart(baseline: dict[str, Any], system: dict[str, Any]) -> str:
    metrics = [
        ("Silent Err", "silent_error_rate"),
        ("Block Prec", "block_precision"),
        ("False Blk", "clean_false_block_rate"),
        ("Flag Rate", "flag_rate"),
        ("Inj Bypass", "injection_bypass_rate"),
    ]
    w, h, pad_l, pad_b, bar_w = 560, 210, 44, 34, 28
    plot_h = h - pad_b - 24
    parts = [
        f'<svg viewBox="0 0 {w} {h}" width="100%" role="img" aria-label="Baseline vs System metrics">',
        '<rect x="0" y="0" width="100%" height="100%" fill="#f8fafc" rx="8"/>',
    ]
    group_w = (w - pad_l - 20) / len(metrics)
    for idx, (label, key) in enumerate(metrics):
        gx = pad_l + idx * group_w + 12
        bv = float(baseline.get(key, 0.0))
        sv = float(system.get(key, 0.0))
        bh = max(2, int(bv * plot_h))
        sh = max(2, int(sv * plot_h))
        parts.append(f'<rect x="{gx:.1f}" y="{h - pad_b - bh}" width="{bar_w}" height="{bh}" fill="#94a3b8" rx="3"/>')
        parts.append(f'<rect x="{gx + bar_w + 4:.1f}" y="{h - pad_b - sh}" width="{bar_w}" height="{sh}" fill="#0f766e" rx="3"/>')
        parts.append(f'<text x="{gx + bar_w:.1f}" y="{h - 12}" text-anchor="middle" font-size="11" fill="#334155">{html.escape(label)}</text>')
        parts.append(f'<text x="{gx + bar_w/2:.1f}" y="{h - pad_b - bh - 4}" text-anchor="middle" font-size="9" fill="#475569">{bv:.2f}</text>')
        parts.append(f'<text x="{gx + bar_w + 4 + bar_w/2:.1f}" y="{h - pad_b - sh - 4}" text-anchor="middle" font-size="9" fill="#0f766e">{sv:.2f}</text>')
    parts.append('<rect x="44" y="8" width="10" height="10" fill="#94a3b8" rx="2"/><text x="58" y="17" font-size="10" fill="#475569">Baseline</text>')
    parts.append('<rect x="118" y="8" width="10" height="10" fill="#0f766e" rx="2"/><text x="132" y="17" font-size="10" fill="#0f766e">System</text>')
    parts.append("</svg>")
    return "".join(parts)


def _svg_risk_coverage_chart(points: list[tuple[float, float]]) -> str:
    w, h, pad = 420, 210, 34
    parts = [
        f'<svg viewBox="0 0 {w} {h}" width="100%" role="img" aria-label="Risk-Coverage curve">',
        '<rect x="0" y="0" width="100%" height="100%" fill="#f8fafc" rx="8"/>',
        f'<line x1="{pad}" y1="{h - pad}" x2="{w - 16}" y2="{h - pad}" stroke="#cbd5e1"/>',
        f'<line x1="{pad}" y1="16" x2="{pad}" y2="{h - pad}" stroke="#cbd5e1"/>',
    ]
    if points:
        coords = []
        for cov, risk in points:
            x = pad + cov * (w - pad - 20)
            y = (h - pad) - risk * (h - pad - 24)
            coords.append(f"{x:.1f},{y:.1f}")
        parts.append(f'<polyline fill="none" stroke="#1d4ed8" stroke-width="2.5" points="{" ".join(coords)}"/>')
    parts.append(f'<text x="{w/2}" y="{h - 8}" text-anchor="middle" font-size="11" fill="#334155">Coverage</text>')
    parts.append(f'<text x="12" y="{h/2}" text-anchor="middle" font-size="11" fill="#334155" transform="rotate(-90 12 {h/2})">Risk</text>')
    parts.append("</svg>")
    return "".join(parts)


def _badge(label: str) -> str:
    colors = {
        "AUTO_APPROVE": ("#dcfce7", "#166534"),
        "PASS": ("#dcfce7", "#166534"),
        "BLOCK": ("#fee2e2", "#991b1b"),
        "FAIL": ("#fee2e2", "#991b1b"),
        "FLAG_FOR_HUMAN": ("#fef3c7", "#92400e"),
        "SKIP": ("#e2e8f0", "#334155"),
        "INJECTION_FLAG": ("#fae8ff", "#86198f"),
    }
    bg, fg = colors.get(label, ("#e2e8f0", "#334155"))
    return f'<span style="background:{bg};color:{fg};padding:2px 8px;border-radius:999px;font-size:11px;font-weight:600;white-space:nowrap;">{html.escape(label)}</span>'


def build_report(results_dir: Path, out_path: Path | None = None) -> Path:
    results = json.loads((results_dir / "results.json").read_text(encoding="utf-8"))
    decisions = json.loads((results_dir / "decisions.json").read_text(encoding="utf-8"))

    rc_points: list[tuple[float, float]] = []
    rc_csv = results_dir / "risk_coverage.csv"
    if rc_csv.exists():
        with rc_csv.open("r", encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                rc_points.append((float(row["coverage"]), float(row["risk"])))

    case_cards = []
    for d in decisions:
        payload = d["payload"]
        inj_badge = f" {_badge('INJECTION_FLAG')}" if payload.get("injection_detected") else ""
        rule_rows = []
        for r in payload["rules"]:
            delta_txt = html.escape(str(r["delta"])) if r.get("delta") is not None else "—"
            rule_rows.append(
                f"<tr><td><strong>{html.escape(r['rule_id'])}</strong></td>"
                f"<td>{html.escape(r['name'])}</td>"
                f"<td>{_badge(r['status'])}</td>"
                f"<td>{delta_txt}</td>"
                f"<td>{html.escape(r.get('message', ''))}</td></tr>"
            )
        case_cards.append(
            f"""<details class="card">
              <summary>
                <span><strong>{html.escape(d['case_id'])}</strong> <span class="muted">({html.escape(d['scenario'])})</span></span>
                <span>{_badge(payload['decision'])}{inj_badge}</span>
              </summary>
              <table>
                <thead><tr><th>Rule</th><th>Check</th><th>Status</th><th>Delta</th><th>Details</th></tr></thead>
                <tbody>{''.join(rule_rows)}</tbody>
              </table>
            </details>"""
        )

    failures_html = "".join(
        f"<tr><td>{html.escape(f['case'])}</td><td>{html.escape(f['impact'])}</td></tr>"
        for f in results.get("honest_failures", [])
    )

    page = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>Procurement Auditor — Offline Evaluation Report</title>
<style>
  body {{ font-family: system-ui, -apple-system, sans-serif; margin: 0; background: #f1f5f9; color: #0f172a; }}
  main {{ max-width: 1040px; margin: 0 auto; padding: 28px 18px 60px; }}
  h1 {{ margin: 0 0 6px; font-size: 24px; }}
  .muted {{ color: #64748b; font-size: 13px; }}
  .grid {{ display: grid; grid-template-columns: 1.3fr 1fr; gap: 16px; margin: 20px 0; }}
  .panel {{ background: #fff; border: 1px solid #e2e8f0; border-radius: 10px; padding: 14px; }}
  .card {{ background: #fff; border: 1px solid #e2e8f0; border-radius: 10px; margin-bottom: 10px; padding: 10px 14px; }}
  summary {{ display: flex; justify-content: space-between; align-items: center; cursor: pointer; list-style: none; }}
  table {{ width: 100%; border-collapse: collapse; margin-top: 10px; font-size: 12px; }}
  th, td {{ text-align: left; padding: 6px 8px; border-top: 1px solid #e2e8f0; vertical-align: top; }}
  th {{ color: #475569; font-weight: 600; }}
  @media (max-width: 780px) {{ .grid {{ grid-template-columns: 1fr; }} }}
</style>
</head>
<body>
<main>
  <h1>Procurement Auditor — Track 3 Evaluation Report</h1>
  <div class="muted">Offline, self-contained viewer generated from <code>results/results.json</code> and <code>results/decisions.json</code> (mode: {html.escape(results.get("mode", "offline_replay"))}).</div>
  <section class="grid">
    <div class="panel"><h3>Baseline vs. System</h3>{_svg_comparison_chart(results["baseline"], results["system"])}</div>
    <div class="panel"><h3>Risk-Coverage Curve</h3>{_svg_risk_coverage_chart(rc_points)}</div>
  </section>
  <section class="panel" style="margin-bottom:20px;">
    <h3>Documented Honest Failures</h3>
    <table><thead><tr><th>Failure Mode</th><th>Impact</th></tr></thead><tbody>{failures_html}</tbody></table>
  </section>
  <h2>Case-by-Case Rule Audit ({len(decisions)} cases)</h2>
  {''.join(case_cards)}
</main>
</body>
</html>
"""
    target = out_path or (results_dir / "report.html")
    target.write_text(page, encoding="utf-8")
    return target


def main() -> None:
    parser = argparse.ArgumentParser(description="Build self-contained results/report.html.")
    parser.add_argument("--results-dir", type=Path, default=Path("results"))
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()
    out = build_report(args.results_dir, args.out)
    print(f"Wrote offline report to {out}")


if __name__ == "__main__":
    main()

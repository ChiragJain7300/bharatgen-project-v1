"""Public benchmark slice helper & selective prediction (risk-coverage) metrics for SROIE."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class RiskCoveragePoint:
    coverage: float
    risk: float
    threshold: float


def compute_risk_coverage(
    records: list[tuple[float, bool]],
) -> list[RiskCoveragePoint]:
    """Compute selective prediction risk-coverage curve from (confidence, is_correct) pairs."""
    if not records:
        return []
    ordered = sorted(records, key=lambda x: x[0], reverse=True)
    total = len(ordered)
    points: list[RiskCoveragePoint] = []
    errors = 0
    for idx, (conf, correct) in enumerate(ordered, start=1):
        if not correct:
            errors += 1
        points.append(
            RiskCoveragePoint(
                coverage=round(idx / total, 4),
                risk=round(errors / idx, 4),
                threshold=round(conf, 4),
            )
        )
    return points

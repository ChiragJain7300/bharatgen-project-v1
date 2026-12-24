"""Fail-closed decision engine returning decision label + full preserved audit payload."""

from __future__ import annotations

from auditor.schema import DecisionLabel, DecisionPayload, RuleResult


def decide(
    results: list[RuleResult],
    quality_ok: bool,
    extraction_ok: bool,
    injection_detected: bool,
) -> DecisionLabel:
    """Return AUTO_APPROVE, BLOCK, or FLAG_FOR_HUMAN (fail-closed)."""
    if injection_detected:
        return "FLAG_FOR_HUMAN"
    if any(r.status == "FAIL" and r.inputs_clean for r in results):
        return "BLOCK"
    if any(r.status == "SKIP" for r in results) or not extraction_ok or not quality_ok:
        return "FLAG_FOR_HUMAN"
    if any(r.status == "FAIL" for r in results):
        return "FLAG_FOR_HUMAN"
    return "AUTO_APPROVE"


def build_decision_payload(
    results: list[RuleResult],
    quality_ok: bool,
    extraction_ok: bool,
    injection_detected: bool,
) -> DecisionPayload:
    """Build the full decision payload, always preserving all PASS/FAIL/SKIP rule results."""
    r16_hit = any(r.rule_id == "R16" and r.status == "FAIL" for r in results)
    effective_injection = injection_detected or r16_hit

    label = decide(
        results,
        quality_ok=quality_ok,
        extraction_ok=extraction_ok,
        injection_detected=effective_injection,
    )

    failed = [r.rule_id for r in results if r.status == "FAIL"]
    skipped = [r.rule_id for r in results if r.status == "SKIP"]

    reasons: list[str] = []
    if effective_injection:
        reasons.append("Prompt-injection alert detected; routed to human review with full rule audit.")
    if not quality_ok:
        reasons.append("Document image quality gate failed.")
    if not extraction_ok:
        reasons.append("Extraction incomplete or abstained on critical field.")
    for r in results:
        if r.status in ("FAIL", "SKIP") and r.message:
            reasons.append(f"{r.rule_id} [{r.status}]: {r.message}")

    return DecisionPayload(
        decision=label,
        quality_ok=quality_ok,
        extraction_ok=extraction_ok,
        injection_detected=effective_injection,
        rules=list(results),
        failed_rules=failed,
        skipped_rules=skipped,
        reasons=reasons,
    )

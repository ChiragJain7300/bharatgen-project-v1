# AGENTS.md — Procurement Auditor (Track 3: Zero Silent Errors)

Repository guidelines for coding agents working on the **Procurement Auditor** built for the **Patram Innovision Hackathon 2026** (BharatGen / `bharatgenai/Patram1.5-7B`).

## Mission & Architecture
- **Core thesis:** Patram 1.5 handles visual document parsing, structured extraction, and abstention. Deterministic Python enforces all math, compliance, and fail-closed approval.
- **Never** ask an LLM/VLM to do arithmetic, checksum validation, or final approval decisions inside the system pipeline (only in the single-prompt baseline used for fair comparison).
- See [BUILD_PLAN.md](BUILD_PLAN.md) for the full design, rule list (`R1`–`R16`), and Dec 24–27 freeze schedule.

## Non-Negotiable Invariants
1. **Fail closed:** Only return `AUTO_APPROVE` when all required rules ran and returned `PASS`, `quality_ok=True`, `extraction_ok=True`, and `injection_detected=False`.
2. **Never coerce `SKIP` to `PASS`:** Missing inputs, ambiguous line-item alignment, or unverified fields must emit `SKIP` and route to `FLAG_FOR_HUMAN`.
3. **Preserve audit logs on injection:** When `injection_detected=True`, return `FLAG_FOR_HUMAN` and **still attach** all `PASS`/`FAIL`/`SKIP` rule results so reviewers see both the prompt-injection alert and any underlying discrepancies.
4. **Exact money math:** Use `decimal.Decimal` for all currency, quantity, unit price, and tax calculations. Never use `float` for money.
5. **Config-driven compliance:** Load tolerances, state codes, HSN rules, and date-aware GST slabs from `config/rules.yaml`. Do not hardcode tax rates in rule logic.
6. **Versioned prompts:** Store all Patram prompts in `config/prompts.yaml` with explicit version IDs (`ocr3_v1`, `kv_json_v1`, `crop_v1`, `baseline_v1`). Changing a prompt requires bumping its version ID so cache keys never collide.
7. **Cache-first reproducibility:** Persist every raw Patram response in `data/cache/raw/` keyed by `sha256(image_bytes + prompt_version)`. Offline replay must work without a GPU.
8. **Safe data only:** Use only synthetic triplets and properly licensed public datasets (e.g., SROIE). Never generate, download, or commit real Aadhaar, PAN, bank, or medical records.

## Key Modules & Boundaries
- `src/auditor/schema.py` — Pydantic v2 models (`ExtractionResult`, line items, `RuleResult`, `Decision`).
- `src/auditor/normalize.py` — Indian number formatting (`1,25,000.00`), `DD/MM/YYYY`, `₹`/`Rs.` stripping into `Decimal`.
- `src/auditor/gst.py` — GSTIN regex, Luhn mod-36 checksum, and date-aware GST slab validation.
- `src/auditor/quality.py` — OpenCV blur, skew, brightness, and blank-page gates.
- `src/auditor/patram.py` — Patram 1.5 client (HF Transformers / vLLM) + disk-cache replay client.
- `src/auditor/crop.py` — Header, totals, and line-item band cropping for targeted retry.
- `src/auditor/extract.py` — Dual-pass extraction (`ocr3_v1` + `kv_json_v1`), abstention parsing, 1× retry.
- `src/auditor/rules.py` — Deterministic `R1`–`R16` checks returning `PASS` / `FAIL` / `SKIP` with `inputs_clean`.
- `src/auditor/decide.py` — Fail-closed decision engine returning decision + full audit payload.
- `src/auditor/pairing.py` — PO reference match → filename fallback → `UNPAIRED`.

## Commands & Verification
- Run unit tests: `pytest -q`
- Run offline evaluation (cached replay, no GPU needed): `python evaluate.py`
- Run live evaluation (requires 20 GB+ GPU & Patram weights): `python evaluate.py --live`
- Run CLI on a folder: `python run.py <input_dir>`
- Before committing changes to rules, normalization, GST, or decision logic:
  1. Add or update unit tests in `tests/`.
  2. Run `pytest -q` and confirm all tests pass.
  3. Never silently alter `results/` outputs—regenerate them via `python evaluate.py`.
- **Commit per phase:** Make one focused, verified git commit at the end of each phase from [BUILD_PLAN.md](BUILD_PLAN.md) rather than cramming multiple phases into a single commit (e.g., `feat(phase-1): scaffold config and deterministic core`).

## Coding Conventions
- Python 3.11+, type hints on all public functions, Pydantic v2 for schemas.
- Keep functions small, deterministic, and pure in `normalize.py`, `gst.py`, `rules.py`, and `decide.py`.
- Avoid brittle native dependencies: if `weasyprint` fails to install, use ReportLab for both synthetic PDF templates rather than blocking progress.
- Keep documentation concise and honest—explicitly document known failure modes rather than hiding them.

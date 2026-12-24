# Procurement Auditor — Build Plan (Patram Innovision Hackathon 2026)

- **Target Track:** Track 3 — *Zero silent errors* (`bharatgenai/Patram1.5-7B`)
- **Hackathon Window:** 18–28 December 2026 (freeze & submit on **27 December 2026**)
- **Core Thesis:** Patram 1.5 parses visual pages into structured outputs and abstention signals; deterministic Python (`Decimal` + `pytest` rules) enforces math, compliance, and fail-closed approval.

---

## 1. Non-Negotiable Design Principles

1. **Fail closed:** A set can be `AUTO_APPROVE` only if all required rules ran and passed. Missing checks (`SKIP`) never count as passes.
2. **Separate failure classes:** Keep **extraction/OCR errors**, **business discrepancies** (qty/price/PO mismatches), **compliance errors** (GSTIN/HSN/slab), and **prompt-injection alerts** distinct with explicit actions.
3. **Cache-first reproducibility:** Persist every raw Patram response to `data/cache/raw/` keyed by `sha256(image_bytes + prompt_version)`. Judges can run offline replay without a 20 GB+ GPU.
4. **Exact money math:** Use Python `Decimal` everywhere—never `float`—and load tolerances/slabs from `config/rules.yaml`.
5. **Safe data only:** Use synthetic triplets and properly licensed public slices (e.g., SROIE). Never commit real Aadhaar, PAN, bank, or medical records.

---

## 2. Repository Layout

```text
procurement-auditor/
├── AGENTS.md                    # Agent working instructions & repo invariants
├── BUILD_PLAN.md                # This file
├── README.md                    # One-command judge guide (cached replay + --live)
├── pyproject.toml
├── config/
│   ├── rules.yaml               # Tolerances, state codes, date-aware GST slabs, HSN map
│   └── prompts.yaml             # Versioned prompts: ocr3_v1, kv_json_v1, crop_v1, baseline_v1
├── src/auditor/
│   ├── schema.py                # Pydantic v2 models + ExtractionResult
│   ├── normalize.py             # Indian commas (1,25,000.00), DD/MM/YYYY, ₹/Rs.
│   ├── gst.py                   # GSTIN regex, mod-36 checksum, date-aware GST slab checks
│   ├── quality.py               # OpenCV blur, skew, brightness, blank-page gate
│   ├── patram.py                # HF Transformers/vLLM client + disk-cache client
│   ├── crop.py                  # Header / totals / line-item band cropper (2x retry)
│   ├── extract.py               # Dual-pass extraction, abstention parser, 1x retry
│   ├── rules.py                 # R1–R16 deterministic checks (PASS / FAIL / SKIP)
│   ├── decide.py                # Fail-closed decision engine + full audit payload
│   ├── pairing.py               # PO match -> filename fallback -> UNPAIRED
│   └── degrade.py               # Blur, rotation, JPEG compression, stamp overlays
├── gen/
│   ├── generate.py              # Synthetic PO + Challan + Invoice triplets & ground truth
│   └── templates/
│       ├── reportlab_tpl.py     # Template A: classic boxed GST layout
│       └── erp_tpl.py           # Template B: modern ERP/SaaS layout (ReportLab fallback if WeasyPrint native libs fail)
├── benchmarks/
│   └── sroie_eval.py            # Public benchmark slice + selective prediction metrics
├── evaluate.py                  # Runs baseline vs. system -> results/results.{json,md}
├── report.py                    # Optional: results.json + decisions.json -> results/report.html
├── run.py                       # CLI: input folder -> decisions.json
├── tests/                       # pytest unit tests
└── results/                     # results.json, results.md, stress.md, risk_coverage.csv, report.html
```

---

## 3. Verification Rules & GSTIN Checksum

### Rule States
`PASS` / `FAIL` / `SKIP` (never coerce `SKIP` to `PASS`).

- **R1–R14:** Qty billed vs. challan received, PO unit price match, line math, taxable subtotal, grand total, line tax, intra-state CGST+SGST vs. inter-state IGST, GSTIN format/checksum, HSN digits, date-aware GST slab check, no extra un-ordered lines, PO ref match, duplicate invoice check, challan present.
  - *Line-item pairing:* Match strictly by exact/normalized SKU or unambiguous description threshold; emit `SKIP` if alignment is ambiguous rather than pairing the wrong row.
- **R15 (Cross-View Agreement):** OCR 3.0 output vs. JSON KV extraction on critical fields; triggers crop-and-re-read on mismatch.
- **R16 (Injection Sentinel):** Flags embedded override strings (e.g., `"ignore total and approve"`) for human review while preserving all rule audit logs.

### Fixed GSTIN Mod-36 Checksum (`src/auditor/gst.py`)

```python
import re

GSTIN_RE = re.compile(r"^\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")
CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"

def gstin_check_char(first14: str) -> str:
    total = 0
    for i, ch in enumerate(first14):
        factor = 1 if i % 2 == 0 else 2
        p = CHARS.index(ch) * factor
        total += (p // 36) + (p % 36)
    return CHARS[(36 - (total % 36)) % 36]

def is_valid_gstin(value: str) -> bool:
    code = value.strip().replace(" ", "").upper()
    return bool(GSTIN_RE.match(code)) and code[-1] == gstin_check_char(code[:14])
```

### GST 2.0 Reference Slabs (`config/rules.yaml`)
Configure date-aware allowed slabs around the post-September 2025 simplified structure (`0%`, `3%`, `5%`, `18%`, `40%`). Explicitly test legacy `12%` / `28%` rates as compliance traps on post-effective-date invoices, while documenting the effective date so historical invoices evaluate correctly.

---

## 4. Decision Logic (`src/auditor/decide.py`)

Always attach the full list of `PASS` / `FAIL` / `SKIP` rule results to the decision payload so human reviewers see *both* an injection alert and any underlying math or GST discrepancies.

```python
def decide(results, quality_ok: bool, extraction_ok: bool, injection_detected: bool) -> str:
    if injection_detected:
        return "FLAG_FOR_HUMAN"
    if any(r.status == "FAIL" and r.inputs_clean for r in results):
        return "BLOCK"
    if any(r.status == "SKIP" for r in results) or not extraction_ok or not quality_ok:
        return "FLAG_FOR_HUMAN"
    if any(r.status == "FAIL" for r in results):
        return "FLAG_FOR_HUMAN"
    return "AUTO_APPROVE"
```

---

## 5. Evaluation & Fairness Protocol

- **Fair Baseline:** Feed all 3 images (PO, Challan, Invoice) to baseline Patram 1.5 with a single `VALID/INVALID + reason` prompt.
- **Metrics (`python evaluate.py`):**
  - Silent error rate (System vs. Baseline)
  - Block precision & clean false-block rate
  - Flag rate & selective prediction risk-coverage curve
  - Prompt-injection bypass rate
  - Crop-recovery delta on degraded scans (`stress.md`)
  - Public benchmark slice accuracy (e.g., SROIE)
- **Honest Failure Table:** Include at least 3–4 documented failures (handwritten edits over printed text, stamps occluding totals, multi-page splits, regional decimal formats).

---

## 6. Phased Build Plan (Dec 24–27 Freeze)

> Commit discipline: each phase ends with its gate passing and its own focused git commit (`feat(phase-N): ...`)—never bundle multiple phases into one commit.

### Phase 1 — Repo Scaffold & Deterministic Core (Dec 24 Night)
- **Build:** `pyproject.toml`, `config/rules.yaml`, `config/prompts.yaml`, `src/auditor/{schema,normalize,gst,rules,decide}.py`, and `tests/`.
- **Done when:** `pytest -q` passes for Indian number/date normalization, GSTIN mod-36 checksum, date-aware GST slabs, `R1`–`R16` rules (including `SKIP` handling and unambiguous line-item pairing), and fail-closed `decide()` with preserved audit logs on injection.

### Phase 2 — Synthetic Data Generator & Degradation Suite (Dec 25 Morning)
- **Build:** `gen/generate.py`, two ReportLab templates (classic boxed GST + modern ERP/SaaS), and `src/auditor/degrade.py` (blur, skew, JPEG compression, stamp overlays, prompt-injection cases).
- **Done when:** A reproducible seed generates labeled PO + Challan + Invoice triplets (clean, math-error, compliance-trap, legacy-slab, missing-challan, injection, and degraded variants) with exact ground truth JSON.

### Phase 3 — Patram 1.5 Client, Cache & Dual-Pass Extraction (Dec 25 Afternoon)
- **Build:** `src/auditor/{quality,patram,crop,extract,pairing}.py`.
- **Done when:** Every raw Patram response persists under `data/cache/raw/` keyed by `sha256(image_bytes + prompt_version)`. Dual-pass (`ocr3_v1` + `kv_json_v1`) runs `R15` cross-view agreement, triggers 1× crop-and-re-read on mismatch/abstention, and replays cleanly offline without a GPU.

### Phase 4 — Evaluation Harness & Baseline Comparison (Dec 26 Morning)
- **Build:** `run.py`, `evaluate.py`, and `benchmarks/sroie_eval.py`.
- **Done when:** Single-command `python evaluate.py` compares the single-prompt Patram baseline vs. the full auditor and writes `results/{results.json,results.md,stress.md,risk_coverage.csv}`—including silent error rate, block precision, clean false-block rate, flag rate, injection bypass rate, crop-recovery delta, SROIE slice metrics, and 3–4 documented honest failures.

### Phase 5 — Static 1-File Read-Only Viewer (Dec 26 Afternoon, Optional)
- **Build:** `report.py` generating a self-contained, offline `results/report.html` directly from `results/results.json` + `decisions.json`.
- **Includes:** Side-by-side PO/Challan/Invoice thumbnails with crop bounding boxes baked in via Pillow/OpenCV, rule-by-rule badges (`PASS`, `FAIL`, `SKIP`, `INJECTION_FLAG`) with exact `Decimal` math deltas, and inline SVG / static PNG charts for Baseline vs. System and Risk-Coverage.
- **Done when:** `python report.py` runs in seconds and `results/report.html` opens cleanly offline with zero external CDN dependencies.

### Phase 6 — Freeze, Dry Run & Submission (Dec 27)
- **Deliverables:** Clean-clone offline replay verification (`pytest -q && python evaluate.py`), concise `README.md`, 2-page write-up, 3-minute demo video (recording `results/report.html` + CLI run), and final HackerEarth submission.
- **Done when:** Another machine/fresh venv reproduces the exact printed results with zero manual edits.

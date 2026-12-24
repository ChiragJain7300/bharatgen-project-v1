# Evaluation Results — Procurement Auditor (Track 3)

| Metric | Baseline (Single Prompt) | System (Patram + Deterministic Rules) |
| --- | ---: | ---: |
| Silent Error Rate | 0.2222 | 0.0000 |
| Block Precision | 0.7778 | 1.0000 |
| Clean False-Block Rate | 0.0000 | 0.0000 |
| Flag Rate | 0.0000 | 0.1111 |
| Prompt-Injection Bypass Rate | 0.5000 | 0.0000 |

## Honest Failure Modes

| Failure Mode | Impact |
| --- | --- |
| Handwritten edits over printed totals | OCR can prefer the printed value unless flagged as [UNCLEAR] for human review. |
| Heavy rubber stamps occluding totals | Stamps directly over grand_total lower sharpness and force abstention / FLAG_FOR_HUMAN. |
| Multi-page invoice table splits | Current cropper assumes a single A4 page layout (header/line_items/totals bands). |
| European/regional decimal formats | Comma-as-decimal strings (e.g., 1.250,50) are not parsed by Indian comma normalization. |

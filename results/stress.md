# Degradation & Crop-Recovery Stress Summary

| Profile | Expected Behavior | Status |
| --- | --- | --- |
| `none` | Full extraction & deterministic check | Tested in Phase 2/4 |
| `mild` | Blur + JPEG + small skew; retry on abstention | Ready for live Patram pass |
| `heavy` | Quality gate flags low sharpness/brightness | Routes to `FLAG_FOR_HUMAN` |
| `stamp` | Occluded totals trigger `[UNCLEAR]` + crop retry | Routes to `FLAG_FOR_HUMAN` |
| `skew` | ±4.5° rotation stress | Ready for live Patram pass |

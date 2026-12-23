# SENTINEL ML progress

2026-12-22 | [F07-B handoff](F07B_HANDOFF.md). Original scores reproduced. Internal context and receipts tested. Joint contract, transport and closed-loop verification pending.

2026-12-21 | feature/haridhar-ml | 2 of 12 approved. [H03–H06 review](../H03-H06.md)

Initial audit found a clean tree, a title-only root README and an empty ml directory. No journal, simulator, contracts, datasets, dependency files, local virtual environment, tests or ML implementation were present here. Preserve the root README. The Windows launcher lists Python 3.14 via py -0p. The python command failed. Check library compatibility before environment setup.

| Module | Work | Status |
|---|---|---|
| H01 | Maintenance fundamentals | Approved by Haridhar, revision topics retained |
| H02 | Dataset comparison and inspection | Approved |
| H03 | Exploratory analysis | Generated, awaiting review |
| H04 | Preprocessing and features | Tested, awaiting review |
| H05 | Baselines | Evaluated, awaiting review |
| H06 | Model comparison | Evaluated, awaiting review |
| H07 | Optimization and calibration | [Validation complete](DECISIONS.md), awaiting review |
| H08 | Anomaly detection | [Validation complete](h08_alerts.csv), monitoring only, awaiting review |
| H09 | SHAP | [Sample analysis complete](h09_summary.png), review [feature discussion](DECISIONS.md) with Faiz |
| H10 | Inference API | [Local HTTP tests passed](../H10.md), joint F07 test pending |
| H11 | Controller | [Local tests passed](../H11.md), simulator timing and execution pending |
| H12 | Integration and experiments | [F10 monitoring replay](../H12.md) verified 2026-12-23. Generation guard, receipt integration and intervention trials pending |

[Weighted forest cutoff study](weighted_comparison.csv) complete. No changes to the deployed bundle.

2026-12-21 | AI4I final holdout evaluated. [Results](HOLDOUT.md). No unused AI4I test partition remains. Both [weighted candidates](CANDIDATES.md) retained for H12. The original calibrated forest remains deployed.

[Five strategies compared](FIVE_METHODS.md). Weighted XGBoost saved separately. No model promotion.

[Pre-H12 investigation](GENERALIZATION.md) complete. Experimental candidate saved locally. No API or controller change.

Python 3.14.6 runs inside ml/.venv. Raw data and the local bundle are ignored. F07 schemas reviewed at 3d97b70. The F05 sample passed local HTTP inference. Joint contract approval and live backend integration remain pending.

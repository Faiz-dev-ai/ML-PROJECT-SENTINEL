# SENTINEL ML progress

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
| H07 | Optimization and calibration | Not started |
| H08 | Anomaly detection | Not started |
| H09 | SHAP | Not started |
| H10 | Inference API | Not started |
| H11 | Controller | Not started |
| H12 | Integration and experiments | Not started |

Python 3.14.6 runs inside ml/.venv. Raw UCI files are local and ignored. F05 sample checked. F07 source schemas and live model integration remain unverified. No shared contract approved.

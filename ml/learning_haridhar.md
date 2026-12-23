# Haridhar's SENTINEL learning journal

## Module H01 — Predictive Maintenance Fundamentals

2026-12-21

### 1. What we are building

Given one machine observation, estimate whether it matches a failure condition. The proposed target is Machine failure, with 1 for a failure label and 0 otherwise. A classifier can return a score and a class. We must check calibration before interpreting scores as probabilities.

### 2. Why we need it

Imagine a cutting tool wearing down. Waiting until it breaks can interrupt production. Replacing it too early wastes usable life. SENTINEL will test whether acting on sensor evidence reduces downtime without excessive interventions. Both simulated factories need comparable fault scenarios.

### 3. Important concepts I must understand

Prerequisite: read a table where one row describes one observation. Identify what is measured, what we want to infer, and when the answer becomes known. Then distinguish maintenance strategies, learning tasks and time horizons.

### 4. Concept explanations

| Concept | How it works in our example | Pitfall and interview question |
|---|---|---|
| Industrial failure | A machine loses a required capability, such as cutting within tolerance even while running. | Stoppage is only one possibility. What defines failure in the simulator? |
| Reactive maintenance | Repair after failure, as when Factory A replaces a broken tool. | The repair can interrupt production. When might waiting be reasonable? |
| Preventive maintenance | Service at a planned interval, such as every 100 operating hours in a hypothetical schedule. | A fixed interval can waste tool life. What triggers service? |
| Predictive maintenance | Use observed degradation to estimate service needs and plan action. A wear trend might prompt inspection. | A current alert alone gives no lead time. How would we measure warning time? |
| Sensor telemetry | Transmit observations with time and units. A speed of 1500 rpm means 25 revolutions per second. Product type adds context. | Unit mismatches distort inputs. Which fields are actual sensors? |
| Supervised learning | Learn a mapping from inputs x to known labels y using historical pairs, then evaluate on unseen rows. | Giving the model a failure flag leaks the answer. What is y here? |
| Unsupervised learning | Find structure in inputs without supplying failure labels, for example common speed and torque combinations. | Clusters need interpretation. Can a cluster establish failure? |
| Binary classification | Choose between two labels. For score s and threshold t, predict 1 when s ≥ t. | A missed failure and an unnecessary alarm have different costs. What changes when t falls? |
| Multiclass classification | Select one of several mutually exclusive states, such as idle, cutting or servicing. | Simultaneous faults need multiple labels. Can two modes coexist? |
| Anomaly detection | Flag readings unusual relative to reference data, such as a new high-torque operating mode. | A healthy new product may look unusual. Why evaluate anomalies separately? |
| Regression | Estimate a numeric quantity such as torque in Nm. An estimate of 42 against 40 has absolute error 2 Nm. | A continuous class score alone does not make our task regression. What is the target unit? |
| Remaining useful life | For a known run ending in failure at hour 120, RUL at hour 95 is 120 − 95 = 25 hours. | Tool age measures elapsed use. What evidence gives the end time? |
| Time-series forecasting | Use ordered past readings to estimate a later value, such as temperature five minutes ahead. | Randomly mixing future and past can leak information. What is the forecast horizon? |
| Current detection versus forecasting | A current label describes this row. A next-hour label requires tracking whether failure occurs during the following hour. | Row order alone cannot establish elapsed time. How would you label a run that ends after ten minutes of follow-up? |

### 5. Technologies and libraries used

Git checks the branch and existing files. Markdown keeps the lesson reviewable alongside later code. No Python library is needed for this exercise.

### 6. Important implementation decisions

Use a current binary target for the initial question. Forecasting needs timed outcomes and RUL needs reliable lifetime information. Neither has been verified. See [decisions](docs/DECISIONS.md).

### 7. Implementation notes

Illustrative input only: product M, air 298 K, process 310 K, speed 1500 rpm, torque 40 Nm and wear 100 min. These values alone give us no verified label. In training, the label is supplied separately. At inference, the classifier receives only the six inputs. The controller considers evidence over time and the simulator executes accepted commands. No classes or functions exist yet.

### 8. Testing and verification

Repository audit: git branch --show-current returned feature/haridhar-ml. Git status --short --branch showed no changes. Git ls-files listed only README.md. Get-ChildItem -Force ml returned no entries. No executable ML tests exist.

Practice case: a new product produces unusual torque once. The classifier gives class 0. Explain why both results can coexist, why one reading should not force shutdown, and what evidence would support a one-hour warning claim.

### 9. My learning status

Learning. Concepts explained. Practice, personal understanding and approval pending. No model implemented.

### 10. Interview preparation

- Why exclude failure-mode flags? They reveal information used to define the answer.
- What happens if we lower the threshold? More observations can trigger alerts, potentially catching additional failures and increasing false alarms.
- Is class 0 a safety guarantee? No. A classifier can miss failures and may encounter unfamiliar conditions.
- Can we label a ten-minute follow-up as failure-free for an hour? No. Without further evidence the rest of the window is unknown.

### 11. Completion checklist

- [x] Define the candidate inputs, output and time limitation.
- [ ] Explain the objective and six inputs in my own words.
- [ ] Solve the practice case and distinguish detection, forecasting and RUL.
- [ ] Explain who predicts, decides and acts.
- [x] Haridhar approved H01. Revisit anomalies and remaining lifetime during practice.

## Module H02 — Dataset Research and Selection

2026-12-21

### 1. What we are building

A reproducible check of the candidate training data against the question from H01.

### 2. Why we need it

A model trained on vibration signals cannot use a single torque value in their place. Match the target, observation timing and available inputs before choosing a dataset.

### 3. Important concepts I must understand

Schema, target timing, class imbalance, leakage, label consistency and transfer to simulation.

### 4. Concept explanations

| Concept | Example and common mistake | Interview question |
|---|---|---|
| Schema defines names, types and units | 300 K and 300 °C have very different meanings. Check units even if both parse. | What makes a valid reading? |
| Target timing tells us when the answer applies | Engine histories can support remaining cycles. Row numbers alone give no elapsed time. | Can wear establish RUL? |
| Imbalance means one answer dominates | Always predicting zero gets 9661/10000 = 96.61% accuracy here while missing all 339 failures. | Why measure recall? |
| Leakage gives away the answer | Failure flags participate in label construction. Using them can inflate scores. | Would the simulator know the flag before inference? |
| Consistency checks compare expected and actual labels | OR means any flag is enough. Compare each row because matching totals can hide different cases. | Why keep the original label? |
| Distribution shift means operating patterns change | A new product may produce unusual but healthy torque. Check joint behaviour as well as ranges. | Does an anomaly prove failure? |

### 5. Technologies and libraries used

Python venv isolates dependencies. Standard-library zipfile and csv read the source directly. Decimal checks exact published temperature values. unittest exercises the parser without extra packages.

### 6. Important implementation decisions

Prefer AI4I provisionally for current classification. C-MAPSS suits lifetime questions and the bearing datasets require vibration signals. See [evidence and trade-offs](docs/DATASET.md).

### 7. Implementation notes

In inspect_ai4i.py, audit checks the download fingerprint and schema, calls parse for each row and compares labels against rules. It leaves disagreements intact.

### 8. Testing and verification

From ml/, .venv/Scripts/python inspect_ai4i.py checked 10000 rows, 339 positives and 27 disagreements with the flag union. .venv/Scripts/python -m unittest -v test_inspect_ai4i passed 3 tests covering valid, invalid and short rows. No simulator data tested.

### 9. My learning status

Learning. Inspection implemented and run. Personal practice and verification pending.

### 10. Interview preparation

- Why keep disputed labels? Silent replacement changes the prediction objective.
- Why recall? It measures the share of actual positives caught.
- Why review telemetry? A trained model depends on comparable inputs at inference.

### 11. Completion checklist

- [x] Compare four sources and inspect the official AI4I file.
- [x] Document limitations and candidate mapping.
- [x] Review fields, timing, wear resets and failure definition using Faiz's report. A local Python check matched all six sample keys, the category and five numeric ranges. The CSV correlation and power and temperature means agreed.
- Practice question: why might individually valid readings still look unusual together? RPM and torque have correlation −0.875 in AI4I. A simulator could reproduce both ranges while pairing high speeds with high torque much more often. Compare paired readings across runs before judging transfer.
- [x] H02 approved by Haridhar. Personal accuracy exercise remains available for revision.

## Module H03 — Exploratory Data Analysis

### 1. What we are building

A training-only profile and six plots.

### 2. Why we need it

Check signal relationships and rare labels before choosing models.

### 3. Important concepts I must understand

Distributions, quartiles, imbalance and correlation.

### 4. Concept explanations

Mean is the sum divided by count. Median is the middle value and resists extreme values. Standard deviation describes spread around the mean. Quartiles split sorted readings into quarters. A histogram counts values in intervals, while a boxplot shows the middle half and potential outliers. We flag values beyond 1.5 interquartile ranges from the box. A rare high torque reading may be a real fault. Pearson correlation measures linear association from −1 to 1, without establishing cause.

### 5. Technologies and libraries used

Pandas summarizes rows. Matplotlib and Seaborn draw plots without a notebook.

### 6. Important implementation decisions

Stratify first to preserve failure prevalence. Reserve validation for comparisons and test for final evaluation.

### 7. Implementation notes

dataset.partitions creates repeatable groups. eda.explore writes docs/eda.png and statistics.csv.

### 8. Testing and verification

eda.py produced six plots. Training contains 237 positives, median positive wear 161 minutes and 20 flag disagreements. See [run instructions and findings](H03-H06.md).

### 9. My learning status

Implemented and explained. Personal practice and verification pending.

### 10. Interview preparation

Why keep extremes? Removing unusual readings could discard the signal we want.

### 11. Completion checklist

- [x] Implement and run the module.
- [ ] Explain the results and approve after review.

## Module H04 — Preprocessing and Feature Engineering

### 1. What we are building

One path from six telemetry fields to an estimator.

### 2. Why we need it

Keep inference calculations consistent with training.

### 3. Important concepts I must understand

Transformers, encoding, scaling, leakage and units.

### 4. Concept explanations

fit learns training statistics. transform reuses them. fit_transform does both on training rows. ColumnTransformer sends fields to different operations. L becomes [1,0,0] to avoid imposing numeric distances. StandardScaler computes (x − training mean) / training standard deviation. A pipeline chains transformations with prediction and can later be saved as a unit.

### 5. Technologies and libraries used

NumPy computes physical features. Scikit-learn connects transformations to each estimator.

### 6. Important implementation decisions

Reject missing readings because the source is complete and silent imputation could conceal sensor faults. Scale logistic inputs for comparable regularization. Trees split by ordering.

### 7. Implementation notes

features.derive adds process minus air, angular speed and power. At 60 rpm angular speed is 2π radians per second. At 10 Nm that gives about 62.83 W. Angular speed duplicates RPM information and may affect coefficient interpretation.

### 8. Testing and verification

python -m pytest -q passed 12 tests plus 4 subtests across the workflow including schema, physics, split and scaler checks. See [run instructions and findings](H03-H06.md).

### 9. My learning status

Implemented and explained. Personal practice and verification pending.

### 10. Interview preparation

Why fit after splitting? Validation statistics would otherwise influence training.

### 11. Completion checklist

- [x] Implement and run the module.
- [ ] Explain the results and approve after review.

## Module H05 — Baseline Models

### 1. What we are building

A majority predictor and logistic classifier.

### 2. Why we need it

Measure improvement over always predicting normal.

### 3. Important concepts I must understand

Log-odds, sigmoid, coefficients, loss and threshold.

### 4. Concept explanations

Logistic regression models log(p/(1−p)) as an intercept plus weighted features. Sigmoid maps the sum z to 1/(1+exp(−z)). At z=0 the score is 0.5, our initial decision boundary. A coefficient changes log-odds per unit holding other inputs fixed. Log loss penalizes confident mistakes. L2 regularization discourages large coefficients.

### 5. Technologies and libraries used

DummyClassifier exposes misleading accuracy. LogisticRegression provides an interpretable linear baseline.

### 6. Important implementation decisions

Use unweighted loss first. Class weights can emphasize missed positives but may change calibration. Investigate in H07.

### 7. Implementation notes

compare.evaluate counts false alarms and misses. Precision is TP/(TP+FP), recall is TP/(TP+FN). F1 is their harmonic mean.

### 8. Testing and verification

compare.py measured 0 of 51 failures detected by Dummy and 11 by Logistic on validation. See [run instructions and findings](H03-H06.md).

### 9. My learning status

Implemented and explained. Personal practice and verification pending.

### 10. Interview preparation

Why can logistic regression miss faults? A single linear boundary struggles with separate low and high power extremes.

### 11. Completion checklist

- [x] Implement and run the module.
- [ ] Explain the results and approve after review.

## Module H06 — Advanced Models and Comparison

### 1. What we are building

Random Forest and XGBoost compared with both baselines.

### 2. Why we need it

Test whether nonlinear interactions improve detection.

### 3. Important concepts I must understand

Tree splits, bagging, boosting and ranking.

### 4. Concept explanations

A tree asks threshold questions such as whether speed is low. Gini impurity is 1−Σp² and entropy is −Σp log₂p. A useful split reduces weighted child impurity. Forests average trees trained on bootstrap samples with replacement and random feature subsets to reduce variance. XGBoost adds trees sequentially using loss gradients and curvature to correct errors. Learning rate shrinks updates, depth controls interactions and regularization limits complexity. Too many rounds can overfit.

### 5. Technologies and libraries used

Scikit-learn trains the forest. XGBoost fits boosted trees on the same inputs.

### 6. Important implementation decisions

Use fixed settings for a first comparison. Early stopping would monitor held-out loss and stop after progress stalls. Reserve tuning for H07.

### 7. Implementation notes

compare.compare fits each pipeline separately. Average precision weights precision by recall gains. ROC AUC measures ranking across classes. Brier score averages squared score errors. Lower is better but does not prove calibration.

### 8. Testing and verification

compare.py measured forest AP .8302 against XGBoost .7985. Forest missed 18 and XGBoost missed 17. See [run instructions and findings](H03-H06.md).

### 9. My learning status

Implemented and explained. Personal practice and verification pending.

### 10. Interview preparation

Why prioritize average precision? It focuses on retrieving rare positives while accounting for false alarms.

### 11. Completion checklist

- [x] Implement and run the module.
- [ ] Explain the results and approve after review.

## Module H07 — Optimization and Calibration

### 1. What we are building

A repeatable way to select a model, adjust its scores and choose a classification cutoff.

### 2. Why we need it

A model may rank failures well yet give unreliable scores. A default cutoff may miss too many failures.

### 3. Important concepts I must understand

Cross-validation, bias and variance, hyperparameters, calibration, Brier loss and threshold selection.

### 4. Concept explanations

Five-fold cross-validation trains on four parts and scores the fifth, rotating until every row has been held out once. Stratification preserves the approximate positive fraction. Hyperparameters such as leaf size are set before fitting. Large leaves can miss patterns (bias), while tiny leaves may memorize noise and change across samples (variance). Perfect training AP with weaker held-out AP warns of overfitting.

For calibrated scores near 0.7, roughly seven in ten similar observations should be positive. Reliability diagrams plot observed frequency against mean score. Sigmoid calibration (Platt scaling) fits a smooth S curve. Isotonic regression learns nondecreasing steps, which can tie scores or overfit scarce positives. Both mappings use held-out training predictions. Brier loss averages (score − label)². A score of 0.7 on a positive contributes 0.09. Lower loss alone cannot guarantee calibration.

### 5. Technologies and libraries used

Scikit-learn GridSearchCV compares all eight configurations. CalibratedClassifierCV fits score mappings. Matplotlib plots reliability.

### 6. Important implementation decisions

Select by fold average precision, then validation Brier loss, then validation F1. See [trade-offs](docs/DECISIONS.md). Keep test rows isolated.

### 7. Implementation notes

optimize.py runs tune, reliability and thresholds. compare.evaluate defaults to 0.5 for H06 compatibility.

### 8. Testing and verification

python optimize.py completed 40 search fits plus refits and calibration. python -m pytest -q passed 15 tests and 4 subtests including threshold equality, tie breaking and bin endpoints.

### 9. My learning status

Implemented and explained. Personal review pending.

### 10. Interview preparation

Why does lowering the cutoff leave ranking unchanged? It changes only the class decision. In validation 0.25 caught four more failures than 0.50 after calibration, adding five false alarms. Which cost matters more in our simulation?

### 11. Completion checklist

- [x] Compare models, calibration and thresholds.
- [ ] Explain the trade-off and approve the provisional choice.

## Module H08 — Anomaly Detection

2026-12-21

### 1. What we are building

An independent Isolation Forest that returns anomaly_score and is_anomaly for each reading.

### 2. Why we need it

A new operating pattern can be unusual even when the supervised classifier sees no familiar failure.

### 3. Important concepts I must understand

Unsupervised learning, isolation depth, score direction, contamination, threshold selection and false alarms.

### 4. Concept explanations

Each tree chooses random signals and random split points. Imagine torque readings 39, 40, 41 and 76. A split at 55 isolates 76 immediately. Typical points often need more splits. Shorter average paths generally mean greater isolation. The implementation negates sklearn score_samples so larger values mean more unusual. A score of 0.61 does not mean 61% failure risk.

Contamination describes the assumed share of atypical observations. We do not know it. Instead we set an illustrative alert budget on separate reference scores. A higher budget lowers the cutoff and can increase unnecessary reviews. A healthy unusual row may be a genuine anomaly.

### 5. Technologies and libraries used

Scikit-learn builds randomized trees, NumPy estimates quantiles and Pandas groups validation results by grade.

### 6. Important implementation decisions

No failure labels in fitting. Use a separate cutoff and avoid combining anomaly scores with H07 probabilities. See [limitations and stress test](docs/DECISIONS.md).

### 7. Implementation notes

In anomaly.py, fit_detector splits training features, cutoff chooses the score limit and detect preserves row indices. Use detect instead of the forest's default predict because our threshold is external.

### 8. Testing and verification

python anomaly.py flagged 17 validation rows at the 1% setting. Seven carried failure labels and ten did not. Forty-four failures went unflagged. Shuffled torque exposed weak sensitivity to changed signal relationships. python -m pytest -q passed 17 tests and four subtests including score direction, cutoff ties and leakage checks.

### 9. My learning status

Implemented and explained. Personal review pending.

### 10. Interview preparation

Why can't we call the ten negative-labelled alerts false anomalies? Failure labels measure a different outcome. We need independently verified abnormal events to assess anomaly precision.

### 11. Completion checklist

- [x] Implement, test and evaluate the independent detector.
- [ ] Explain the torque experiment and review the monitoring-only recommendation.

## Module H09 — Explainable AI with SHAP

2026-12-21

### 1. What we are building

Explain a single calibrated failure score and summarize influences across a validation sample.

### 2. Why we need it

Faiz's dashboard accepts original feature names. Operators need to distinguish influential measurements from proven physical causes.

### 3. Important concepts I must understand

Shapley values, background observations, additivity, local explanations and global importance.

### 4. Concept explanations

For each subset of known fields, fill missing fields from reference observations and average the scores. A feature's Shapley value averages the change when it joins a subset, weighting subsets as if all feature orderings were equally likely. Six fields give 64 subsets. If two fields contribute only together and add 0.5, each gets 0.25 in the symmetric case.

Baseline plus signed contributions equals the model score. A negative value lowers that score relative to the reference. Mean absolute contributions summarize typical magnitude without opposite signs cancelling. They cannot tell us what will happen if a machine setting changes.

### 5. Technologies and libraries used

NumPy enumerates subsets, pandas preserves input names and Matplotlib plots effects. This implementation computes SHAP without installing the shap package.

### 6. Important implementation decisions

Explain the full calibrated pipeline on the six original fields. See [feature discussion and caveats](docs/DECISIONS.md).

### 7. Implementation notes

explain.py uses shap_values for contributions and wire_fields for the F07 fragment. Review [global results](docs/h09_global.csv), [local example](docs/h09_local.json), [summary](docs/h09_summary.png) and [waterfall](docs/h09_waterfall.png).

### 8. Testing and verification

python explain.py used 32 training references and 128 seeded validation observations. Maximum reconstruction error was 1.11e-16. python -m pytest -q passed 19 tests and 4 subtests including interaction splitting and output names. Live API integration remains pending.

### 9. My learning status

Implemented and explained. Personal review pending.

### 10. Interview preparation

Why does torque lead the sample? Its mean absolute effect was largest (0.06372). This ranking depends on the reference and sample. In the highest-scoring example torque was low (5.6 Nm) yet raised the score by 0.474. A positive contribution does not imply a high reading.

### 11. Completion checklist

- [x] Generate global and local explanations and check additivity.
- [x] Limit the response fragment to original names.
- [ ] Review the waterfall and discuss optional fields with Faiz.

## Module H10 — Model deployment and inference API

2026-12-21

### 1. What we are building

A local HTTP service connecting F07 telemetry to the classifier, anomaly detector and explanations.

### 2. Why we need it

Faiz can request predictions without installing our training stack or repeating preprocessing.

### 3. Important concepts I must understand

Serialization, service startup, HTTP methods, JSON validation, correlation and error handling.

### 4. Concept explanations

Serialization saves learned parameters and preprocessing together. Loading once avoids disk work on each call. GET reads service information. POST sends a JSON observation for inference. A schema checks types and required fields before prediction. Correlation lets the backend reject a result belonging to an older machine state. Matching IDs alone cannot establish freshness.

### 5. Technologies and libraries used

Joblib stores trusted Python objects. FastAPI routes requests, Pydantic validates fields, Uvicorn serves HTTP and HTTPX exercises it in tests.

### 6. Important implementation decisions

Fail startup without the model. Reject bad requests with 422 and return 503 for failed inference. Never substitute a normal score. Leave intervention null and risk unknown pending joint decisions.

### 7. Implementation notes

bundle.py builds the versioned file. api.py loads it and maps the five numeric readings and product type to the pipelines. See [startup and example](H10.md).

### 8. Testing and verification

python bundle.py checked saved versus original predictions. python -m pytest -q -s passed 27 tests and four subtests. Ten sequential local calls took about 170–200 ms each. The actual F07 backend has not been connected.

### 9. My learning status

Implemented and tested locally. Personal review pending.

### 10. Interview preparation

Why keep schema and model versions separate? A retrained estimator can change predictions while the JSON format stays the same.

### 11. Completion checklist

- [x] Save and reload fitted pipelines and test real HTTP requests.
- [x] Verify invalid input and inference error handling.
- [ ] Review predictions and confirm interoperability with Faiz.

## Module H11 — Autonomous Decision Engine

2026-12-21

### 1. What we are building

A per-machine simulation controller proposing F07 commands from observations and prediction history.

### 2. Why we need it

A single noisy score should not stop production. Repeated alerts and conflicting requests can distort experiments.

### 3. Important concepts I must understand

State machines, persistence, hysteresis, cooldowns, replay prevention and execution authority.

### 4. Concept explanations

A state machine remembers the current decision stage. Persistence counts consecutive qualifying observations. At 1 Hz three samples span two seconds. Hysteresis starts watching at 0.25 but clears at 0.15, avoiding rapid switching near 0.25. A cooldown limits how often actions are proposed. A repeated sample cannot count twice. If inference fails, the service returns an error and breaks the evidence streak for a new sample.

### 5. Technologies and libraries used

Pydantic validates policy settings and command parameters. A Python lock serializes state transitions within one worker. Uvicorn and HTTPX exercise actual HTTP requests.

### 6. Important implementation decisions

Separate classifier and controller. Keep monitoring enabled by default. See [policy limitations](H11.md) including power failure timing and absent execution feedback.

### 7. Implementation notes

Controller.decide checks machine generation and sample freshness. _step selects a proposal. Faiz's simulator decides whether execution is permitted. The reduced stage records a request only.

### 8. Testing and verification

python -m pytest -q passed 37 tests plus four subtests. Three local HTTP samples at 1600 RPM and 60 Nm produced WARN, null and REDUCE_LOAD. State tests covered cooldown, shutdown, anomaly-only behaviour, isolation and replay. No simulator action was executed.

### 9. My learning status

Implemented locally. Personal review and integrated experiments pending.

### 10. Interview preparation

Why can the controller miss a failure despite accurate classification? The simulator may fail before three observations arrive. Detection and useful intervention lead time require separate measurement.

### 11. Completion checklist

- [x] Test state transitions and F07 proposal output locally.
- [ ] Review settings, timing and command acknowledgement with Faiz.

### Pre-H12 exercise | 2026-12-21

Weighted forest follow-up. Raising the cutoff from 0.15 to 0.33 reduced Kaggle audit false positives from 440 to 221 but increased misses from 183 to 231. F1 rose because precision gained enough to offset lower recall. Which errors would cost more in each simulation scenario?

Final [holdout comparison](docs/HOLDOUT.md) is complete. Weighted XGBoost had three fewer errors in 1,500 observations. The paired F1 interval includes zero. Explain why an observed lead can still be uncertain and why we need fresh simulator trials before changing the controller.

[Five-method follow-up](docs/FIVE_METHODS.md). Equal source weights prevent the larger dataset from dominating the loss. Why can't we claim the 0.15 result as final? We inspected comparison labels to discover that cutoff. A future evaluation must fix it before looking at new outcomes.

Why can higher F1 hide more missed failures? F1 combines precision and recall. Reducing false alarms can outweigh a loss of recall. Our F1-optimized candidate missed 271 failures versus 206 originally. Balancing both relative error counts reduced misses to 191 and false alarms from 532 to 461 on the Kaggle comparison split. Review [the transfer study](docs/GENERALIZATION.md) and explain why the AI4I regression matters. Personal review pending.

## Module H12 — Integration and Validation

### 1. What we are building
Run both models against Faiz's actual simulated machine and a matched baseline.

### 2. Why we need it
A correct alert may arrive too late or fail to trigger an intervention.

### 3. Important concepts I must understand
Paired scenarios, execution gates, eligibility and production outcomes.

### 4. Concept explanations
Paired trials repeat the same fault schedule. A prediction is a classification, a warning is a controller output and execution is a backend decision. An unavailable failed machine no longer supplies eligible inference. Counting only prediction rows can hide failures.

### 5. Technologies and libraries used
HTTPX, Uvicorn and F07 validate actual JSON exchanges. Pandas checks paired observations.

### 6. Important implementation decisions
Keep thresholds frozen and report completed cycles alongside failures. Overstrain depends on wear and torque, while the current controller requires high power.

### 7. Implementation notes
See [H12](H12.md) for h12.py, h12_report.py and reproduction steps.

### 8. Testing and verification
18 runs, 854 accepted predictions, 43 ML tests plus 4 subtests and 361 simulator tests passed. All arms completed 430 cycles and had three failures.

### 9. My learning status
Initial comparison implemented. Personal review pending.

### 10. Interview preparation
Why did more alerts fail to improve production? Neither model crossed the controller's action threshold, so the backend recorded warnings only.

### 11. Completion checklist
- [x] Compare two real models and a baseline through F07.
- [ ] Validate prevention, maintenance, economics and dashboard integration.

### 2026-12-22 | F07-B coordination

Update 2026-12-23. Replayed 18 monitoring runs on F10. A warning stored in history can still be rejected for execution. All 124 warning records had that outcome. A generation guard must check the current run at the same time as applying the command so a reset cannot redirect an old command to a new machine state.

A request for 0.75 would increase a load of 0.50. Verify actual requested load first. A missing acknowledgement leaves execution unknown. Sending a command is insufficient to confirm success. In the archived trials all 212 unknown readings per model were explained by 138 high process temperatures and 74 low speeds. See [receipt tests and handoff](docs/F07B_HANDOFF.md). Practice explaining why out-of-range observations and invalid data need different handling.

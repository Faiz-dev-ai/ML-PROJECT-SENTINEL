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

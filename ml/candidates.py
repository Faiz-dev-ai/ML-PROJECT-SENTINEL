"""Rebuild and verify the two offline candidates without changing the API."""
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from investigate import RAW, OUT, FIELDS, INPUTS, TARGET, engineered, partitions, split
from tune_forest import fit

PATH = Path(__file__).parent/'artifacts'/'weighted-v1.joblib'
CUTS = {'Forest': .33, 'XGBoost': .32}


def predict(bundle, name, frame):
    if set(frame.columns) != set(INPUTS) or len(frame.columns) != len(INPUTS):
        raise ValueError('Supply exactly the six sensor fields')
    scores = bundle['models'][name].predict_proba(engineered(frame))[:, 1].astype(float)
    return pd.DataFrame({'score': scores, 'failure': scores >= bundle['cuts'][name]},
                        index=frame.index)


def build():
    grid = pd.read_csv(OUT/'weighted_grid.csv')
    metrics = pd.read_csv(OUT/'weighted_comparison.csv').query("policy == 'OOF'")
    for name, threshold in CUTS.items():
        rows = grid[grid.model == name]
        assert rows.loc[rows.mean_F1.idxmax(), 'threshold'] == threshold
    names = dict(zip(FIELDS[2:8], INPUTS))
    kag = pd.read_csv(RAW/'s3e17.csv', index_col='id').rename(columns=names)
    original = pd.read_csv(RAW/'ai4i2020.csv', usecols=FIELDS[2:8])
    overlap = pd.MultiIndex.from_frame(kag[INPUTS]).isin(pd.MultiIndex.from_frame(original))
    b, _, audit = split(kag.loc[~overlap].drop_duplicates(INPUTS))
    a, valid, _ = partitions()
    assert (len(a), len(b)) == (7000, 67482)
    models = fit(a,b)
    PATH.parent.mkdir(exist_ok=True)
    tmp = PATH.with_suffix('.tmp')
    joblib.dump(dict(version='weighted-v1', models=models, cuts=CUTS), tmp, compress=3)
    bundle = joblib.load(tmp)
    for domain, data in [('AI4I_validation',valid), ('Kaggle_audit',audit)]:
        for name in CUTS:
            pred = predict(bundle, name, data[INPUTS])
            truth = data[TARGET].eq(1)
            record = metrics[(metrics.domain==domain) & (metrics.model==name)].iloc[0]
            fp = (pred.failure & ~truth).sum()
            fn = (~pred.failure & truth).sum()
            assert (fp,fn) == (record.FP,record.FN)
            np.testing.assert_allclose(pred.score, models[name].predict_proba(
                engineered(data[INPUTS]))[:,1])
            print(domain, name, 'FP', fp, 'FN', fn, flush=True)
    tmp.replace(PATH)
    print(PATH, PATH.stat().st_size)


if __name__ == '__main__':
    build()

"""Frozen H10 classifier check on Kaggle Playground S3E17, no fitting."""
from hashlib import sha256
from pathlib import Path

import numpy as np
import pandas as pd

from bundle import load_bundle
from compare import evaluate
from dataset import INPUTS, TARGET
from inspect_ai4i import RAW, FIELDS


def run():
    source = RAW / 's3e17.csv'
    if sha256(source.read_bytes()).hexdigest() != 'cfb4b2c163b10d1f85f9fdfec030524f0859d66ea8757393bb9dff763dd5b260':
        raise ValueError('Unexpected benchmark file')
    cols = FIELDS[2:8]
    original = pd.read_csv(RAW/'ai4i2020.csv', usecols=cols)
    external = pd.read_csv(source, usecols=['id', *cols], index_col='id')
    assert external.index.is_unique and len(external) == 136429
    overlap = pd.MultiIndex.from_frame(external[cols]).isin(pd.MultiIndex.from_frame(original[cols]))
    x = external.loc[~overlap, cols].drop_duplicates().copy()
    x.columns = INPUTS
    bundle = load_bundle()
    threshold = bundle['threshold']
    scores = bundle['classifier'].predict_proba(x)[:, 1]
    pred = pd.DataFrame({'score': scores, 'prediction': (scores >= threshold).astype(int)}, index=x.index)
    pred.to_csv(RAW/'s3e17_predictions.csv')

    # Only now read the target, joining by benchmark ID.
    labels = pd.read_csv(source, usecols=['id', TARGET], index_col='id').loc[pred.index, TARGET]
    assert labels.index.equals(pred.index) and set(labels) == {0, 1}
    results = {bundle['version']: evaluate(labels, scores, threshold),
               'always_normal': evaluate(labels, np.zeros(len(x)))}
    table = pd.DataFrame.from_dict(results, orient='index')
    table.to_csv(Path(__file__).parent/'docs'/'external_metrics.csv')
    print(len(external), overlap.sum(), len(external)-overlap.sum()-len(x), len(x), threshold)
    print(table.to_string())
    print('Index of example per outcome:', pred.groupby([labels, 'prediction']).head(1).assign(actual=labels))


if __name__ == '__main__':
    run()

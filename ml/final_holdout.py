"""Frozen pre-H12 comparison. No fitting, threshold search or model writes."""
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import pandas as pd
from xgboost import XGBClassifier

from bundle import load_bundle, PATH
from compare import evaluate
from dataset import INPUTS, TARGET, partitions
from inspect_ai4i import RAW, SHA256
from investigate import engineered


def run():
    archive = RAW/'uci.zip'
    assert sha256(archive.read_bytes()).hexdigest() == SHA256
    with ZipFile(archive) as z:
        assert z.read('ai4i2020.csv') == (RAW/'ai4i2020.csv').read_bytes()
    train, valid, test = partitions()
    assert (len(train), len(valid), len(test)) == (7000, 1500, 1500)
    assert len(set(train.index) | set(valid.index) | set(test.index)) == 10000
    x = test[INPUTS]
    assert x.merge(pd.concat([train,valid])[INPUTS], on=INPUTS).empty
    bundle = load_bundle()
    assert bundle['threshold'] == .25
    path = PATH.with_name('experimental_weighted.json')
    model = XGBClassifier()
    model.load_model(path)
    scores = pd.DataFrame({
        'Forest': bundle['classifier'].predict_proba(x)[:,1],
        'Weighted': model.predict_proba(engineered(x))[:,1]
    }, index=x.index)
    thresholds = {'Forest':.25, 'Weighted':.15}
    decisions = scores.ge(pd.Series(thresholds), axis='columns')
    scores.join(decisions.add_suffix('_alert')).to_csv(RAW/'holdout_scores.csv')
    y = test[TARGET].to_numpy()
    metrics = pd.DataFrame.from_dict({
        key: dict(threshold=t, **evaluate(y, scores[key].to_numpy(), t),
                  sha256=sha256(file.read_bytes()).hexdigest())
        for (key,t),file in zip(thresholds.items(),[PATH,path])
    }, orient='index')
    metrics.to_csv(Path(__file__).parent/'docs'/'holdout_metrics.csv')
    print(metrics.drop(columns='sha256').round(6).to_string())
    # Paired row bootstrap from the eight possible (label, forest, weighted) cells.
    cells = np.bincount(4*y + 2*decisions.Forest.astype(int) +
                        decisions.Weighted.astype(int), minlength=8)
    print('Joint counts',cells)
    draws = np.random.default_rng(42).multinomial(len(y),cells/len(y),size=20000)
    def f1(tp, fp):
        return 2*tp/(draws[:,4:].sum(axis=1)+tp+fp)
    a,b,c,d,e,f,g,h = draws.T
    print('Weighted minus forest F1, 95% interval',
          np.percentile(f1(f+h,b+d)-f1(g+h,c+d),[2.5,97.5]))


if __name__ == '__main__':
    run()

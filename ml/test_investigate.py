import numpy as np
from dataset import partitions, TARGET
from investigate import balanced, engineered, split


def test_balanced_ties():
    scores = np.array([.8, .8, .4, .1])
    assert balanced([1, 1, 0, 0], scores, np.array([.1,.4,.5,.1])) == .8


def test_no_label_or_flag_inputs():
    train, _, _ = partitions()
    data = train.head().copy()
    x = engineered(data)
    data[TARGET] = 1-data[TARGET]
    data['PWF'] = 1
    assert engineered(data).equals(x)
    assert engineered(data.head(1)).columns.equals(x.columns)
    fit, tune, audit = split(train)
    assert len(set(fit.index) | set(tune.index) | set(audit.index)) == len(train)

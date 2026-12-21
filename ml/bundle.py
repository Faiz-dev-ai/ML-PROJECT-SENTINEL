"""Build a trusted local, versioned inference bundle from training rows only."""
from pathlib import Path
import joblib
import sklearn
import numpy as np

from anomaly import cutoff, fit_detector
from dataset import INPUTS, SEED, partitions
from explain import fit_classifier

VERSION = 'ai4i-1.0.0'
PATH = Path(__file__).parent / 'artifacts' / (VERSION + '.joblib')


def load_bundle(path=PATH):
    bundle = joblib.load(path)
    if bundle['version'] != VERSION or bundle['sklearn'] != sklearn.__version__:
        raise ValueError('Rebuild artifact with this environment')
    return bundle


def build():
    train, _, _ = partitions()
    x = train[INPUTS]
    classifier = fit_classifier(train)
    detector, calibration = fit_detector(x)
    bundle = dict(version=VERSION, sklearn=sklearn.__version__, classifier=classifier,
                  detector=detector, threshold=.25, anomaly_threshold=cutoff(calibration),
                  background=x.sample(32, random_state=SEED))
    PATH.parent.mkdir(exist_ok=True)
    temp = PATH.with_suffix('.tmp')
    joblib.dump(bundle, temp, compress=3)
    saved = load_bundle(temp)
    for key, method in [('classifier','predict_proba'), ('detector','score_samples')]:
        np.testing.assert_allclose(getattr(saved[key], method)(x.head()),
                                   getattr(bundle[key], method)(x.head()))
    temp.replace(PATH)
    print(PATH, PATH.stat().st_size, bundle['anomaly_threshold'])


if __name__ == '__main__':
    build()

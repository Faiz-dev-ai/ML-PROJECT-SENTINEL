"""Read-only replay of archived F07 inputs. Never contact the simulator."""
import hashlib
import json
import platform
import sys
from pathlib import Path
from importlib.metadata import version

import joblib
import numpy as np
import pandas as pd

from controller import Policy, RANGES
from dataset import INPUTS
from investigate import engineered
from h12_report import summarize

ROOT = Path(__file__).resolve().parent
DOC = ROOT/'docs'


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run():
    trace = pd.read_csv(DOC/'h12_original.csv',converters={
        k:float for k in RANGES})
    assert len(trace)==1440
    summarize(trace)
    bundle = joblib.load(ROOT/'artifacts/weighted-v1.joblib')
    info = dict(python=sys.version, platform=platform.platform(), policy=Policy().model_dump(),
                dependencies={k:version(k) for k in ['numpy','pandas','scikit-learn','xgboost',
                    'joblib','fastapi','httpx','pydantic','uvicorn']}, models={},
                sha256={file:digest(ROOT/file) for file in ['artifacts/weighted-v1.joblib',
                'artifacts/ai4i-1.0.0.joblib','data/raw/ai4i2020.csv','data/raw/s3e17.csv',
                'docs/h12_original.csv','artifacts/faiz.zip']})
    frames = []
    for arm,model in bundle['models'].items():
        d = trace.loc[(trace.arm==arm)&trace.eligible].copy()
        assert len(d)==427
        scores = model.predict_proba(engineered(d[INPUTS]))[:,1].astype(float)
        error = float(np.max(abs(scores-d.score.to_numpy())))
        assert error < 1e-10
        assert np.array_equal(scores>=bundle['cuts'][arm],d.alert)
        info['models'][arm] = dict(version='weighted-v1-'+arm,threshold=bundle['cuts'][arm],
            calibration='none',max_abs_replay_error=error,matched_classes=len(d))
        for k,(lo,hi) in RANGES.items():
            d[k+'_range'] = np.select([d[k]<lo,d[k]>hi],['low','high'],default='within')
        flags = d.filter(regex='_range$')
        d['violations'] = flags.apply(lambda row:','.join(
            col[:-6]+':'+v for col,v in row.items() if v!='within'),axis=1)
        assert (d.violations.ne('') == d.risk.eq('unknown')).all()
        print(arm,d.violations.value_counts())
        frames.append(d)
    all_rows = pd.concat(frames)
    all_rows.to_csv(DOC/'h12_ranges.csv',index=False)
    print(pd.crosstab(frames[0]['case'],frames[0].violations).to_string())
    print(frames[0][list(RANGES)].agg(['min','max']).to_string())
    print(info['models'])
    (DOC/'h12_manifest.json').write_text(json.dumps(info,indent=2)+'\n',encoding='utf8')


if __name__ == '__main__':
    run()

"""Exploratory proxy and synthetic tests. Neither supplies real failure ground truth."""
from hashlib import sha256
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from xgboost import XGBClassifier
from transfer import weights
from investigate import RAW, OUT, FIELDS, INPUTS, TARGET, engineered, partitions, split
from compare import evaluate


def synthetic():
    rng = np.random.default_rng(11207)
    n = 20000
    air = rng.uniform(296,304,n)
    rpm = rng.uniform(1200,2100,n)
    torque = rng.normal(6200,1450,n)*60/(2*np.pi*rpm)
    return pd.DataFrame(dict(product_type=rng.choice(list('LMH'),n),
        air_temperature=air, process_temperature=air+rng.uniform(7,13,n),
        rotational_speed=rpm, torque=np.clip(torque,4,76), tool_wear=rng.uniform(0,240,n)))


def run():
    names = dict(zip(FIELDS[2:8], INPUTS))
    kag = pd.read_csv(RAW/'s3e17.csv', index_col='id').rename(columns=names)
    orig = pd.read_csv(RAW/'ai4i2020.csv').rename(columns=names)
    seen = pd.MultiIndex.from_frame(orig[INPUTS])
    clean = kag.loc[~pd.MultiIndex.from_frame(kag[INPUTS]).isin(seen)].drop_duplicates(INPUTS)
    assert len(clean)==134965
    b, _, _ = split(clean)
    a, _, _ = partitions()
    train = pd.concat([a,b],ignore_index=True)
    rf = RandomForestClassifier(n_estimators=300,n_jobs=2,random_state=711)
    rf.fit(engineered(train),train[TARGET],sample_weight=weights(len(a),len(b)))
    path = Path(__file__).parent/'artifacts'/'experimental_weighted.json'
    assert sha256(path.read_bytes()).hexdigest()==pd.read_csv(
        OUT/'holdout_metrics.csv',index_col=0).loc['Weighted','sha256']
    xgb = XGBClassifier()
    xgb.load_model(path)
    seen = pd.MultiIndex.from_frame(pd.concat([orig,kag])[INPUTS])
    test = pd.read_csv(RAW/'s3e17_test.csv',index_col='id',usecols=['id',*names]).rename(columns=names)
    results = []
    for kind,frame in [('Kaggle_flags',test),('synthetic_rules',synthetic())]:
        x = frame.loc[~pd.MultiIndex.from_frame(frame[INPUTS]).isin(seen)].drop_duplicates(INPUTS)
        z = engineered(x)
        scores = pd.DataFrame({name:model.predict_proba(z)[:,1] for name,model in
                               [('XGBoost',xgb),('Forest',rf)]}, index=x.index)
        scores.to_csv(RAW/(kind+'_scores.csv'))
        if kind=='Kaggle_flags':
            flags = pd.read_csv(RAW/'s3e17_test.csv',index_col='id',usecols=['id',*FIELDS[9:]])
            y = flags.loc[x.index].any(axis=1)
            print('Prior Kaggle flag/label disagreements:',(kag[FIELDS[9:]].any(axis=1)!=kag[TARGET]).sum())
        else:
            y = (z.power_margin<0) | (z.heat_margin<0) | (z.strain_ratio>1)
        for name in scores:
            results.append(dict(check=kind,model=name,n=len(x),positives=y.sum(),
                                **evaluate(y.astype(int),scores[name].to_numpy(),.15)))
    table = pd.DataFrame(results)
    table.to_csv(OUT/'unseen_checks.csv',index=False)
    print(table.round(4).to_string(index=False))


if __name__ == '__main__':
    run()

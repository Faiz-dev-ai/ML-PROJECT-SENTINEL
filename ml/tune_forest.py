"""Five-fold paired tuning for source-weighted models. No deployment writes."""
from hashlib import sha256
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import StratifiedKFold
from xgboost import XGBClassifier

from compare import evaluate
from investigate import RAW, OUT, FIELDS, INPUTS, TARGET, engineered, partitions, split
from transfer import curve, weights
from unseen_check import synthetic


def fit(a,b):
    data = pd.concat([a,b], ignore_index=True)
    z = engineered(data)
    models = {'Forest': RandomForestClassifier(n_estimators=300, n_jobs=2, random_state=711),
              'XGBoost': XGBClassifier(n_estimators=180, max_depth=4, learning_rate=.07,
                                       min_child_weight=5, reg_lambda=3, random_state=711, n_jobs=2)}
    for model in models.values():
        model.fit(z,data[TARGET],sample_weight=weights(len(a),len(b)))
    return models


def select(a,b):
    def folds(df):
        return StratifiedKFold(5,shuffle=True,random_state=711).split(df,df[TARGET])
    oof = pd.DataFrame(index=range(len(a)+len(b)),columns=['Forest','XGBoost'],dtype=float)
    for i, ((at,av),(bt,bv)) in enumerate(zip(folds(a),folds(b))):
        models = fit(a.iloc[at],b.iloc[bt])
        x = engineered(pd.concat([a.iloc[av], b.iloc[bv]]))
        for name,m in models.items():
            oof.loc[np.r_[av,len(a)+bv], name] = m.predict_proba(x)[:,1]
        print('Completed fold',i+1,flush=True)
    assert oof.notna().all().all()
    grids, cuts = [], {}
    for name in oof:
        left = curve(a[TARGET],oof[name].iloc[:len(a)])
        right = curve(b[TARGET],oof[name].iloc[len(a):])
        grid = left.add_prefix('AI4I_').join(right.add_prefix('Kaggle_'))
        grid['mean_F1'] = (left.F1+right.F1)/2
        grids.append(grid.assign(model=name))
        cuts[name] = grid.mean_F1.idxmax()
    pd.concat(grids).to_csv(OUT/'weighted_grid.csv',index_label='threshold')
    return cuts


def run():
    cols = dict(zip(FIELDS[2:8],INPUTS))
    kag = pd.read_csv(RAW/'s3e17.csv',index_col='id').rename(columns=cols)
    orig = pd.read_csv(RAW/'ai4i2020.csv').rename(columns=cols)
    seen = pd.MultiIndex.from_frame(orig[INPUTS])
    clean = kag.loc[~pd.MultiIndex.from_frame(kag[INPUTS]).isin(seen)].drop_duplicates(INPUTS)
    a, valid, _ = partitions()
    b, _, audit = split(clean)
    assert (len(a),len(b)) == (7000,67482)
    cuts = select(a,b)
    print(cuts,flush=True)
    models = fit(a,b)
    path = Path(__file__).parent/'artifacts'/'experimental_weighted.json'
    assert sha256(path.read_bytes()).hexdigest()==pd.read_csv(
        OUT/'holdout_metrics.csv',index_col=0).loc['Weighted','sha256']
    models['XGBoost'].load_model(path)
    results = []
    def report(domain,y,scores):
        for name,t in cuts.items():
            for policy,cut in [('fixed',.15),('OOF',t)]:
                results.append(dict(domain=domain,model=name,policy=policy,threshold=cut,
                                    **evaluate(np.asarray(y,dtype=int), scores[name],cut)))
    for domain,df in [('AI4I_validation',valid),('Kaggle_audit',audit)]:
        z = engineered(df)
        report(domain,df[TARGET],{k:m.predict_proba(z)[:,1].astype(float) for k,m in models.items()})
    for kind in ['Kaggle_flags','synthetic_rules']:
        scores = pd.read_csv(RAW/(kind+'_scores.csv'),index_col=0,
                             converters={'Forest':float,'XGBoost':float})
        if kind=='Kaggle_flags':
            y = pd.read_csv(RAW/'s3e17_test.csv',index_col='id').loc[scores.index,FIELDS[9:]].any(axis=1)
        else:
            z = engineered(synthetic().loc[scores.index])
            y = (z.power_margin<0)|(z.heat_margin<0)|(z.strain_ratio>1)
        report(kind,y,{k:scores[k].to_numpy() for k in cuts})
    table = pd.DataFrame(results)
    table.to_csv(OUT/'weighted_comparison.csv',index=False)
    print(table[['domain','model','threshold','FP','FN','precision','recall','F1']].round(4).to_string(index=False))


if __name__ == '__main__':
    run()

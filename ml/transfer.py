"""Five training strategies. Select shared thresholds using training folds only."""
import numpy as np
import pandas as pd
from sklearn.model_selection import StratifiedKFold
from xgboost import XGBClassifier

from bundle import load_bundle
from compare import evaluate
from investigate import engineered, split, OUT, RAW, FIELDS, TARGET, INPUTS, partitions

METHODS = ['AI4I', 'Kaggle', 'Combined', 'Weighted', 'Ensemble']
GRID = np.arange(1, 100)/100


def weights(a, b):
    return np.repeat([(a+b)/(2*a), (a+b)/(2*b)], [a,b])


def predict_all(a, b, test, save=False):
    both = pd.concat([a,b], ignore_index=True)
    x = engineered(test)
    scores = {}
    for name, frame in zip(METHODS[:4], [a,b,both,both]):
        w = weights(len(a), len(b)) if name == 'Weighted' else None
        model = XGBClassifier(n_estimators=180, max_depth=4, learning_rate=.07,
                              min_child_weight=5, reg_lambda=3, random_state=711, n_jobs=2)
        model.fit(engineered(frame), frame[TARGET], sample_weight=w)
        scores[name] = model.predict_proba(x)[:,1].astype(float)
        if save and name == 'Weighted':
            path = OUT.parent/'artifacts'/'experimental_weighted.json'
            model.save_model(path)
            restored = XGBClassifier()
            restored.load_model(path)
            np.testing.assert_allclose(restored.predict_proba(x)[:,1], scores[name])
    scores['Ensemble'] = .5*(scores['AI4I']+scores['Kaggle'])
    return pd.DataFrame(scores)


def curve(y, scores):
    y = np.asarray(y)
    alerts = np.asarray(scores)[:,None] >= GRID
    tp = alerts[y == 1].sum(axis=0)
    fp = alerts.sum(axis=0)-tp
    fn = y.sum()-tp
    return pd.DataFrame(dict(F1=2*tp/(2*tp+fp+fn), FP=fp, FN=fn), index=GRID)


def select(a,b):
    def folds(df):
        return StratifiedKFold(5, shuffle=True, random_state=711).split(df,df[TARGET])
    oof = pd.DataFrame(index=range(len(a)+len(b)), columns=METHODS, dtype=float)
    for (at,av),(bt,bv) in zip(folds(a),folds(b)):
        held = pd.concat([a.iloc[av], b.iloc[bv]])
        pred = predict_all(a.iloc[at], b.iloc[bt], held)
        oof.iloc[np.r_[av,len(a)+bv]] = pred.to_numpy()
    assert oof.notna().all().all()
    chosen, guarded = {}, {}
    for name in METHODS:
        left = curve(a[TARGET],oof[name].iloc[:len(a)])
        right = curve(b[TARGET],oof[name].iloc[len(a):])
        objective = (left.F1 + right.F1)/2
        chosen[name] = objective.idxmax()
        # Exploratory recall floors rounded up from the prior deployed benchmarks.
        feasible = (left.FN <= .23*a[TARGET].sum()) & (right.FN <= .41*b[TARGET].sum())
        if not feasible.any():
            raise ValueError(f'No feasible threshold for {name}')
        guarded[name] = objective[feasible].idxmax()
    return chosen, guarded


def run():
    external = pd.read_csv(RAW/'s3e17.csv',index_col='id').rename(
        columns=dict(zip(FIELDS[2:8],INPUTS)))[INPUTS+[TARGET]]
    original = pd.read_csv(RAW/'ai4i2020.csv',usecols=FIELDS[2:8])
    overlaps = pd.MultiIndex.from_frame(external[INPUTS]).isin(pd.MultiIndex.from_frame(original))
    clean = external.loc[~overlaps].drop_duplicates(INPUTS)
    assert len(clean)==134965
    b, _, audit = split(clean)
    a, valid, _ = partitions()
    a, valid = a[INPUTS+[TARGET]], valid[INPUTS+[TARGET]]
    thresholds, guarded = select(a,b)
    print('OOF cutoffs', thresholds, flush=True)
    held = pd.concat([valid,audit], ignore_index=True)
    scores = predict_all(a,b,held,save=True)
    old = load_bundle()
    scores['Deployed'] = old['classifier'].predict_proba(held[INPUTS])[:,1]
    # Retrospective feasibility only. Never use comparison labels to choose a cutoff.
    frontier = []
    exploratory = []
    for name in METHODS:
        curves = [curve(df[TARGET],scores[name].iloc[sl]) for df,sl in
                  [(valid,slice(None,len(valid))), (audit,slice(len(valid),None))]]
        refs = [curve(df[TARGET],scores.Deployed.iloc[sl]).loc[old['threshold']]
                for df,sl in [(valid,slice(None,len(valid))), (audit,slice(len(valid),None))]]
        attainable = np.logical_and.reduce([(c.FP <= r.FP) & (c.FN <= r.FN)
                                             for c,r in zip(curves,refs)])
        better = np.logical_and.reduce([c.F1 > r.F1 for c,r in zip(curves,refs)])
        frontier.append((name,attainable.sum(),better.sum()))
        for t in GRID[attainable]:
            for domain,sl in [('AI4I',slice(None,len(valid))),('Kaggle',slice(len(valid),None))]:
                exploratory.append(dict(domain=domain,method=name,threshold=t,
                    **evaluate(held[TARGET].iloc[sl],scores[name].iloc[sl].to_numpy(),t)))
    pd.DataFrame(exploratory).to_csv(OUT/'exploratory_cutoffs.csv',index=False)
    print('Method, no worse FP/FN on both, higher F1 on both:',frontier)
    results = []
    for domain, sl in [('AI4I',slice(None,len(valid))),('Kaggle',slice(len(valid),None))]:
        y = held[TARGET].iloc[sl]
        for policy, cuts in [('baseline',{'Deployed':old['threshold']}),
                             ('F1',thresholds),('recall',guarded)]:
            for name,t in cuts.items():
                s = scores[name].iloc[sl].to_numpy()
                results.append(dict(domain=domain,method=name,policy=policy,threshold=t,
                                    **evaluate(y,s,t)))
    table = pd.DataFrame(results)
    table.to_csv(OUT/'five_methods.csv',index=False)
    print(table.query("policy != 'F1'")[['domain','method','threshold','FP','FN','TP','precision','recall','F1','AP']].round(4).to_string(index=False))


if __name__ == '__main__':
    run()

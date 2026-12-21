"""Pre-H12 diagnostics. Only use six observable fields in every predictor."""
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split
from sklearn.metrics import precision_recall_curve
from xgboost import XGBClassifier

from bundle import load_bundle
from compare import evaluate
from dataset import INPUTS, TARGET, partitions
from features import derive
from inspect_ai4i import RAW, FIELDS

OUT = Path(__file__).parent/'docs'


def engineered(x):
    z = derive(x[INPUTS])
    z['strain_ratio'] = z.tool_wear*z.torque/z.product_type.map({'L':11000,'M':12000,'H':13000})
    z['heat_margin'] = np.maximum((z.temperature_difference.round(4)-8.6)/2,
                                  (z.rotational_speed-1380)/200)
    z['power_margin'] = np.minimum(z.mechanical_power-3500,9000-z.mechanical_power)
    return pd.get_dummies(z.drop(columns='omega'), columns=['product_type']).reindex(
        columns=INPUTS[1:]+['temperature_difference','mechanical_power','strain_ratio',
                            'heat_margin','power_margin','product_type_H','product_type_L','product_type_M'],
        fill_value=0)


def diagnostics(df):
    z = engineered(df)
    rules = pd.DataFrame({'power': z.power_margin < 0, 'heat': z.heat_margin < 0,
                          'strain': z.strain_ratio > 1})
    rules['any_rule'] = rules.any(axis=1)
    rules['no_rule'] = ~rules.any_rule
    rules['no_rule_worn'] = rules.no_rule & (z.tool_wear >= 200)
    rules['no_rule_low_wear'] = rules.no_rule & (z.tool_wear < 200)
    rules['all'] = True
    fail = df[TARGET].eq(1)
    alert = df.prediction.eq(1)
    rows = []
    for name, mask in rules.items():
        rows.append(dict(group=name, n=mask.sum(), failures=(mask & fail).sum(),
                         FP=(mask & alert & ~fail).sum(), FN=(mask & ~alert & fail).sum()))
    return pd.DataFrame(rows).set_index('group')


def choose(y, scores):
    p,r,t = precision_recall_curve(y,scores)
    f = 2*p[:-1]*r[:-1]/np.maximum(p[:-1]+r[:-1],1e-12)
    return float(t[f.argmax()]), float(f.max())


def balanced(y, scores, old):
    """Minimize the worse relative error count on the tuning partition."""
    y = np.asarray(y, dtype=int)
    order = np.argsort(-scores)
    ends = np.r_[np.diff(scores[order]) != 0, True]
    fp = np.cumsum(1-y[order])[ends]
    fn = y.sum()-np.cumsum(y[order])[ends]
    base_fp = ((old >= .25) & (y == 0)).sum()
    base_fn = ((old < .25) & (y == 1)).sum()
    loss = np.maximum(fp/max(base_fp,1), fn/max(base_fn,1))
    return float(scores[order][ends][loss.argmin()])


def split(df):
    dev, audit = train_test_split(df, test_size=.25, random_state=711, stratify=df[TARGET])
    fit, tune = train_test_split(dev, test_size=1/3, random_state=711, stratify=dev[TARGET])
    return fit, tune, audit


def run():
    predictions = pd.read_csv(RAW/'s3e17_predictions.csv', index_col='id')
    external = pd.read_csv(RAW/'s3e17.csv', index_col='id').rename(
        columns=dict(zip(FIELDS[2:8],INPUTS))).loc[predictions.index].join(predictions)
    assert len(external)==134965 and external.index.is_unique
    train, valid, _ = partitions()
    old = load_bundle()
    def original(df):
        return old['classifier'].predict_proba(df[INPUTS])[:,1]
    valid = valid.assign(score=original(valid))
    valid['prediction'] = valid.score >= old['threshold']
    fit, tune, audit = split(external)
    missed = external[(external.prediction == 0) & (external[TARGET] == 1)]
    print('Missed flags (diagnostic only)', missed[FIELDS[9:]].sum().to_dict(),
          'none', (~missed[FIELDS[9:]].any(axis=1)).sum())
    assert not set(audit.index).intersection(fit.index.union(tune.index))
    print('splits',len(fit),len(tune),len(audit))
    models = {}
    for name, data in [('source',train), ('adapted',fit)]:
        model = XGBClassifier(n_estimators=180, max_depth=4, learning_rate=.07,
                              min_child_weight=5, reg_lambda=3, random_state=711, n_jobs=2)
        model.fit(engineered(data),data[TARGET])
        models[name] = model

    def scores(df):
        z = engineered(df)
        return {'original':df.score.to_numpy(), **{
            k:m.predict_proba(z)[:,1] for k,m in models.items()}}

    tuning = scores(tune)
    options = []
    for name,s in tuning.items():
        threshold,f1 = choose(tune[TARGET],s)
        options.append((f1,name,threshold))
    print('tune',options)
    winner = max(options)[1]
    tradeoff = balanced(tune[TARGET], tuning['adapted'], tuning['original'])
    rows = []
    for domain,df in [('audit',audit),('AI4I_validation',valid)]:
        values = scores(df)
        if domain == 'audit':
            rng = np.random.default_rng(711)
            for label in (0,1):
                mask = df[TARGET].to_numpy() == label
                old_err = ((values['original'][mask] >= .25) != label).astype(int)
                new_err = ((values['adapted'][mask] >= tradeoff) != label).astype(int)
                counts = np.bincount(old_err-new_err+1, minlength=3)
                draws = rng.multinomial(mask.sum(), counts/mask.sum(), size=10000)
                print('Label',label,'net errors avoided, paired bootstrap 95% interval',
                      np.percentile(draws[:,2]-draws[:,0],[2.5,97.5]))
        for name,t in [('original',old['threshold'])]+[(k,t) for _,k,t in options]+[('adapted',tradeoff)]:
            rows.append(dict(domain=domain, model=name, threshold=t,
                             **evaluate(df[TARGET], values[name], t)))
    table = pd.DataFrame(rows)
    table.to_csv(OUT/'candidate_metrics.csv',index=False)
    print('winner',winner)
    print(table[['domain','model','threshold','FP','FN','TP','precision','recall','F1','AP','Brier']].round(4).to_string(index=False))
    diag = pd.concat({'external':diagnostics(external),'validation':diagnostics(valid)})
    diag.to_csv(OUT/'error_groups.csv')
    print(diag)
    # Preserve experiment separately from the H10 service bundle.
    path = Path(__file__).parent/'artifacts'/'experimental_s3e17.json'
    models['adapted'].save_model(path)
    restored = XGBClassifier()
    restored.load_model(path)
    np.testing.assert_allclose(restored.predict_proba(engineered(audit))[:,1],
                               scores(audit)['adapted'])


if __name__ == '__main__':
    run()

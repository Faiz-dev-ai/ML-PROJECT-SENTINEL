from pathlib import Path
import pandas as pd
from sklearn.dummy import DummyClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (average_precision_score, roc_auc_score, brier_score_loss,
                             confusion_matrix, precision_recall_fscore_support,
                             auc, precision_recall_curve)
from xgboost import XGBClassifier
from dataset import SEED, INPUTS, TARGET, partitions
from features import pipeline


def evaluate(y, scores, threshold=.5):
    predictions = scores >= threshold
    tn, fp, fn, tp = confusion_matrix(y, predictions, labels=[0,1]).ravel()
    precision, recall, f1, _ = precision_recall_fscore_support(
        y, predictions, average='binary', zero_division=0)
    p, r, _ = precision_recall_curve(y, scores)
    return dict(TN=tn, FP=fp, FN=fn, TP=tp, accuracy=(tn+tp)/len(y),
                precision=precision, recall=recall, F1=f1,
                AP=average_precision_score(y, scores), PR_AUC=auc(r,p),
                ROC_AUC=roc_auc_score(y, scores), Brier=brier_score_loss(y, scores))


def compare():
    train, valid, _ = partitions()
    models = {
        'Dummy': pipeline(DummyClassifier(strategy='most_frequent')),
        'Logistic': pipeline(LogisticRegression(max_iter=2000), scale=True),
        'Forest': pipeline(RandomForestClassifier(n_estimators=300, random_state=SEED, n_jobs=2)),
        'XGBoost': pipeline(XGBClassifier(n_estimators=200, learning_rate=.08,
                                          max_depth=4, random_state=SEED, n_jobs=2))
    }
    results = {}
    for name, estimator in models.items():
        estimator.fit(train[INPUTS], train[TARGET])
        scores = estimator.predict_proba(valid[INPUTS])[:,1]
        results[name] = evaluate(valid[TARGET], scores)
    table = pd.DataFrame.from_dict(results, orient='index')
    table.to_csv(Path(__file__).parent/'docs'/'validation.csv', float_format='%.6f')
    print(table.round(4).to_string())


if __name__ == '__main__':
    compare()

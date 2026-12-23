import pandas as pd
import pytest
from h12_report import summarize, verify_replay


def fixture():
    data = []
    for arm in ['Baseline','Forest','XGBoost']:
        for t in range(2,161,2):
            data.append(dict(case='paired',arm=arm,second=t,cycles=t//2,state='RUNNING',
                eligible=True, score=None if arm=='Baseline' else .1, alert=False,
                anomaly=False, outcome='', risk='low', command='',ms=10,
                torque=40, rotational_speed=1500, air_temperature=298,
                process_temperature=310,tool_wear=t,product_type='M'))
    return pd.DataFrame(data)


def test_paired_runs():
    result = summarize(fixture())
    assert result.predictions.tolist()==[0,80,80]
    assert result.failed.sum()==0


def test_monitoring_checks():
    first = fixture().assign(command=None,reason=None,outcome=None,risk='low')
    first.loc[81,'command'] = 'WARN'
    current = first.copy()
    current.loc[81,['reason','outcome']] = ['monitoring_only','rejected']
    verify_replay(first,current)
    for field,value in [('score',.4),('outcome','executed'),('reason','duplicate_command')]:
        broken = current.copy()
        broken.loc[81,field] = value
        with pytest.raises(AssertionError):
            verify_replay(first,broken)


def test_unmatched_input_or_missing_prediction():
    for key, value in [('score',float('nan')),('torque',65)]:
        data = fixture()
        data.loc[81,key] = value
        with pytest.raises(AssertionError):
            summarize(data)

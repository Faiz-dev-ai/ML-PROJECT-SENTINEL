import pandas as pd
import pytest
from mechanisms import shadow, event_summary
from test_controller import sample
from controller import RANGES
from audit_h12 import DOC


def test_shadow_osf():
    f = sample(1,tool_wear=200,torque=60,product_type='M')[0].telemetry.features
    assert shadow(f)['strain_margin']==0
    assert shadow(f)['review_next_cycle']


@pytest.mark.parametrize('mode',['HDF','PWF','OSF','TWF','RNF'])
def test_event_timing(mode):
    d = pd.DataFrame(dict(second=[1,2,3],alert=[False,True,False]))
    report = event_summary(mode,d,[2,4,50])
    if mode=='RNF':
        assert 'windows_with_alert' not in report
    else:
        assert report['eligible_windows']==2 and report['windows_with_alert']==1


def test_original_ood_counts():
    d = pd.read_csv(DOC/'h12_original.csv')
    for name in ['Forest','XGBoost']:
        rows = d.loc[(d.arm==name)&d.eligible]
        assert len(rows)==427
        bad = {key:~rows[key].between(*bounds) for key,bounds in RANGES.items()}
        assert bad['process_temperature'].sum()==138
        assert bad['rotational_speed'].sum()==74
        assert sum(mask.sum() for mask in bad.values())==212
        assert pd.DataFrame(bad).any(axis=1).equals(rows.risk.eq('unknown'))

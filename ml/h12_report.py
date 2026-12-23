"""Validate paired starts and aggregate the complete H12 trace."""
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parent


def summarize(trace):
    results = []
    for case, group in trace.groupby('case',sort=False):
        assert set(group.arm) == {'Baseline','Forest','XGBoost'}
        base = group[group.arm=='Baseline'].reset_index(drop=True)
        for arm, data in group.groupby('arm',sort=False):
            d = data.reset_index(drop=True)
            assert d.second.tolist() == list(range(2,161,2))
            assert d.cycles.is_monotonic_increasing
            assert d.score.notna().equals(d.eligible & (arm != 'Baseline'))
            executed = d.outcome.eq('executed')
            before = executed.cumsum().shift(fill_value=0).eq(0)
            fields = ['state','cycles','air_temperature','process_temperature',
                      'rotational_speed','torque','tool_wear','product_type']
            pd.testing.assert_frame_equal(d.loc[before,fields],base.loc[before,fields])
            failed = d.state.eq('FAILED')
            first = d.second[failed].min()
            alerts = d.alert.eq(True)
            if arm != 'Baseline':
                assert d.loc[d.eligible,'alert'].astype(bool).equals(
                    d.loc[d.eligible,'score'].ge({'Forest':.33,'XGBoost':.32}[arm]))
            results.append(dict(case=case,arm=arm,cycles=d.cycles.iloc[-1],
                failed=int(failed.any()),first_failed_s=first,
                first_alert_s=d.second[alerts].min(),last_alert_s=d.second[alerts].max(),
                alerts_previous_10s=(alerts & (d.second>=first-10) & (d.second<first)).sum(),
                nonrunning_samples=int(d.state.ne('RUNNING').sum()),
                predictions=d.score.count(),alerts=d.alert.eq(True).sum(),
                anomalies=d.anomaly.eq(True).sum(),unknown=d.risk.eq('unknown').sum(),
                warnings=d.command.eq('WARN').sum(),rejected=d.outcome.eq('rejected').sum(),
                reductions=(executed & d.command.eq('REDUCE_LOAD')).sum(),
                shutdowns=(executed & d.command.eq('CONTROLLED_SHUTDOWN')).sum(),
                peak_score=d.score.max(),p95_ms=d.ms.quantile(.95)))
    return pd.DataFrame(results)


def verify_replay(original, current):
    keys = ['case','arm','second']
    fields = ['state','cycles','eligible','air_temperature','process_temperature',
              'rotational_speed','torque','tool_wear','product_type','score',
              'alert','anomaly','risk','command']
    def aligned(data):
        indexed = data.set_index(keys)
        assert indexed.index.is_unique
        return indexed.sort_index()[fields]
    pd.testing.assert_frame_equal(aligned(original),aligned(current),check_exact=True)
    commands = current[current.command.notna()]
    assert commands.command.eq('WARN').all()
    assert commands.reason.eq('monitoring_only').all()
    assert commands.outcome.eq('rejected').all()
    assert not current.outcome.eq('executed').any()


if __name__ == '__main__':
    trace = pd.read_csv(ROOT/'artifacts/h12_monitoring.csv')
    assert len(trace)==1440
    report = summarize(trace)
    verify_replay(pd.read_csv(ROOT/'docs/h12_original.csv'),trace)
    report.to_csv(ROOT/'artifacts/h12_monitoring_results.csv',index=False,float_format='%.5f')
    print(report.drop(columns=['p95_ms','nonrunning_samples','peak_score']).to_string(index=False))
    print(report.groupby('arm')[['cycles','failed','predictions','alerts','warnings',
                                 'reductions','shutdowns']].sum())
    print(trace.groupby('arm').ms.describe())
    print(trace.groupby(['arm','command','outcome','reason']).size())

"""Offline F11 evaluation helpers. Event labels never enter inference."""
from math import tau


MODES = {'HDF','PWF','OSF','TWF','RNF'}


def shadow(features):
    """Diagnostic margins only. A negative margin indicates a crossed boundary."""
    limit = {'L':11000,'M':12000,'H':13000}[features.product_type]
    increment = {'L':2,'M':3,'H':5}[features.product_type]
    power = features.torque * features.rotational_speed * tau/60
    strain = features.tool_wear * features.torque
    return dict(heat_gap_K=features.process_temperature-features.air_temperature-8.6,
                heat_speed_rpm=features.rotational_speed-1380,
                power_margin_W=min(power-3500,9000-power),
                strain_margin=limit-strain,
                review_next_cycle=strain <= limit < strain+increment*features.torque,
                wear_minutes=features.tool_wear)


def event_summary(mode, predictions, events, window=10):
    """One scenario, model and machine generation. Times in simulation seconds."""
    if mode not in MODES or window <= 0:
        raise ValueError('Unsupported mechanism or window')
    if predictions.second.duplicated().any() or not predictions.alert.isin([True,False]).all():
        raise ValueError('Supply unique timed predictions with Boolean alerts')
    result = dict(mode=mode, events=len(events), samples=len(predictions),
                  alerts=int(predictions.alert.sum()))
    if mode == 'RNF':
        return result
    observed = hits = 0
    for t in events:
        preceding = predictions.loc[predictions.second.between(t-window,t,inclusive='left')]
        observed += int(not preceding.empty)
        hits += int(preceding.alert.any())
    return dict(result, eligible_windows=observed, windows_with_alert=hits)

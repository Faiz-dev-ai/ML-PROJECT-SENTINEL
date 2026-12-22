import type { faultKinds } from '../../api/contracts'

export type Scenario = {
  id: string; label: string; purpose: string; load: number; rpm: number
  fault?: { kind: typeof faultKinds[number]; delay: number; severity: number; progression_rate: number }
}

export const scenarios: readonly Scenario[] = [
  { id: 'normal', label: 'Normal operation', purpose: 'Observe spindle acceleration and normal machining telemetry.', load: .5, rpm: 1500 },
  { id: 'overload', label: 'Progressive overload', purpose: 'Observe torque and power as the mechanical load coefficient increases.', load: .65, rpm: 1500,
    fault: { kind: 'OVERLOAD', delay: 8, severity: .15, progression_rate: .02 } },
  { id: 'cooling', label: 'Cooling degradation', purpose: 'Observe process temperature as the cooling coefficient falls.', load: .5, rpm: 1500,
    fault: { kind: 'COOLING', delay: 8, severity: .2, progression_rate: .015 } },
  { id: 'tool', label: 'Tool degradation', purpose: 'Observe torque and compare dataset wear with active cutting time.', load: .55, rpm: 1500,
    fault: { kind: 'TOOL', delay: 8, severity: .15, progression_rate: .02 } },
  { id: 'rotation', label: 'Rotational degradation', purpose: 'Observe actual speed diverging from the commanded speed.', load: .5, rpm: 1500,
    fault: { kind: 'ROTATIONAL', delay: 8, severity: .15, progression_rate: .025 } },
]

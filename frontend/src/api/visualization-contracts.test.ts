import { describe, expect, it } from 'vitest'
import { liveState, machine } from './contracts'

const legacyMachine = {
  machine_id: 'machine_001', lifecycle: 'OFFLINE', actual_rpm: 0, commanded_rpm: 1500,
  operating_load: .5, torque_nm: null, mechanical_power_w: null, process_temperature_k: 310,
  ambient_temperature_k: 298, tool_wear_minutes: 0, active_cutting_minutes: 0,
  fault_active: false, maintenance_active: false, latest_prediction: null,
} as const

const sampledMachine = {
  ...legacyMachine, lifecycle: 'RUNNING', torque_nm: 40, mechanical_power_w: 4000,
  actual_rpm: 4000 * 60 / (40 * 2 * Math.PI), completed_cycles: 1, physics_sample_time_seconds: 2,
}

describe('live machine visualization fields', () => {
  it('accepts old streams and keeps an absent field distinct from zero or null', () => {
    expect(machine.parse(legacyMachine)).toEqual(legacyMachine)
    const initial = { ...legacyMachine, completed_cycles: 0, physics_sample_time_seconds: null }
    expect(machine.parse(initial)).toEqual(initial)
  })

  it('preserves measured values and lets the preexisting field projection ignore additions', () => {
    expect(machine.parse(sampledMachine)).toEqual(sampledMachine)
    const legacySchema = machine.omit({ completed_cycles: true, physics_sample_time_seconds: true })
    const { completed_cycles, physics_sample_time_seconds, ...original } = sampledMachine
    expect(legacySchema.parse(sampledMachine)).toEqual(original)
    expect([completed_cycles, physics_sample_time_seconds]).toEqual([1, 2])
  })

  it.each([
    { completed_cycles: -1 }, { completed_cycles: .5 }, { completed_cycles: '1' },
    { physics_sample_time_seconds: -1 }, { physics_sample_time_seconds: '2' },
    { physics_sample_time_seconds: Infinity },
  ])('rejects invalid visualization values %j', fields => {
    expect(machine.safeParse({ ...sampledMachine, ...fields }).success).toBe(false)
  })

  it('rejects a physics timestamp ahead of its generation clock', () => {
    const state = {
      run_id: 'run1', generation: 'gen1', simulation_time: 2, machines: [sampledMachine],
      scheduler: { playing: false, speed: 1, step_seconds: 1, simulation_time: 2, generation: 'gen1',
        inference_enabled: false, inference_interval: 1, inference_in_flight: false,
        inference_status: 'disabled', last_error: null },
      intelligence: { availability: 'unconfigured', mode: 'monitoring_only', autonomous_permitted: false,
        provenance: null, last_error: null },
    }
    expect(liveState.parse(state).machines[0]?.physics_sample_time_seconds).toBe(2)
    expect(liveState.safeParse({ ...state, machines: [{ ...sampledMachine, physics_sample_time_seconds: 3 }] }).success).toBe(false)
  })
})
